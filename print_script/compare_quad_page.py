"""Step 3 check: quad_frame.py (Python) against the page geometry (design_space.html, geom.js) on a dump of masks from
dump_quad.js (path argument): validity (upright + turned 180), box fill, connectivity (grid and geometric), qualifying corner,
rounding verdict, pen strokes (sharp and rounded) and drawings (arcs sampled 8 times)."""
import json, sys
import quad_frame as Q
d = json.load(open(sys.argv[1]))
bad = {}
worst = 0.
n_draw = 0
for r in d:
    ids = r["ids"]
    chk = {"valid": Q.valid_sharp(ids) == r["valid"], "fills": Q.fills(ids) == r["fills"],
           "grid": Q.connected_grid(ids) == r["cg"], "geom": Q.connected_geom(ids) == r["cgeom"],
           "corner": Q.has_corner(ids) == r["corner"]}
    if r["valid"]:
        v = Q.rounding_verdict(ids)
        chk["verdict"] = v["ok"] == r["rv"] and (v["ok"] or v["kind"] == r["rk"])
        chk["pen"] = Q.pen_strokes(ids, False) == r["pen"]
        chk["penR"] = Q.pen_strokes(ids, True) == r["penR"]
        if "draw" in r:
            n_draw += 1
            P = Q.realize(ids, True, 8)
            ok = len(P) == len(r["draw"]) and all(len(a) == len(b) for a, b in zip(P, r["draw"]))
            if ok:
                for a, b in zip(P, r["draw"]):
                    for p, q in zip(a, b):
                        worst = max(worst, abs(p[0] - q[0]), abs(p[1] - q[1]))
            chk["draw"] = ok
    for k, v in chk.items():
        if not v:
            bad.setdefault(k, []).append(r["m"])
print(len(d), "masks;", n_draw, "drawings; largest coordinate difference", f"{worst:.2e}")
print("mismatches:", {k: len(v) for k, v in bad.items()} or "none")
for k, v in bad.items():
    print(" ", k, [Q.PIECES[i]["name"] for i in next(r["ids"] for r in d if r["m"] == v[0])])
