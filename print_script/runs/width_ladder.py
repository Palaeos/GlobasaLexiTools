"""The same letters at other widths: narrow and wide onsets redrawn at given shares of the standard width (.75 letter heights), codas unchanged.
Price of the width goal (user, 2026-12-28: an onset at least about as wide as the average Latin letter = .92, runs/width_yardstick.py).
Checks each letter's gap (.3) and angle (30 degrees) rules at its new width. Usage: runs/width_ladder.py qap_tag new_tag narrow_share wide_share"""
import json
import os
import sys

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, HERE)
import quad_frame as Q       # noqa: E402

tag, new, narrow, wide = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
q = json.load(open(f"{HERE}/out/tejameskri_v3_qap{tag}.json"))
path = f"{HERE}/out/tejameskri_v3_qap{new}.json"
assert not os.path.exists(path), f"{path} exists: pick a new tag"
for c, w in q["widths"].items():
    q["widths"][c] = w = wide if w > .99 else narrow
    if c == "∅":                                    # a ring, not a frame letter
        continue
    ids = [Q.IDX[f + "]"] for f in q["assignment"][c].rstrip("~").split("]") if f]
    turned = [Q.mapped(ids, o) for o in Q.ORI_QUAD]
    bad = [r for l in turned for i, a in enumerate(l) for b in l[i + 1:]
           if (r := Q.pair_check(Q.PIECES[a]["pts"], Q.PIECES[b]["pts"], aspect=w * Q.ASPECT))]
    if bad:
        print(f"{new}: {c} at {w:g} breaks a rule: {bad[0]}")
q["source"]["widths"] = f"{tag} with narrow {narrow:g}, wide {wide:g} (runs/width_ladder.py)"
json.dump(q, open(path, "w"), indent=1, ensure_ascii=False)
