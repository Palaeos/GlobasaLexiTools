"""Reader data of the quadrant-frame letters, built tier by tier and resumable (step 4, 2026-12-10). For every letter: the human
reader's descriptor (human_reader / Rust reader_descs) under its 6 transforms (as is, turned 180 twice, two quarter turns, mirror,
flip) at the 3 reading sizes of feature_code.py, projected on a FIXED 128-dimensional basis (BASIS_K) per size and stored as float16.
Narrow drawings (FP.narrow_ok) get a second set at the narrow width. The basis is fitted once on a stratified sample (up to
BASIS_PER letters per stroke count, sharp and rounded, so tier 4 extends the files without a rebuild) and its remainder is checked on
held-out letters per size and transform (noise units, d / (2 noise)); later tiers never change it.
Files in READER_DIR (default /media/paleos/Warehouse2/Language/Claude/quad_reader, FRAME=quads):
  basis_{size}.npz, basis_report.json   mean (d,), V (K, d), per size
  letters_t{tier}.npy                   uint32 stroke masks of the tier (quad_frame.PIECES bits), generation order of quad_code.letters
  tier{t}_{chunk:05d}.npz               masks, D (n, 3, 6, K) float16, narrow_idx, Dn (m, 3, 6, K) float16
  manifest.json                         tiers done, counts, skipped (SKIP_FILE: a bool npy per tier, true = not computed now)
Own-cost skip (plan): letters whose own cost for every onset exceeds what that onset could gain, or that pass the complexity cap,
need not be computed; SKIP_FILE_t{tier}.npy marks them (written by the search once a fit exists). A missing record is never "bad":
ondemand(masks) computes any letter's data later. Without a fit the share skipped is 0.
Commands (no argparse, env only):  python quad_reader_build.py basis ; TIERS=1,2 python quad_reader_build.py build
Env: READER_DIR, TIERS (default 1), CHUNK (default 1000), RAYON_NUM_THREADS (the caller sets it; <= 2), BASIS_PER (default 150),
EXACT_W (narrow drawings at their exact width)."""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["FRAME"] = "quads"
import feature_params as FP                    # noqa: E402
import human_reader as HR                      # noqa: E402
import quad_code as QC                         # noqa: E402
import quad_frame as Q                         # noqa: E402

DIR = os.environ.get("READER_DIR", "/media/paleos/Warehouse2/Language/Claude/quad_reader")
SIZES = [(HR.CW, HR.CH), (7, 9), (5, 7)]
K = int(os.environ.get("BASIS_K", 128))   # 64 left up to 1.0 noise units on the pooled 6 transforms (rounded, narrow); 128: max .003
CHUNK = int(os.environ.get("CHUNK", 1000))
EXACT_W = os.environ.get("EXACT_W", "0") == "1"   # narrow drawings at their exact width (2026-12-29, NARROW_W=.375)
os.makedirs(DIR, exist_ok=True)
fast = HR._fast()
assert fast is not None, "needs the Rust reader (globasa_fast)"
PARAMS = HR._params()


def glyph(mask, rounded=False):
    return HR._tuples([[tuple(p) for p in l] for l in Q.realize(QC.bits(mask), rounded)])


def descs(masks, size, narrow=False, rounded=False):
    """(6, n, d) float32 descriptors of the letters at one reading size (all 6 transforms)."""
    w, h = size
    wn = w
    if narrow:                                    # whole pixels: .45 and .375 are the same at 7 x 9 and 5 x 7 px; EXACT_W=1 keeps the fraction
        wn = w * FP.NARROW_W / FP.ASPECT if EXACT_W else max(3, round(w * FP.NARROW_W / FP.ASPECT))
    gl = [glyph(m, rounded) for m in masks]
    flat, d = fast.reader_descs(gl, [(float(wn), float(h))] * len(gl), float(w), float(h), PARAMS, 6)
    return np.asarray(flat, np.float32).reshape(6, len(gl), d)


def narrow_of(mask):
    return FP.narrow_ok([Q.PIECES[i]["name"] for i in QC.bits(mask)])


def fit_basis():
    import random
    rnd = random.Random(2)
    per = int(os.environ.get("BASIS_PER", 150))
    by = {}
    for m in QC.letters((1 << Q.NP) - 1):
        by.setdefault(bin(m).count("1"), []).append(m)
    sample = []
    for k, v in sorted(by.items()):
        sample += rnd.sample(v, min(len(v), per))
    rounded = [m for m in sample if Q.has_corner(QC.bits(m)) and Q.rounding_verdict(QC.bits(m))["ok"]]
    rounded = rnd.sample(rounded, min(len(rounded), 600))
    nar = [m for m in sample if narrow_of(m)]
    nar = rnd.sample(nar, min(len(nar), 400))
    items = [(m, False, False) for m in sample] + [(m, True, False) for m in rounded] + [(m, False, True) for m in nar]
    rnd.shuffle(items)
    cut = len(items) * 2 // 3
    report = {"letters": len(items), "sharp": len(sample), "rounded": len(rounded), "narrow": len(nar), "sizes": {}}
    for size in SIZES:
        X = []
        for flag in ((False, False), (True, False), (False, True)):
            sel = [m for m, r, n in items if (r, n) == flag]
            if sel:
                X.append(descs(sel, size, narrow=flag[1], rounded=flag[0]))        # (6, n, d)
        # pool transforms: rows = letter x transform
        rows = np.concatenate([x.reshape(-1, x.shape[-1]) for x in X])
        nrows = len(rows)
        tr_n = nrows * 2 // 3
        idx = np.random.default_rng(0).permutation(nrows)
        mu = rows[idx[:tr_n]].mean(0)
        _, _, Vt = np.linalg.svd(rows[idx[:tr_n]] - mu, full_matrices=False)
        V = Vt[:K]
        te = rows[idx[tr_n:]] - mu
        res = np.linalg.norm(te - (te @ V.T) @ V, axis=1) / (2 * HR.HUMAN_NOISE)
        np.savez(os.path.join(DIR, f"basis_{size[0]}x{size[1]}.npz"), mean=mu, V=V.astype(np.float32))
        report["sizes"][f"{size[0]}x{size[1]}"] = {"dim": int(rows.shape[1]), "rows": int(nrows), "remainder_median": float(np.median(res)),
                                                   "remainder_p99": float(np.percentile(res, 99)), "remainder_max": float(res.max())}
        print(size, report["sizes"][f"{size[0]}x{size[1]}"], flush=True)
    json.dump(report, open(os.path.join(DIR, "basis_report.json"), "w"), indent=1)


def load_basis():
    return [np.load(os.path.join(DIR, f"basis_{w}x{h}.npz")) for w, h in SIZES]


def encode(masks, basis, rounded=False, narrow=False):
    """(n, 3, 6, K) float16 codes of the letters at the 3 sizes."""
    out = np.zeros((len(masks), len(SIZES), 6, K), np.float16)
    for s, (size, b) in enumerate(zip(SIZES, basis)):
        D = descs(masks, size, narrow=narrow, rounded=rounded)
        out[:, s] = ((D - b["mean"]) @ b["V"].T).transpose(1, 0, 2).astype(np.float16)
    return out


def ondemand(masks, rounded=False):
    """Reader codes of any letters (a letter skipped or not yet built), as stored in the chunks."""
    return encode(list(masks), load_basis(), rounded)


def build(tiers):
    basis = load_basis()
    man_p = os.path.join(DIR, "manifest.json")
    man = json.load(open(man_p)) if os.path.exists(man_p) else {}
    for t in tiers:
        lp = os.path.join(DIR, f"letters_t{t}.npy")
        if not os.path.exists(lp):
            ms = np.array([m for m in QC.letters((1 << Q.NP) - 1) if QC.tier_of(m) == t], np.uint32)
            np.save(lp, ms)
        ms = np.load(lp)
        sp = os.path.join(DIR, f"SKIP_FILE_t{t}.npy")
        skip = np.load(sp) if os.path.exists(sp) else np.zeros(len(ms), bool)
        t0 = time.time()
        done = 0
        for c in range(0, len(ms), CHUNK):
            fp = os.path.join(DIR, f"tier{t}_{c // CHUNK:05d}.npz")
            if os.path.exists(fp):
                continue
            sel = np.where(~skip[c:c + CHUNK])[0] + c
            m = [int(x) for x in ms[sel]]
            D = encode(m, basis)
            nidx = [i for i, x in enumerate(m) if narrow_of(x)]
            Dn = encode([m[i] for i in nidx], basis, narrow=True) if nidx else np.zeros((0, 3, 6, K), np.float16)
            np.savez(fp + ".tmp.npz", masks=np.array(m, np.uint32), D=D, narrow_idx=np.array(nidx, np.int32), Dn=Dn)
            os.replace(fp + ".tmp.npz", fp)
            done += len(m)
            print(f"tier {t} chunk {c // CHUNK} of {-(-len(ms) // CHUNK)}: {done} letters, {(time.time() - t0) / max(1, done) * 1000:.1f} ms each", flush=True)
        man[f"tier{t}"] = {"letters": int(len(ms)), "skipped": int(skip.sum()), "chunk": CHUNK, "complete": True}
        json.dump(man, open(man_p, "w"), indent=1)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "basis":
        fit_basis()
    else:
        build([int(x) for x in os.environ.get("TIERS", "1").split(",")])
