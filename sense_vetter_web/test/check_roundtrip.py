# Python side of the web vetter's round trip (run roundtrip.mjs first):
#   venv/bin/python sense_vetter_web/test/check_roundtrip.py COPY.xlsx OUTDIR
# Re-reads the sheets the node test wrote with vetted_senses and checks, per output:
#   - the vetter's scores are in the vetter's column (and _sheet_records reads them back);
#   - every other column is untouched, cell for cell (columns matched by header);
#   - Mean/Decision are formulas over the whole vetter block; the 1-5 validation covers the block;
#     yellow vetter headers, freeze B2, autofilter, the "How to vet" sheet unchanged;
#   - the Paleos column equals owner_scores.json (push_owner_scores' matching) AND what
#     push_owner_scores itself writes into a copy of the same sheet (sync disabled: the
#     repository's vetting files are not touched).
# Never writes to COPY.xlsx (push_owner_scores runs on a further copy in OUTDIR).
import gc
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import vetted_senses  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

copy, out_dir = sys.argv[1], sys.argv[2]
expected = json.load(open(os.path.join(out_dir, "expected.json"), encoding="utf-8"))
owner_data = json.load(open(os.path.join(ROOT, "site_build", "vetter", "data", "owner_scores.json"), encoding="utf-8"))
OWNER = owner_data["vetter"]
owner = {tuple(r[:5]): r[5] for r in owner_data["rows"]}
failures = []


def fail(msg):
    failures.append(msg)
    print("  FAIL", msg)


def sense_id(glb, sense, vt=""):
    # verbs: VerbType is part of the sense (transitive / intransitive uses are separate senses)
    vt = str(vt or "").strip()
    return f"{str(glb).strip().lower()}\0{str(sense).strip()}" + (f"\0{vt}" if vt else "")


def key_of(row, col, sense_col):
    def get(i):
        return str(row[i]) if i is not None and i < len(row) and row[i] not in ("", None) else ""
    return (get(0), get(col["Eng"]), get(col["Prt of Sp"]), get(col.get("VerbType")), get(sense_col))


def by_name(header):
    """{name: [indices]} (the two "|" columns keep their order)."""
    out = {}
    for i, h in enumerate(header):
        out.setdefault(h, []).append(i)
    return out


# push_owner_scores on a further copy, as the reference for the owner's column.
ref_path = os.path.join(out_dir, "push_reference.xlsx")
shutil.copy(copy, ref_path)
vetted_senses.sync = lambda verbose=True: None  # never read the shared sheet into the repository here
print("push_owner_scores on a copy:", vetted_senses.push_owner_scores(ref_path))
ref_header, ref_rows = vetted_senses._sheet_rows(ref_path)
ref_owner = [r[ref_header.index(OWNER)] if ref_header.index(OWNER) < len(r) else "" for r in ref_rows]
del ref_rows
gc.collect()

orig_header, orig_rows = vetted_senses._sheet_rows(copy)
orig_names = by_name(orig_header)
orig_col = {h: i for i, h in reversed(list(enumerate(orig_header)))}
orig_sense = orig_col.get("Wiktionary Sense (in Translations)", orig_col.get("Wiktionary Sense"))
with_owner = {}
for n, r in enumerate(orig_rows):
    k = key_of(r, orig_col, orig_sense)
    if k[0].strip() and k[4].strip():
        with_owner[n] = owner.get(k, owner.get(k[:3] + ("",) + k[4:]))
orig_notes = []
for _ in vetted_senses._sheet_records(orig_header, orig_rows, "en", orig_notes):
    pass
orig_wb = load_workbook(copy)
legend = [[c.value for c in row] for row in orig_wb["How to vet"].iter_rows()]
pane = orig_wb["Senses"].sheet_view.pane
orig_split = (pane.xSplit, pane.ySplit, pane.state) if pane is not None else None
orig_wb.close()
del orig_wb
gc.collect()

for file, run in expected["runs"].items():
    name = run["name"]
    path = os.path.join(out_dir, file)
    print(f"{file} ({name}, column {run['column']}):")
    header, rows = vetted_senses._sheet_rows(path)
    names = by_name(header)
    vetters = vetted_senses.vetter_columns(header)
    if name not in vetters.values() or OWNER not in vetters.values():
        fail(f"{file}: vetter columns {list(vetters.values())} lack {name} or {OWNER}")
        continue
    if len(rows) != len(orig_rows):
        fail(f"{file}: {len(rows)} rows, the copy has {len(orig_rows)}")
    mine = header.index(name)
    own = header.index(OWNER)
    # 1. every column of the copy, by name, cell for cell
    checked = changed_other = 0
    for h, idxs in orig_names.items():
        if h in (vetted_senses.MEAN_COLUMN, vetted_senses.DECISION_COLUMN, name, OWNER):
            continue
        for oi, ni in zip(idxs, names.get(h, [])):
            for n, (ro, rn) in enumerate(zip(orig_rows, rows)):
                a = ro[oi] if oi < len(ro) else ""
                b = rn[ni] if ni < len(rn) else ""
                checked += 1
                if a != b:
                    changed_other += 1
                    if changed_other <= 5:
                        fail(f"{file}: column {h!r} row {n + 2}: {a!r} -> {b!r}")
    print(f"  other columns: {checked} cells compared, {changed_other} changed")
    if changed_other:
        fail(f"{file}: {changed_other} cells changed outside the vetter's and the owner's columns")
    # 2. the vetter's column
    col = {h: i for i, h in reversed(list(enumerate(header)))}
    sense_col = col.get("Wiktionary Sense (in Translations)", col.get("Wiktionary Sense"))
    orig_mine = orig_header.index(name) if name in orig_header else None
    written = wrong = 0
    for n, r in enumerate(rows):
        k = key_of(r, col, sense_col)
        sid = sense_id(k[0], k[4], k[3]) if k[0].strip() and k[4].strip() else None
        want = expected["scores"].get(sid) if sid in expected["scores"] else (
            orig_rows[n][orig_mine] if orig_mine is not None and orig_mine < len(orig_rows[n]) else "")
        got = r[mine] if mine < len(r) else ""
        if sid in expected["scores"]:
            written += 1
        if (want if want is not None else "") != got:
            wrong += 1
            if wrong <= 5:
                fail(f"{file}: {name} row {n + 2} {k[0]!r}/{k[4][:30]!r}: want {want!r}, got {got!r}")
    print(f"  {name} column: {written} rows of the {len(expected['scores'])} scored senses, {wrong} wrong")
    if written != run["written"]:
        fail(f"{file}: node wrote {run['written']} cells, {written} rows carry scored senses")
    notes = []
    records = {key: scores for _, key, _, _, scores, _ in vetted_senses._sheet_records(header, rows, "en", notes)}
    read_back = sum(1 for key, scores in records.items()
                    if sense_id(key[0], key[4], key[3]) in expected["scores"]
                    and scores.get(name) == expected["scores"][sense_id(key[0], key[4], key[3])])
    scored_keys = sum(1 for key in records if sense_id(key[0], key[4], key[3]) in expected["scores"])
    print(f"  _sheet_records: {read_back} of {scored_keys} scored keys read back under {name}; "
          f"notes {len(notes)} (the copy itself: {len(orig_notes)})")
    if read_back != scored_keys or notes != orig_notes:
        fail(f"{file}: _sheet_records read back {read_back}/{scored_keys} (notes {notes[:3]})")
    if expected.get("spaced") and not any(sense_id(k[0], k[4], k[3]) == expected["spaced"] and k[0] != k[0].rstrip()
                                          for k in records if records[k].get(name) is not None):
        fail(f"{file}: the trailing-space sense {expected['spaced']!r} was not scored under its exact key")
    # 3. the owner's column: owner_scores.json matching and push_owner_scores
    vs_json = vs_push = 0
    for n, r in enumerate(rows):
        got = r[own] if own < len(r) else ""
        if n in with_owner:
            want = with_owner[n]
            if (want if want is not None else "") != got:
                vs_json += 1
        if got != ref_owner[n]:
            vs_push += 1
            if vs_push <= 3:
                fail(f"{file}: {OWNER} row {n + 2}: push_owner_scores {ref_owner[n]!r}, page {got!r}")
    print(f"  {OWNER} column: {vs_json} rows differ from owner_scores.json, {vs_push} from push_owner_scores")
    if vs_json or vs_push:
        fail(f"{file}: owner column differs (json {vs_json}, push {vs_push})")
    del rows
    gc.collect()
    # 4. formulas, validation, look, legend
    wb = load_workbook(path)
    ws = wb["Senses"]
    from openpyxl.utils import get_column_letter
    d = header.index(vetted_senses.DECISION_COLUMN)
    end = next(i for i in range(d + 1, len(header)) if header[i] == vetted_senses.VETTERS_END)
    first, last = get_column_letter(d + 2), get_column_letter(end)
    mean_l, dec_l = get_column_letter(header.index("Mean") + 1), get_column_letter(d + 1)
    bad_formula = 0
    for n in range(2, ws.max_row + 1):
        m, dcell = ws[f"{mean_l}{n}"].value, ws[f"{dec_l}{n}"].value
        if m is None and dcell is None:
            continue
        if m != f'=IFERROR(ROUND(AVERAGE({first}{n}:{last}{n}),2),"")' or not str(dcell).startswith(f'=IF({mean_l}{n}=""'):
            bad_formula += 1
            if bad_formula <= 3:
                fail(f"{file}: row {n} formulas {m!r} / {dcell!r}")
    dvs = [(str(dv.sqref), dv.type, dv.formula1, dv.formula2) for dv in ws.data_validations.dataValidation]
    want_dv = f"{first}2:{last}{ws.max_row}"
    print(f"  formulas: {bad_formula} bad rows; validation {dvs}; split {(ws.sheet_view.pane.xSplit, ws.sheet_view.pane.ySplit)}; filter {ws.auto_filter.ref}")
    if not any(sq == want_dv and t == "whole" and f1 == "1" and f2 == "5" for sq, t, f1, f2 in dvs):
        fail(f"{file}: no 1-5 validation on {want_dv}")
    fills = [ws.cell(row=1, column=c).fill.fgColor.rgb for c in range(d + 2, end + 1)]
    if any(str(f)[-6:] != "FFF2CC" for f in fills):
        fail(f"{file}: vetter header fills {fills}")
    # openpyxl's freeze_panes is the lower pane's scroll position; the split itself is xSplit/ySplit.
    pane = ws.sheet_view.pane
    split = (pane.xSplit, pane.ySplit, pane.state) if pane is not None else None
    if split != orig_split or split[:2] != (1, 1):
        fail(f"{file}: frozen panes {split}, the copy has {orig_split}")
    if ws.auto_filter.ref != f"A1:{get_column_letter(len(header))}{ws.max_row}":
        fail(f"{file}: autofilter {ws.auto_filter.ref}")
    if [[c.value for c in row] for row in wb["How to vet"].iter_rows()] != legend:
        fail(f"{file}: 'How to vet' differs")
    if wb.sheetnames != ["Senses", "How to vet"]:
        fail(f"{file}: sheets {wb.sheetnames}")
    wb.close()
    del wb, ws
    gc.collect()

print("PASSED" if not failures else f"FAILED: {len(failures)} problems")
sys.exit(1 if failures else 0)
