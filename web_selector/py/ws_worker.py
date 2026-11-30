"""Pyodide side of the web Word Selector: answers the page's /api/* requests with the same
functions "Word Selector.py" serves (word_selection/api.py), on the shard backend.

engine.mjs imports this after writing the shipped files into the virtual file system and
setting WS_BACKEND=shards; the worker calls handle(method, path, args_json) per request.
Writes (overrides, decisions, Reddit posts) never reach Python: the page keeps them in
IndexedDB and downloads files (site/adapter.js).
"""

import gzip
import json
import os

from word_selection import backend

api = None      # word_selection.api, imported by install() once the fetcher is in place

ROUTES = {
    ("GET", "/api/langs"): lambda a: api.langs(),
    ("GET", "/api/senses"): lambda a: api.senses(a.get("word", ""), a.get("wiki", "en")),
    ("GET", "/api/editions"): lambda a: api.editions(),
    ("GET", "/api/field/status"): lambda a: api.field_status(),
    ("GET", "/api/article"): lambda a: api.article(a.get("lang", "en"), a.get("title", "")),
    ("GET", "/api/wdsearch"): lambda a: api.wdsearch(a.get("q", ""), a.get("lang", "en")),
    ("GET", "/api/entry"): lambda a: api.entry(a.get("lang", ""), a.get("word", "")),
    ("GET", "/api/progress"): lambda a: api.progress(),
    ("GET", "/api/methodology"): lambda a: api.methodology_passages(),
    ("POST", "/api/expand"): lambda a: api.expand(a.get("seeds", "")),
    ("POST", "/api/field"): lambda a: api.field_sweep(a.get("terms", ""), a.get("spread", True)),
    ("POST", "/api/run"): lambda a: api.run(a["concept"], a.get("overrides", {})),
    ("POST", "/api/contrasts"): lambda a: api.find_contrasts(a["concept"], a.get("overrides", {})),
    ("POST", "/api/dossier"): lambda a: api.make_dossier(a["concept"], a.get("overrides", {}), a.get("cluster", 0),
                                                         a.get("form")),
    ("POST", "/api/reddit"): lambda a: _reddit(a),
    ("POST", "/api/check"): lambda a: api.check(a["form"], a.get("concept"),
                                                a.get("overrides", {}) if a.get("concept") else {},
                                                a.get("cluster", 0)),
}


def _reddit(a):
    md = api.reddit_markdown(a["concept"], a.get("overrides", {}), a.get("form"), a.get("max", 6))
    return {"markdown": md, "chars": len(md)}


def write_fs(rel, gz_bytes):
    """A shipped whole file (files/<rel>.gz) at its repo path in the virtual file system."""
    path = os.path.join(os.getcwd(), rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(gzip.decompress(bytes(gz_bytes)))


def install(fetch_sync, progress):
    """fetch_sync(rel) -> Uint8Array | None (the worker's synchronous XHR); progress(stage)."""
    def fetch(rel):
        got = fetch_sync(rel)
        return None if got is None else bytes(got.to_py())
    backend.set_fetcher(fetch)
    global api
    from word_selection import api as _api
    api = _api
    api.on_progress(lambda stage: progress(stage))
    try:
        import pyodide_http      # requests -> XHR, for Wikidata / Wikipedia (origin=*)
        pyodide_http.patch_all()
    except ImportError:
        pass


def set_mecab(parse):
    backend.set_mecab(lambda text: str(parse(text)))


def handle(method, path, args_json):
    """-> (status, JSON text). A resource still loading -> (0, its name): load it, ask again."""
    fn = ROUTES.get((method, path))
    if fn is None:
        return 404, json.dumps({"error": f"no route {method} {path} in the browser version"})
    try:
        return 200, json.dumps(fn(json.loads(args_json or "{}")), ensure_ascii=False)
    except backend.NeedResource as e:
        return 0, str(e)
    except api.ApiError as e:
        return e.status, json.dumps({"error": e.message})
    except Exception as e:        # as "Word Selector.py": the page shows the error
        import traceback
        traceback.print_exc()
        return 500, json.dumps({"error": f"{type(e).__name__}: {e}"})


def stats():
    return json.dumps(backend.stats())
