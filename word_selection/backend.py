"""Where the Word Selector's data comes from: the native LMDBs (default) or static shards.

    WS_BACKEND=lmdb      (default) WiktionaryLMDB_concepts/ + WiktionaryLMDB_<ed>/ + word_selection_cache/
    WS_BACKEND=shards    the files written by web_selector/build_shards.py, read from WS_SHARDS
                         (a local directory; in the browser the worker installs a fetcher)
    WS_WEB_PROFILE=1     the browser's reduced paths on the native backend, for parity tests

The shard backend always runs the web profile: no Camel Morph or KaamelDict (GPL) vocalization,
MeCab IPAdic instead of cutlet for Japanese without a romanization, precedent models learned
without them. Every such path is labelled "(fallback: why)" where it changes a result.

Shard layout (build_shards.py writes it; manifest.json lists the families):
    <family>/<hh>/<n>.msgpack.gz   gzip(msgpack({key: value bytes}))   n = crc32(group key) % shards
    files/<name>.gz                whole files (sinosphere.json, precedent models, gloss tables ...)
The group key is the key itself, except for word\\0pos tables (translations, trans_qid, an
edition's translations/senses), grouped by word so one shard answers "all PoS of a word".
"""

import gzip
import io
import json
import os
import sys
import zlib
from collections import Counter, OrderedDict, defaultdict

BACKEND = os.environ.get("WS_BACKEND", "lmdb")
SHARDS = os.environ.get("WS_SHARDS", "/media/paleos/Warehouse2/Language/Claude/word_selector_shards")
IN_BROWSER = sys.platform == "emscripten"
WEB_PROFILE = BACKEND == "shards" or os.environ.get("WS_WEB_PROFILE") == "1"
CACHE_BYTES = int(os.environ.get("WS_SHARD_CACHE_MB", "96")) * 1024 * 1024
# tables keyed word\0pos: grouped by word
BY_WORD = {"concepts/translations", "concepts/trans_qid"} | {
    f"{ed}/{t}" for ed in ("de", "fr", "es", "ja", "zh", "ru", "ko") for t in ("translations", "senses")}

_fetcher = None          # bytes = fetcher(relative path); None when the file does not exist
_stats = Counter()       # fetches / hits / bytes, for the page and the tests


def use_shards():
    return BACKEND == "shards"


def set_fetcher(fn):
    """The browser worker installs its synchronous fetch (sync XHR + LRU) here."""
    global _fetcher
    _fetcher = fn


def _local(path):
    try:
        with open(os.path.join(SHARDS, path), "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def fetch(path):
    """Raw bytes of a shard-store file, or None if there is none."""
    _stats["fetches"] += 1
    data = (_fetcher or _local)(path)
    if data is not None:
        _stats["bytes"] += len(data)
    return data


def stats():
    return dict(_stats)


def group_key(family, key):
    return key.split("\x00", 1)[0] if family in BY_WORD else key


def shard_no(group, n):
    return zlib.crc32(group.encode("utf-8")) % n


def shard_path(family, n_shards, group):
    i = shard_no(group, n_shards)
    return f"{family}/{i % 256:02x}/{i}.msgpack.gz"


_manifest = None


def manifest():
    global _manifest
    if _manifest is None:
        raw = fetch("manifest.json")
        if raw is None:
            raise FileNotFoundError(f"no shard manifest in {SHARDS} (web_selector/build_shards.py writes it)")
        _manifest = json.loads(raw)
    return _manifest


class _LRU:
    """Decoded shards, bounded by their compressed size (the browser's memory)."""

    def __init__(self, limit):
        self.limit, self.size, self.items = limit, 0, OrderedDict()

    def get(self, path):
        if path in self.items:
            self.items.move_to_end(path)
            _stats["hits"] += 1
            return self.items[path][0]
        return None

    def put(self, path, value, cost):
        self.items[path] = (value, cost)
        self.size += cost
        while self.size > self.limit and len(self.items) > 1:
            _, (_, c) = self.items.popitem(last=False)
            self.size -= c


_shards = _LRU(CACHE_BYTES)


def shard(family, group):
    """{key: value bytes} of the shard holding this group ({} if the family has none)."""
    fam = manifest()["families"].get(family)
    if not fam:
        return {}
    path = shard_path(family, fam["shards"], group)
    got = _shards.get(path)
    if got is None:
        import msgpack
        raw = fetch(path)
        got = msgpack.unpackb(gzip.decompress(raw), raw=False) if raw else {}
        _shards.put(path, got, len(raw or b"") + 64)
    return got


def get(family, key):
    """Value bytes of one key (as LMDB's txn.get), or None."""
    return shard(family, group_key(family, key)).get(key)


def keys_with_prefix(family, word):
    """Second key parts of word\\0* in a by-word family, in LMDB (byte) order."""
    prefix = word + "\x00"
    found = [k for k in shard(family, word) if k.startswith(prefix)]
    return [k[len(prefix):] for k in sorted(found, key=lambda k: k.encode("utf-8"))]


_files = {}


def file_bytes(name):
    """A whole file (files/<name>.gz), decompressed; None if not shipped."""
    if name not in _files:
        raw = fetch(f"files/{name}.gz")
        _files[name] = gzip.decompress(raw) if raw is not None else None
    return _files[name]


def file_json(name, tagged=False):
    raw = file_bytes(name)
    if raw is None:
        return None
    return json.loads(raw, object_hook=_untag if tagged else None)


def has_family(family):
    return use_shards() and family in manifest()["families"]


def editions():
    """Foreign editions the shards carry (de fr es ja zh)."""
    return manifest().get("editions", []) if use_shards() else []


# ---------------------------------------------------------------------------
# Tagged JSON: Python containers (tuples, sets, Counters, non-str keys) survive a round
# trip, so models learned natively (precedent) load in the browser without pickle.
# ---------------------------------------------------------------------------

def tag(x):
    if isinstance(x, Counter):
        return {"__c": [[tag(k), tag(v)] for k, v in x.items()]}
    if isinstance(x, defaultdict):
        return {"__dd": [[tag(k), tag(v)] for k, v in x.items()], "f": x.default_factory.__name__}
    if isinstance(x, dict):
        if all(isinstance(k, str) and not k.startswith("__") for k in x):
            return {k: tag(v) for k, v in x.items()}
        return {"__d": [[tag(k), tag(v)] for k, v in x.items()]}
    if isinstance(x, tuple):
        return {"__t": [tag(v) for v in x]}
    if isinstance(x, frozenset):
        return {"__fs": sorted((tag(v) for v in x), key=repr)}
    if isinstance(x, set):
        return {"__s": sorted((tag(v) for v in x), key=repr)}
    if isinstance(x, list):
        return [tag(v) for v in x]
    if x is None or isinstance(x, (str, int, float, bool)):
        return x
    raise TypeError(f"cannot tag {type(x).__name__}")


def _hashable(v):
    if isinstance(v, list):
        return tuple(_hashable(x) for x in v)
    return v


_FACTORIES = {"list": list, "int": int, "set": set, "dict": dict, "Counter": Counter}


def _untag(d):
    if "__t" in d and len(d) == 1:
        return tuple(d["__t"])
    if "__s" in d and len(d) == 1:
        return set(d["__s"])
    if "__fs" in d and len(d) == 1:
        return frozenset(d["__fs"])
    if "__c" in d and len(d) == 1:
        return Counter({_hashable(k): v for k, v in d["__c"]})
    if "__d" in d and len(d) == 1:
        return {_hashable(k): v for k, v in d["__d"]}
    if "__dd" in d:
        out = defaultdict(_FACTORIES[d["f"]])
        out.update({_hashable(k): v for k, v in d["__dd"]})
        return out
    return d


def dumps_tagged(x):
    return json.dumps(tag(x), ensure_ascii=False, separators=(",", ":"))


def gzip_bytes(data):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9, mtime=0) as f:
        f.write(data)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# MeCab (IPAdic) for Japanese without a romanization: cutlet (UniDic) cannot run in Pyodide.
# The browser worker installs the wasm MeCab of web/src/mecab.mjs; natively (web-profile
# parity runs) the mecab command with the same IPAdic answers.
# ---------------------------------------------------------------------------

IPADIC = os.environ.get("MECAB_IPADIC", "/var/lib/mecab/dic/ipadic-utf8")
_mecab = None


class NeedResource(BaseException):
    """A resource the browser loads asynchronously is not loaded yet: the worker loads it
    and runs the request again. A BaseException, so the pipeline's `except Exception`
    fallbacks (a failing transliteration -> no form) do not swallow it."""


def set_mecab(fn):
    global _mecab
    _mecab = fn


def mecab_parse(text):
    """MeCab's default output (surface \\t features ... EOS) for text."""
    if _mecab is not None:
        return _mecab(text)
    if IN_BROWSER:
        raise NeedResource("mecab")
    import subprocess
    return subprocess.run(["mecab", "-d", IPADIC], input=text, capture_output=True, text=True,
                          check=True).stdout
