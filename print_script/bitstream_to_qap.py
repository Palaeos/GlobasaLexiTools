"""A bitstream alphabet in the letter-set layout saccade_info.py / derivative_glyphs.py read (user, 2026-12-08: "the
goal of the bitstream encoding is as a means to deliver as much information per saccade as possible"), so every
bitstream variant is scored by bits per fixation like the QAP sets.
Env: CODE_ASSIGN (code_assign json, row CODE_ROW), CODA_CODE (coda_code json: forms in its slot, CODA_H high on the
baseline), FRAME (the frame the codes are written in), TAG -> writes out/tejameskri_v3_qap{TAG}.json with
"assignment" (codes), "lines" (unit-square polylines per letter) and "coda" forms; run saccade_info with QAP_TAG=TAG.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import feature_params as FP   # noqa: E402

ca = json.load(open(os.environ["CODE_ASSIGN"], encoding="utf8"))
row = ca["results"][int(os.environ.get("CODE_ROW", 0))]
cc = json.load(open(os.environ["CODA_CODE"], encoding="utf8"))
ch = float(cc.get("coda_h", 1.))
forms = cc.get("codas") or cc.get("assignment") or {}
lines = {c: [[list(p) for p in l] for l in FP.realize(code)] for c, code in row["letters"].items()}
coda = {}
for c, code in forms.items():
    code = code if isinstance(code, str) else code.get("code")
    coda[c] = {"of_shape": code, "lines": [[[x, 1 - ch + y * ch] for x, y in l] for l in FP.realize(code)]}
out = {"method": "bitstream (code_assign + coda_code), bitstream_to_qap.py", "assignment": row["letters"],
       "lines": lines, "widths": {c: FP.width_of(code) / FP.ASPECT for c, code in row["letters"].items()}, "coda": {"reduced_width_of_letter": float(cc.get("coda_w", 5 / 9)), "forms": coda},
       "source": {"code_assign": os.environ["CODE_ASSIGN"], "coda_code": os.environ["CODA_CODE"],
                  "frame": FP.FRAME}}
tag = os.environ.get("TAG", "_bits")
json.dump(out, open(os.path.join(HERE, "out", f"tejameskri_v3_qap{tag}.json"), "w"), indent=1, ensure_ascii=False)
print(f"wrote out/tejameskri_v3_qap{tag}.json: {len(lines)} letters, codas {sorted(coda)}")
