# Reference ranking for the JS port (rank.mjs): sense_ranking.senses_from_rows + rank on the rows of
# a senses sheet, written as JSON {sense id: [score, why, gloss_pos]} (id = word.lower() + "\0" + label).
#   venv/bin/python sense_vetter_web/test/rank_parity.py SHEET.xlsx OUT.json
# The sheet's Suggestion / Suggested by become App?/Tier (vetted_senses.suggestion_letters), as the
# page does. Read-only: the sheet is not changed.
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import sense_ranking  # noqa: E402
import sense_rows  # noqa: E402
import vetted_senses  # noqa: E402

sheet, out = sys.argv[1], sys.argv[2]
header, rows = vetted_senses._sheet_rows(sheet)
col = {}
for i, name in enumerate(header):
    col.setdefault(name, i)
sense_name = next(n for n in sense_rows.HEADER if n.startswith("Wiktionary Sense"))


def shaped(row):
    get = lambda name: row[col[name]] if name in col and col[name] < len(row) else ""
    app, tier = vetted_senses.suggestion_letters(get("Suggestion"), get("Suggested by"))
    out_row = []
    for name in sense_rows.HEADER:
        if name == "App?":
            out_row.append(app)
        elif name == "Tier":
            out_row.append(tier)
        elif name == sense_name:
            out_row.append(get(sense_name) if sense_name in col else get("Wiktionary Sense"))
        else:
            out_row.append(get(name))
    return out_row


glosses = sense_ranking.load_glosses(os.path.join(os.path.dirname(sense_ranking.__file__), "word-list.csv"))
senses = sense_ranking.senses_from_rows((shaped(r) for r in rows), glosses)
sense_ranking.rank(senses, glosses)
result = {f"{s['word'].lower()}\0{s['label']}": [s["score"], [list(w) for w in s["why"]], s["gloss_pos"]]
          for s in senses.values()}
with open(out, "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False)
print(f"{len(result)} senses ranked -> {out}")
