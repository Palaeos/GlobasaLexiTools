"""Test: side medials (one-stroke signs right of the onset, v2 design) vs clusters spelled with full letters.

Uses saccade_info.py's model (source up to the derivative ladder; calibration and reader caches as there) with a
QAP letter set (QAP_TAG, default _v5) and the chosen 13 px mark layout (vowels + -n, both sides, x1.5). Both configs
are scored with the same vowel marks, bearing and line pitch at letter heights SIZES: bits and letters per
fixation, word identification in context, and line length per Globasa letter (side medials widen blocks; full-letter
clusters add a glyph). Writes out/side_medial_test{QAP_TAG}.json.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("QAP_TAG", "_v5")
os.environ.setdefault("SECTIONS", "derivative")
src = open(os.path.join(HERE, "saccade_info.py"), encoding="utf8").read()
cut = src.index("TIE_EPS, TIE_TOP")
sys.argv = [os.path.join(HERE, "saccade_info.py")]
M = {"__name__": "saccade_info_side", "__file__": os.path.join(HERE, "saccade_info.py")}
exec(compile(src[:cut], "saccade_info.py", "exec"), M)

SIZES = [int(v) for v in os.environ.get("SIZES", "13,11,9").split(",")]
BEAR = .03
out = {"qap": os.environ["QAP_TAG"], "side_med_w": M["SIDE_MED_W"], "side_med_h": M["SIDE_MED_H"], "rows": []}
for H in SIZES:
    row = min((r for r in M["MARK_ROWS"] if r["config"] == "vowels + -n" and r["side"] == "both sides"
               and r["scale"] == 1.5), key=lambda r: abs(r["h"] - H))
    M.setdefault("MARKS", {}).clear()
    M["MARKS"].update({mk: (s.split()[0], tuple(s.split()[1].split("-"))) for mk, s in row["marks"].items()})
    for cfg in ("vowels + -n", "vowels + -n + side medials"):
        T = M["derivative_tables"](cfg, row["marks"], H, row["scale"])
        sc = M["derivative_scores"](T, H, BEAR, row["line_pitch_em"], words=True)
        em = H / M["EM_PER_H"]
        wd = H * M["ASPECT"] * T["wf"][T["types"]]
        line_px = float((wd + (BEAR + .1) * em).sum() + M["SPACE_EM"] * em * (len(T["ends"]) - 1))
        r = {"h": H, "config": cfg, "bits": round(float(sc["bits"]), 2), "letters": round(float(sc["letters"]), 2),
             "glyphs": int(len(T["types"])), "px_per_letter": round(line_px / float(T["letters"].sum()), 3)}
        r.update({k: round(float(sc[k]), 4) for k in ("fixated_ctx_right", "next_ctx_right", "fixated_right", "next_right")
                  if k in sc})
        out["rows"].append(r)
        print("  " + "  ".join(f"{k} {v}" for k, v in r.items()), flush=True)
with open(os.path.join(HERE, "out", f"side_medial_test{os.environ['QAP_TAG']}.json"), "w", encoding="utf8") as fh:
    json.dump(out, fh, indent=1)
print("wrote", f"out/side_medial_test{os.environ['QAP_TAG']}.json")
