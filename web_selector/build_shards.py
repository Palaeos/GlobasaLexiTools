# Build the static data of the web Word Selector (web_selector/): the Word Selector's LMDBs and
# caches as gzipped msgpack shards plus whole files, for a Hugging Face dataset repo.
# Tier: script (deterministic export; no judgement).
#
# Input (native, read-only): WiktionaryLMDB_concepts/ (entries, translations, trans_qid, qid,
#   reverse, etym_reverse, parts), WiktionaryLMDB_<ed>/ for de fr es ja zh (translations, senses),
#   word_selection_cache/ (sinosphere.json, plurals.json, pronunciation_de/fr.json,
#   glosses_ja/zh.tsv), word-list.csv, Doxo_passages.tmx (copyrighted works left out as on the
#   Globasa tools site), word_selection/docs/, the xwexi phonotactics page. Precedent models and
#   the coda table are learned here in the web profile (no KaamelDict / Camel Morph) and written
#   as tagged JSON (word_selection/backend.py), never pickle.
# Output: WS_SHARDS_OUT (default /media/paleos/Warehouse2/Language/Claude/word_selector_shards;
#   the home disk is full), laid out as word_selection/backend.py reads it, with manifest.json
#   (families, shard counts, sizes, sha256 of files) and SIZES.md.
# Memory: each family is written in passes over one LMDB cursor, holding at most PASS_BYTES of
#   values at a time; never a whole sub-database.
# Run (niced, one thread):
#   nice venv/bin/python web_selector/build_shards.py            everything
#   nice venv/bin/python web_selector/build_shards.py files      whole files + models only
#   WS_SHARD_FAMILIES=concepts/qid,zh/senses ... build_shards.py  only these families

import ast
import gzip
import hashlib
import json
import os
import sys
import time
import xml.etree.ElementTree as ET

os.environ["WS_WEB_PROFILE"] = "1"         # precedent / coda models as the browser computes them
os.environ.pop("WS_BACKEND", None)         # read the native LMDBs
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import lmdb
import msgpack

from word_selection import backend
from word_selection.languages import LANGS

OUT = os.environ.get("WS_SHARDS_OUT", "/media/paleos/Warehouse2/Language/Claude/word_selector_shards")
EDITIONS = ["de", "fr", "es", "ja", "zh"]
CONCEPT_DBS = ["translations", "trans_qid", "qid", "entries", "reverse", "etym_reverse", "parts"]
RAW_PER_SHARD = 192 * 1024        # raw value bytes per shard (~50-70 KB gzipped)
PASS_BYTES = 256 * 1024 * 1024    # values held per pass over a cursor
FIELD_EDITIONS = ("ja", "zh")     # field.WEB_EDITIONS: de/fr gloss tables (300 / 220 MB) not shipped
FS_FILES = {                      # read by word_selection at these repo paths
    "word-list.csv": "word-list.csv",
    "word_selection/docs/methodology.eng.md": "word_selection/docs/methodology.eng.md",
    "word_selection/docs/qa.eng.md": "word_selection/docs/qa.eng.md",
    "word_selection/docs/README.md": "word_selection/docs/README.md",
    "xwexi-pages-grav/03.gramati/01.abece-ji-lafuzu/default.eng.md":
        "xwexi-pages-grav/03.gramati/01.abece-ji-lafuzu/default.eng.md",
    "word_selection_cache/sinosphere.json": "word_selection_cache/sinosphere.json",
}


def pow2_at_least(n):
    p = 1
    while p < n:
        p *= 2
    return p


def write_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def lmdb_family_sources():
    """(family, LMDB path, sub-db name) for every LMDB-backed family."""
    out = [(f"concepts/{db}", os.path.join(ROOT, "WiktionaryLMDB_concepts"), db) for db in CONCEPT_DBS]
    for ed in EDITIONS:
        path = os.path.join(ROOT, f"WiktionaryLMDB_{ed}")
        if os.path.isdir(path):
            out += [(f"{ed}/translations", path, "translations"), (f"{ed}/senses", path, "senses")]
        else:
            print(f"  (edition {ed} not built: left out)")
    return out


def scan(path, db_name):
    """(key str, value bytes) over one sub-db, in key order, through one read transaction."""
    env = lmdb.open(path, max_dbs=10, readonly=True, lock=False, readahead=False, map_size=40 * 1024 ** 3)
    try:
        db = env.open_db(db_name.encode())
        with env.begin(db=db, buffers=True) as txn:
            for k, v in txn.cursor():
                yield bytes(k).decode("utf-8"), bytes(v)
    finally:
        env.close()


def raw_size(path, db_name):
    keys = size = 0
    for k, v in scan(path, db_name):
        keys += 1
        size += len(v) + len(k)
    return keys, size


def write_family(family, items_fn, n_shards, total_bytes):
    """Shards of one family in passes: each pass keeps the shards [lo, hi) only."""
    shards_per_pass = max(1, int(n_shards * PASS_BYTES / max(total_bytes, 1)))
    gz_total = files = 0
    for lo in range(0, n_shards, shards_per_pass):
        hi = min(n_shards, lo + shards_per_pass)
        buckets = {}
        for k, v in items_fn():
            i = backend.shard_no(backend.group_key(family, k), n_shards)
            if lo <= i < hi:
                buckets.setdefault(i, {})[k] = v
        for i, bucket in buckets.items():
            data = backend.gzip_bytes(msgpack.packb(dict(sorted(bucket.items())), use_bin_type=True))
            write_atomic(os.path.join(OUT, family, f"{i % 256:02x}", f"{i}.msgpack.gz"), data)
            gz_total += len(data)
            files += 1
        print(f"    {family}: shards {lo}-{hi - 1} of {n_shards} written", flush=True)
    return gz_total, files


def build_lmdb_family(family, path, db_name):
    t = time.time()
    keys, size = raw_size(path, db_name)
    n = pow2_at_least(max(1, size // RAW_PER_SHARD))
    gz, files = write_family(family, lambda: scan(path, db_name), n, size)
    print(f"  {family}: {keys} keys, {size / 1e6:.1f} MB raw -> {n} shards ({files} files), "
          f"{gz / 1e6:.1f} MB gz, {time.time() - t:.0f} s", flush=True)
    return {"shards": n, "keys": keys, "raw_bytes": size, "gz_bytes": gz, "files": files}


def build_kv_family(family, json_path):
    """A {key: value} JSON cache (plurals, pronunciations) as a kv family: values msgpack."""
    t = time.time()
    with open(json_path, encoding="utf-8") as f:
        table = json.load(f)        # these caches are loaded whole by the native code too (27-66 MB)
    packed = {k: msgpack.packb(v, use_bin_type=True) for k, v in table.items()}
    del table
    size = sum(len(k) + len(v) for k, v in packed.items())
    n = pow2_at_least(max(1, size // RAW_PER_SHARD))
    gz, files = write_family(family, lambda: iter(packed.items()), n, size)
    print(f"  {family}: {len(packed)} keys -> {n} shards, {gz / 1e6:.1f} MB gz, {time.time() - t:.0f} s", flush=True)
    return {"shards": n, "keys": len(packed), "raw_bytes": size, "gz_bytes": gz, "files": files}


def put_file(files, name, data):
    gz = backend.gzip_bytes(data)
    write_atomic(os.path.join(OUT, "files", name + ".gz"), gz)
    files[name] = {"raw_bytes": len(data), "gz_bytes": len(gz), "sha256": hashlib.sha256(data).hexdigest()}


def site_exclude_contexts():
    """SITE_EXCLUDE_CONTEXTS of export_word_viewer_site.py (a script: read, not imported)."""
    tree = ast.parse(open(os.path.join(ROOT, "export_word_viewer_site.py"), encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "SITE_EXCLUDE_CONTEXTS" for t in node.targets):
            return tuple(ast.literal_eval(node.value))
    raise RuntimeError("SITE_EXCLUDE_CONTEXTS not found in export_word_viewer_site.py")


def filtered_tmx():
    """Doxo_passages.tmx without the copyrighted works the tools site leaves out; only what
    dossier._tmx() reads (x-context prop, tuv lang + seg)."""
    exclude = site_exclude_contexts()
    out = ET.Element("tmx", version="1.4")
    ET.SubElement(out, "header", srclang="glb", datatype="plaintext", segtype="sentence")
    body = ET.SubElement(out, "body")
    kept = dropped = 0
    xml_lang = "{http://www.w3.org/XML/1998/namespace}lang"
    for _, tu in ET.iterparse(os.path.join(ROOT, "Doxo_passages.tmx")):
        if tu.tag != "tu":
            continue
        ctx = next((p.text or "" for p in tu.findall("prop") if p.get("type") == "x-context"), "")
        if ctx.startswith(exclude):
            dropped += 1
        else:
            new = ET.SubElement(body, "tu")
            ET.SubElement(new, "prop", type="x-context").text = ctx
            for tuv in tu.findall("tuv"):
                seg = tuv.find("seg")
                if seg is not None and seg.text:
                    v = ET.SubElement(new, "tuv", {xml_lang: tuv.get(xml_lang)})
                    ET.SubElement(v, "seg").text = seg.text
            kept += 1
        tu.clear()
    print(f"  Doxo_passages.tmx: {kept} units kept, {dropped} left out ({', '.join(exclude)})")
    return ET.tostring(out, encoding="utf-8", xml_declaration=True), {"kept": kept, "dropped": dropped,
                                                                     "excluded_contexts": list(exclude)}


def build_files():
    from word_selection import precedent
    from word_selection.concept_index import ConceptIndex
    from wiktionary_constants import DIALECT_TAGS
    files, fs = {}, {}
    for rel, src in FS_FILES.items():
        with open(os.path.join(ROOT, src), "rb") as f:
            put_file(files, rel, f.read())
        fs[rel] = f"files/{rel}.gz"
    tmx, tmx_info = filtered_tmx()
    put_file(files, "Doxo_passages.tmx", tmx)
    fs["Doxo_passages.tmx"] = "files/Doxo_passages.tmx.gz"
    for ed in FIELD_EDITIONS:
        with open(os.path.join(ROOT, "word_selection_cache", f"glosses_{ed}.tsv"), "rb") as f:
            put_file(files, f"glosses_{ed}.tsv", f.read())
    put_file(files, "dialect_tags.json", json.dumps(sorted(DIALECT_TAGS), ensure_ascii=False).encode())
    ix = ConceptIndex()
    for code in sorted({c for l in LANGS for c in l["wikt"]}):
        put_file(files, f"listed_words/{code}.json", json.dumps(ix.reverse_words(code), ensure_ascii=False).encode())
    for group in precedent.GROUPS:
        t = time.time()
        data = precedent._learn(group)
        text = backend.dumps_tagged(data)
        if json.loads(text, object_hook=backend._untag) != data:
            raise RuntimeError(f"precedent {group}: tagged JSON does not round-trip")
        put_file(files, f"precedent_{group}.json", text.encode())
        print(f"  precedent_{group}: {time.time() - t:.0f} s")
    coda = precedent.coda_stats_now()
    text = backend.dumps_tagged(coda)
    if json.loads(text, object_hook=backend._untag) != coda:
        raise RuntimeError("coda_stats: tagged JSON does not round-trip")
    put_file(files, "coda_stats.json", text.encode())
    return files, fs, tmx_info


def main():
    os.makedirs(OUT, exist_ok=True)
    only = [f for f in os.environ.get("WS_SHARD_FAMILIES", "").split(",") if f]
    files_only = sys.argv[1:2] == ["files"]
    man_path = os.path.join(OUT, "manifest.json")
    man = json.load(open(man_path)) if os.path.exists(man_path) else {"families": {}, "files": {}}
    t0 = time.time()
    if not files_only:
        for family, path, db_name in lmdb_family_sources():
            if not only or family in only:
                man["families"][family] = build_lmdb_family(family, path, db_name)
        kv = {"kv/plurals": "plurals.json", "kv/pronunciation_de": "pronunciation_de.json",
              "kv/pronunciation_fr": "pronunciation_fr.json"}
        for family, name in kv.items():
            if not only or family in only:
                man["families"][family] = build_kv_family(family, os.path.join(ROOT, "word_selection_cache", name))
    if not only:
        man["files"], man["fs_files"], man["tmx"] = build_files()
    man["editions"] = sorted({f.split("/")[0] for f in man["families"]} & set(EDITIONS))
    man["format"] = ("<family>/<hh>/<n>.msgpack.gz = gzip(msgpack({key: LMDB value bytes})), "
                     "n = crc32(group key) % shards; files/<name>.gz; see word_selection/backend.py")
    man["built"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    write_atomic(man_path, json.dumps(man, indent=1, ensure_ascii=False, sort_keys=True).encode())
    write_sizes(man)
    print(f"done in {time.time() - t0:.0f} s -> {OUT}")


def write_sizes(man):
    rows = ["| family | keys | shards | files | raw MB | gz MB |", "|---|---:|---:|---:|---:|---:|"]
    tot_gz = tot_files = 0
    for name, f in sorted(man["families"].items()):
        rows.append(f"| {name} | {f['keys']} | {f['shards']} | {f['files']} | {f['raw_bytes'] / 1e6:.1f} | "
                    f"{f['gz_bytes'] / 1e6:.1f} |")
        tot_gz += f["gz_bytes"]
        tot_files += f["files"]
    fgz = sum(f["gz_bytes"] for f in man.get("files", {}).values())
    rows.append(f"| files/ ({len(man.get('files', {}))}) | | | {len(man.get('files', {}))} | "
                f"{sum(f['raw_bytes'] for f in man.get('files', {}).values()) / 1e6:.1f} | {fgz / 1e6:.1f} |")
    rows.append(f"| **total** | | | {tot_files + len(man.get('files', {}))} | | {(tot_gz + fgz) / 1e6:.1f} |")
    write_atomic(os.path.join(OUT, "SIZES.md"), ("\n".join(rows) + "\n").encode())
    print("\n".join(rows))


main()
