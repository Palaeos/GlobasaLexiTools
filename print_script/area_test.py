"""Test: compactness per page AREA, not per line (user, 2026-12-08: criterion 4).

The derivative's marks sit in zones above and below the letter, so its line pitch (from the mark layout,
1.83 em at 13 px) is set by the canvas, not by reading. Question: how much does line pitch cost in bits per
fixation (neighbouring-line crowding), and what page area per Globasa letter does each script need at the
pitch where reading is (nearly) unhurt?

Uses saccade_info.py's own model: its source up to the derivative ladder runs here (calibration and reader
tables come from their caches), then the chosen 13 px layout is scored over a pitch sweep with the fast
crowding scorer (bits, letters, glyphs >= 80%), and the full scorer with word identification at three pitches.
Latin lowercase at the derivative's em size, same sweep. Area per letter = line length / letters x pitch (px^2).
Writes out/area_test.json.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("SECTIONS", "derivative")         # no Latin ladder, no references
src = open(os.path.join(HERE, "saccade_info.py"), encoding="utf8").read()
cut = src.index("TIE_EPS, TIE_TOP")
sys.argv = [os.path.join(HERE, "saccade_info.py")]
M = {"__name__": "saccade_info_area", "__file__": os.path.join(HERE, "saccade_info.py")}
exec(compile(src[:cut], "saccade_info.py", "exec"), M)
np = M["np"]

H = int(os.environ.get("H", 13))
row = min((r for r in M["MARK_ROWS"] if r["config"] == "vowels + -n" and r["side"] == "both sides"
           and r["scale"] == 1.5), key=lambda r: abs(r["h"] - H))
M.setdefault("MARKS", {}).clear()
M["MARKS"].update({mk: (s.split()[0], tuple(s.split()[1].split("-"))) for mk, s in row["marks"].items()})
T = M["derivative_tables"](row["config"], row["marks"], H, row["scale"])
BEAR = .03                                               # the chosen layout's extra bearing
em = H / M["EM_PER_H"]
rows_canvas = 1 + 2 * M["zone"](H, row["scale"])
min_pitch = rows_canvas * M["EM_PER_H"]                  # canvas height in em: lines touch below this
wd = H * M["ASPECT"] * T["wf"][T["types"]]
line_px = float((wd + (BEAR + .1) * em).sum() + M["SPACE_EM"] * em * (len(T["ends"]) - 1))
der_px_per_letter = line_px / float(T["letters"].sum())
pitches = sorted({round(v, 3) for v in np.r_[np.linspace(min_pitch, 2.4, 9), row["line_pitch_em"]]})
out = {"h": H, "px_per_em": round(em, 2), "canvas_em": round(min_pitch, 3), "layout_pitch_em": row["line_pitch_em"],
       "derivative": [], "latin": []}
print(f"derivative h {H} px ({em:.1f} px/em): canvas {min_pitch:.2f} em, layout pitch {row['line_pitch_em']:.2f} em, "
      f"{der_px_per_letter:.2f} px of line per letter")
full_at = {pitches[0], row["line_pitch_em"], pitches[-1]}
for p in pitches:
    sc = M["derivative_scores"](T, H, BEAR, p, fast=True)
    r = {"pitch_em": p, "bits": round(sc["bits"], 2), "letters": round(sc["letters"], 2),
         "px2_per_letter": round(der_px_per_letter * p * em, 1)}
    if p in full_at:
        w = M["derivative_scores"](T, H, BEAR, p, words=True)
        r.update({k: round(float(w[k]), 3) for k in ("fixated_ctx_right", "next_ctx_right", "next_right")})
    r["letters_per_kpx2"] = round(1000 / r["px2_per_letter"], 2)
    out["derivative"].append(r)
    print("  " + "  ".join(f"{k} {v}" for k, v in r.items()), flush=True)

# Latin at the nearest integer px/em to the derivative's em
ppem = int(round(em))
lat_px_per_letter = float((M["LAT_ADV"][M["LT"]].sum() + M["SPACE_EM"] * (len(M["WORDS"]) - 1)) * ppem / len(M["LT"]))
print(f"Latin lowercase {ppem} px/em: {lat_px_per_letter:.2f} px of line per letter")
for p in (1.0, 1.1, 1.2, 1.35, 1.5, 1.8):
    M["LATIN_PITCH"] = p
    sc = M["latin_scores"](ppem, words=p in (1.0, 1.2, 1.8))
    r = {"pitch_em": p, "bits": round(sc["bits"], 2), "letters": round(sc["letters"], 2),
         "px2_per_letter": round(lat_px_per_letter * p * ppem, 1)}
    if "next_ctx_right" in sc:
        r.update({k: round(float(sc[k]), 3) for k in ("fixated_ctx_right", "next_ctx_right", "next_right")})
    r["letters_per_kpx2"] = round(1000 / r["px2_per_letter"], 2)
    out["latin"].append(r)
    print("  " + "  ".join(f"{k} {v}" for k, v in r.items()), flush=True)
with open(os.path.join(HERE, "out", "area_test.json"), "w", encoding="utf8") as fh:
    json.dump(out, fh, indent=1)
print("wrote out/area_test.json")
