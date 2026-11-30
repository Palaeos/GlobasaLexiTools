# Parity of the web Word Selector's data layer: the same API calls (word_selection/api.py) on the
# native LMDBs and on the static shards (web_selector/build_shards.py) must give identical JSON.
# Tier: script (test). Both sides run the web profile (no KaamelDict / Camel Morph, MeCab IPAdic
# for Japanese without a romanization), so any difference is a data-layer bug; a third run on the
# full native profile counts what the browser's labelled fallbacks change.
#
#   nice venv/bin/python web_selector/test_parity.py          20 concepts, report + exit 1 on a diff
#   WS_PARITY_WORDS=water,tea ... test_parity.py              other concepts
#   WS_SHARDS=dir                                             the shard directory (default: build output)
# Writes web_selector/parity_report.json (per call: identical or the differing JSON paths).
# Each side is a child process (the backend is chosen at import), capped by memlimit (GLOBASA_MEM_GB).

import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.environ.get("WS_PARITY_WORDS", "water,fire,tree,mountain,river,house,book,eat,happiness,star,"
                                          "salt,bridge,king,tea,rice,horse,moon,red,school,telephone").split(",")
CONTRAST_WORDS = 3                 # auto-pivot contrasts are slow: the first few concepts only
SCRATCH = os.environ.get("WS_PARITY_OUT", "/media/paleos/Warehouse2/Language/Claude/word_selector_parity")
REPORT = os.path.join(HERE, "parity_report.json")


def side(out_path):
    """One backend (chosen by the environment): every call's JSON, in order."""
    sys.path.insert(0, ROOT)
    from word_selection import api, backend
    calls = []

    def call(name, fn, *args):
        t = time.time()
        try:
            got = fn(*args)
        except Exception as e:      # a failing call is a result too (both sides must fail alike)
            got = {"exception": f"{type(e).__name__}: {e}"}
        calls.append({"call": name, "args": json.loads(json.dumps(args, ensure_ascii=False, default=str)),
                      "result": json.loads(json.dumps(got, ensure_ascii=False, default=list)),
                      "seconds": round(time.time() - t, 2)})
        return got

    for i, word in enumerate(WORDS):
        senses = call("senses", api.senses, word, "en")
        if not senses or "exception" in senses:
            continue
        s = senses[0]
        concept = {"label": word, "word_class": "b", "wikt_senses": [["en", word, s["pos"], s["sense"]]],
                   "qids": [], "articles": [], "seeds": [], "taxa": [], "excluded": [], "no_word": []}
        res = call("run", api.run, concept, {})
        call("dossier", api.make_dossier, concept, {}, 0, None)
        clusters = res.get("clusters") or []
        form = next((p["form"] for p in (clusters[0].get("proposals") or [])), word) if clusters else word
        call("check", api.check, form, concept, {}, 0)
        call("reddit", api.reddit_markdown, concept, {}, None, 6)
        for w in (res.get("words") or [])[:4]:
            call("entry", api.entry, w["lang"], w["word"])
        if i < CONTRAST_WORDS:
            call("contrasts", api.find_contrasts, concept, {})
    call("expand", api.expand, "ja:妖怪, cmn:妖怪, de:Gespenst")
    call("field", lambda t: {k: v for k, v in api.field_sweep(t).items() if k not in ("took", "fallback")},
         "ja:妖怪")
    call("senses_de", api.senses, "Topf", "de")
    call("methodology", api.methodology_passages)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"backend": backend.BACKEND, "web_profile": backend.WEB_PROFILE, "stats": backend.stats(),
                   "calls": calls}, f, ensure_ascii=False)


def diff_paths(a, b, path="", out=None):
    out = [] if out is None else out
    if type(a) is not type(b):
        out.append(path or "/")
    elif isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}/{k}")
            else:
                diff_paths(a[k], b[k], f"{path}/{k}", out)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append(f"{path}[len {len(a)} vs {len(b)}]")
        for i, (x, y) in enumerate(zip(a, b)):
            diff_paths(x, y, f"{path}[{i}]", out)
    elif a != b:
        out.append(path or "/")
    return out


def run_side(name, env):
    out = os.path.join(SCRATCH, f"{name}.json")
    t = time.time()
    subprocess.run(["nice", sys.executable, os.path.abspath(__file__), "--side", out],
                   env={**os.environ, "PYTHONHASHSEED": "0", **env}, check=True)
    print(f"{name}: {time.time() - t:.0f} s", flush=True)
    with open(out, encoding="utf-8") as f:
        return json.load(f)


def compare(a, b):
    rows = []
    for x, y in zip(a["calls"], b["calls"]):
        paths = diff_paths(x["result"], y["result"])
        rows.append({"call": x["call"], "args": str(x["args"])[:120], "identical": not paths,
                     "diffs": paths[:20], "n_diffs": len(paths), "seconds": [x["seconds"], y["seconds"]]})
    if len(a["calls"]) != len(b["calls"]):
        rows.append({"call": "(call count)", "identical": False, "n_diffs": 1,
                     "diffs": [f"{len(a['calls'])} vs {len(b['calls'])}"]})
    return rows


def summary(rows):
    by = {}
    for r in rows:
        s = by.setdefault(r["call"], [0, 0])
        s[0] += r["identical"]
        s[1] += 1
    return {k: f"{v[0]}/{v[1]} identical" for k, v in by.items()}


if sys.argv[1:2] == ["--side"]:
    side(sys.argv[2])
else:
    os.makedirs(SCRATCH, exist_ok=True)
    native_web = run_side("native_web", {"WS_BACKEND": "lmdb", "WS_WEB_PROFILE": "1"})
    shards = run_side("shards", {"WS_BACKEND": "shards"})
    native_full = run_side("native_full", {"WS_BACKEND": "lmdb", "WS_WEB_PROFILE": "0"})
    parity = compare(native_web, shards)
    fallback = compare(native_full, shards)
    report = {"words": WORDS, "parity (native web profile vs shards)": summary(parity),
              "fallback effect (native full vs shards)": summary(fallback),
              "shard fetches": shards["stats"], "parity_rows": [r for r in parity if not r["identical"]],
              "fallback_rows": [r for r in fallback if not r["identical"]]}
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: report[k] for k in list(report)[:4]}, ensure_ascii=False, indent=1))
    bad = [r for r in parity if not r["identical"]]
    for r in bad[:10]:
        print("DIFF", r["call"], r["args"], r["diffs"][:5])
    print(f"report: {REPORT}")
    sys.exit(1 if bad else 0)
