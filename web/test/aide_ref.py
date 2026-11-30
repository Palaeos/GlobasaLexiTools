"""Reference for web/test/aide.mjs: the Translation Aide's own Python functions.

Word Viewer.py cannot be imported for this (importing it opens, and may rebuild, the
WordViewerLMDB and starts Flask), so the functions the aide uses are taken from its
source with ast and run on their own: _parse_biltrans, _apply_overrides, _finite_verbs,
_suppress_tense_markers, _build_token_info and the constants they read. _get_gloss is a
stub (glosses are compared separately).

Reads JSON lines on stdin, one request each, and writes one JSON line per request:
  {"op": "parse", "biltrans": s}
  {"op": "apply", "biltrans": s, "overrides": {}, "articles": {}, "mode": m}
  {"op": "tense", "stream": s, "biltrans": s, "tenses": {}, "mode": m}
  {"op": "info", "output": s, "biltrans": s, "mode": m, "togglable": [..]}
  {"op": "run", "mode": m, "text": s, "overrides": {}, "articles": {}, "tenses": {}}
      the aide's /api/translate flow, as Word Viewer.py runs it: the pair's compiled
      modes/<mode>.mode split by _split_mode into front (to lt-proc -b), transfer and
      generation, each half run with bash under ulimit -v, neural steps off (the
      switches of web/dist/pairs/<mode>.json): front -> _apply_overrides -> transfer ->
      _suppress_tense_markers -> generation -> _build_token_info.
Run it under web/test/capped.py (aide.mjs does).
"""
import ast
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DIST = os.path.join(os.path.dirname(HERE), "dist", "pairs")
NATIVE_KB = int(float(os.environ.get("PARITY_NATIVE_GB", "4")) * 1024 * 1024)
WANT = {"_parse_biltrans", "_apply_overrides", "_finite_verbs", "_suppress_tense_markers",
        "_build_token_info", "_mode_langs", "_BILTRANS_RE", "_BILTRANS_UNIT_RE",
        "_VERB_POS_TAGS", "_FINITE_TAGS", "_BARE_PRES_VBPR", "_ASPECT_AUX_LEMMAS",
        "_VBPR_RE", "_STREAMCMD_RE", "_split_mode"}

with open(os.path.join(ROOT, "Word Viewer.py"), encoding="utf-8") as f:
    tree = ast.parse(f.read())
keep = []
for node in tree.body:
    names = ({node.name} if isinstance(node, ast.FunctionDef) else
             {t.id for t in node.targets if isinstance(t, ast.Name)} if isinstance(node, ast.Assign) else set())
    if names & WANT:
        keep.append(node)
wv = {"re": re, "_get_gloss": lambda lemma: ""}
exec(compile(ast.Module(body=keep, type_ignores=[]), "Word Viewer.py", "exec"), wv)
missing = WANT - set(wv)
if missing:
    sys.exit(f"Word Viewer.py: not found: {sorted(missing)}")


_halves = {}


def halves(mode):
    """(front, transfer, gen commands, neural switches) of a mode, as Word Viewer.py splits it."""
    if mode not in _halves:
        with open(os.path.join(DIST, mode + ".json"), encoding="utf-8") as f:
            m = json.load(f)
        lang = m["tgt"] if m["src"] == "qgb" else m["src"]
        compiled = os.path.join(ROOT, "GlobasaTranslation", f"apertium-qgb-{lang}", "modes", mode + ".mode")
        with open(compiled, encoding="utf-8") as f:
            h = wv["_split_mode"](f.read())
        _halves[mode] = (h, sorted({s["neural"] for s in m["steps"] if "neural" in s}))
    return _halves[mode]


def run_half(cmd, text, neural):
    """Word Viewer.py _run_pipeline_half (no setvar), with the memory cap."""
    if not text.endswith("\n"):
        text += "\n"
    env = dict(os.environ, **{k: "0" for k in neural})
    p = subprocess.run(["bash", "-c", f"ulimit -v {NATIVE_KB}; {cmd}"], input=text,
                       capture_output=True, text=True, env=env, timeout=120)
    if p.returncode and not p.stdout.strip():
        raise RuntimeError(f"{cmd[:80]}: {p.stderr.strip()[-300:]}")
    return wv["_STREAMCMD_RE"].sub("", p.stdout).strip()


def run(req):
    h, neural = halves(req["mode"])
    biltrans = run_half(h["front"], req["text"], neural)
    tokens = wv["_parse_biltrans"](biltrans)
    modified = wv["_apply_overrides"](tokens, req.get("overrides", {}), req.get("articles", {}), req["mode"])
    transfer = run_half(h["transfer"], modified, neural)
    transfer, togg = wv["_suppress_tense_markers"](transfer, tokens, req.get("tenses", {}), req["mode"])
    raw = run_half(h["gen"], transfer, neural)
    raw = re.sub(r"\\(.)", r"\1", raw)
    words, inter = wv["_build_token_info"](raw, tokens, req["mode"], togg)
    return {"biltrans": biltrans, "modified": modified, "output": " ".join(words), "words": words,
            "interactions": inter, "togglable": sorted(togg)}


for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    op = req["op"]
    if op == "parse":
        res = wv["_parse_biltrans"](req["biltrans"])
    elif op == "apply":
        res = wv["_apply_overrides"](wv["_parse_biltrans"](req["biltrans"]), req.get("overrides", {}),
                                     req.get("articles", {}), req["mode"])
    elif op == "tense":
        s, togg = wv["_suppress_tense_markers"](req["stream"], wv["_parse_biltrans"](req["biltrans"]),
                                                req.get("tenses", {}), req["mode"])
        res = {"stream": s, "togglable": sorted(togg)}
    elif op == "info":
        words, inter = wv["_build_token_info"](req["output"], wv["_parse_biltrans"](req["biltrans"]),
                                               req["mode"], set(req.get("togglable", [])))
        res = {"words": words, "interactions": inter}
    elif op == "run":
        try:
            res = run(req)
        except Exception as e:      # reported to the test, which fails the case
            res = {"error": str(e)}
    else:
        res = {"error": f"unknown op {op}"}
    sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
    sys.stdout.flush()
