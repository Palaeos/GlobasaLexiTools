"""A quadrant-frame onset assignment (code_assign result, FRAME=quads) as a letter set for saccade_info (out/tejameskri_v3_qap{TAG}.json).
Template = QAP_TEMPLATE (default out/tejameskri_v3_qap_pn2.json): its codas stay; the null onset is the ring (a full circle in the wide
letter box; until 2026-12-28 it was wrongly the template's own null onset, the arch LRTM7~), the other 20 letters are drawn from their quad-frame codes. Env: CODE_ASSIGN (json), RUN (index into results[0].all_runs; default
-1 = the best), TAG, NULL_W. Prints the letters so the set can be named."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("FRAME", "quads")
import feature_params as FP   # noqa: E402

ca = json.load(open(os.environ["CODE_ASSIGN"], encoding="utf8"))["results"][0]
run = int(os.environ.get("RUN", -1))
letters = ca["letters"] if run < 0 else ca["all_runs"][run]["letters"]
tpl = json.load(open(os.environ.get("QAP_TEMPLATE", os.path.join(HERE, "out", "tejameskri_v3_qap_pn2.json")), encoding="utf8"))
out = json.loads(json.dumps(tpl))
for c, code in letters.items():
    if c == "∅" and code.rstrip("~") == "[ab][ad][bc][cf][dg][fi][gh][hi]":      # another carrier (code_assign FREE_NULL=1) is drawn from its code
        out["assignment"][c] = code
        out["lines"][c] = [[[.5 + .5 * math.cos(2 * math.pi * k / 32), .5 + .5 * math.sin(2 * math.pi * k / 32)] for k in range(33)]]
        out["widths"][c] = float(os.environ.get("NULL_W", 1))     # NULL_W: a narrower ring (user, 2026-12-28); .6 = the narrow letters
        continue
    out["assignment"][c] = code
    out["lines"][c] = [[list(p) for p in l] for l in FP.realize(code)]
    out["widths"][c] = FP.width_of(code) / FP.ASPECT
out["method"] = "quadrant-frame onset search (code_assign FRAME=quads), quad_to_qap.py; codas from the template, null onset = ring"
out["source"] = {"code_assign": os.environ["CODE_ASSIGN"], "run": run, "template": "pn2", "frame": FP.FRAME}
tag = os.environ["TAG"]
p = os.path.join(HERE, "out", f"tejameskri_v3_qap{tag}.json")
assert not os.path.exists(p), f"{p} exists: pick a new TAG"
json.dump(out, open(p, "w"), indent=1, ensure_ascii=False)
print(f"wrote {p}: " + " ".join(f"{c}={v}" for c, v in letters.items()))
