"""The Word Selector's API as plain functions: "Word Selector.py" (Flask) wraps them as
/api/* routes, and the web Word Selector's Pyodide worker (web_selector/) calls the same
functions. Arguments and results are JSON-ready dicts; writes (overrides, decisions,
dossiers, Reddit posts on disk) stay with the caller.
"""

import hashlib
import json
import time

from . import backend, collision, contrasts, dossier, field, methodology, pipeline, reddit
from .align import distance, edit_count
from .languages import LANGS
from .sources import seeds as seeds_src, wikidata, wiktionary


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def _key(concept, overrides):
    return hashlib.sha1(json.dumps([concept, overrides], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


PROGRESS = {"stage": "", "started": 0.0, "running": False}
_listeners = []         # the browser worker posts each stage to the page
_cache = {}
_prepared = {}
_contrast_cache = {}


def on_progress(fn):
    _listeners.append(fn)


def _progress(stage):
    PROGRESS["stage"] = stage
    for fn in _listeners:
        fn(stage)


def run_cached(concept, overrides):
    """Gather-and-cluster (pipeline.prepare) is cached apart from the cluster
    selection, so ticking other clusters and blending again reuses it."""
    k = _key(concept, overrides)
    if k not in _cache:
        PROGRESS.update(stage="Starting", started=time.time(), running=True)
        try:
            kp = _key({x: v for x, v in concept.items() if x != "blend"}, overrides)
            if kp not in _prepared:
                _prepared.clear()           # one prepared concept at a time (memory)
                _prepared[kp] = pipeline.prepare(concept, overrides, progress=_progress)
            _cache[k] = pipeline.finish(_prepared[kp], concept.get("blend"), progress=_progress)
            while len(_cache) > 20:         # keep the latest results only
                _cache.pop(next(iter(_cache)))
        finally:
            PROGRESS["running"] = False
    return _cache[k]


def langs():
    return [{"code": l["code"], "basa": l["basa"], "family": l["family"]} for l in LANGS]


def senses(word, wiki="en"):
    """Translation-table senses of a headword in any built edition (wiki=en default)."""
    word = word.strip()
    if not word:
        return []
    return [{k: v for k, v in s.items() if k != "trans"} for s in wiktionary.senses_in(wiki, word)]


def editions():
    return seeds_src.editions()


def expand(text):
    seeds = seeds_src.parse(text)
    return {"seeds": seeds, **seeds_src.expand(seeds), "own": seeds_src.tuple_senses(seeds)}


def field_sweep(terms, spread=True):
    """Semantic-field sweep in native editions' own glosses (no English pivot)."""
    out = field.sweep(terms, spread_terms=spread)
    if backend.use_shards():
        out["fallback"] = field.WEB_NOTE
    return out


def field_status():
    out = {"editions": field.editions(), "status": field.STATUS}
    if backend.use_shards():
        out["fallback"] = field.WEB_NOTE
    return out


def article(lang, title):
    try:
        qid, titles = wikidata.langlinks(lang, title)
    except Exception as e:
        raise ApiError(502, f"Wikipedia unreachable: {e}")
    if not titles:
        raise ApiError(404, "no such article")
    return {"qid": qid, "title": titles.get(lang, title), "n_langs": len(titles)}


def wdsearch(q, lang="en"):
    try:
        return wikidata.search(q, lang)
    except Exception as e:
        raise ApiError(502, f"Wikidata unreachable: {type(e).__name__}")


def run(concept, overrides):
    res = run_cached(concept, overrides)
    for w in res["words"]:      # historical Han, confirmed by another Sinosphere word of the concept
        w["han_shown"] = pipeline.display_han(w, res["words"])
        w["han_unconfirmed"] = pipeline.han_unconfirmed(w, res["words"])
    for c in res["clusters"]:
        c["lexiliasel"] = pipeline.lexiliasel(c)
        for m in c["members"]:
            m["han_shown"] = pipeline.display_han(m, c)
        c["methodology"] = methodology.for_cluster(c)
        for p in c.get("proposals") or []:
            p["methodology"] = methodology.for_proposal(p)
    for q in res.get("team_questions", []):
        q["methodology"] = methodology.justify(["BLEND", "loose resemblances not counted"])
    try:
        hint = contrasts.suggestion(concept)
    except Exception as e:      # the hint is optional; never sink the run
        hint = {"suggest": False, "reason": f"unavailable: {e}"}
    return {**res, "contrast_hint": hint}


def entry(lang, word):
    """A source word's own-language Wiktionary senses, to investigate its meaning."""
    info = wiktionary.lookup(lang, word)
    return {"lang": lang, "word": word, "senses": [{"pos": s["pos"], "gloss": s["gloss"], "tags": s["tags"]}
                                                  for s in info["senses"]][:30],
            "etym": info["etym"][:8], "ipa": info["ipa"][:3], "roman": info["roman"][:3]}


def progress():
    """The running pipeline's current stage, for the page to show while it waits."""
    return {**PROGRESS, "elapsed": round(time.time() - PROGRESS["started"]) if PROGRESS["running"] else 0}


def methodology_passages():
    """Every passage of the methodology, Q&A and grammar phonotactics, for the reader."""
    return methodology.passages()


def find_contrasts(concept, overrides):
    """Auto-pivot sweep: contrasts the source languages make inside this concept."""
    k = _key(concept, overrides)
    if k not in _contrast_cache:
        res = run_cached(concept, overrides)
        _contrast_cache[k] = contrasts.summarize(contrasts.auto_pivot(res["words"], concept))
    return {"contrasts": _contrast_cache[k]}


def make_dossier(concept, overrides, cluster=0, form=None):
    res = run_cached(concept, overrides)
    d = dossier.build(concept, res, int(cluster), form)
    return {"dossier": d, "markdown": dossier.to_markdown(d)}


def reddit_markdown(concept, overrides, form=None, max_props=6):
    """The current result as a Reddit post (Markdown); the caller saves it."""
    res = run_cached(concept, overrides)
    return reddit.to_reddit(concept, res, chosen_form=form, max_props=int(max_props))


def check(form, concept=None, overrides=None, cluster=0):
    """Evaluate a form the user typed: collisions + closeness to a cluster's sources."""
    form = form.strip().lower()
    rep = collision.check(form)
    dists = []
    if concept:
        res = run_cached(concept, overrides or {})
        c = res["clusters"][int(cluster)]
        for m in [m for m in c["members"] if m["forms"]]:
            n, close = edit_count(form, m["forms"][0])
            dists.append({"lang": m["lang"], "word": m["word"], "han": pipeline.display_han(m, c),
                          "form": m["forms"][0], "edits": n,
                          "d": round(distance(form, m["forms"][0], normalized=True), 3)})
    return {"collision": rep, "distances": sorted(dists, key=lambda x: x["d"]),
            "derivatives": dossier.derivatives(form),
            "unattested_clusters": dossier.unattested_clusters(form)}
