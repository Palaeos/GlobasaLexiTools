#!/usr/bin/env bash
# Build the static web Word Selector into web_selector/dist/ (served as is):
#   index.html         word_selector.html unchanged except: adapter.js first, fonts from ../fonts/
#   adapter.js         the page's /api/* calls -> worker; saves -> IndexedDB + downloads
#   worker.js engine.mjs  Pyodide + word_selection/ on the shard backend
#   py.zip             word_selection/ (no tests, no docs: those ship with the data),
#                      wiktionary_db.py, fast_ext.py, py/ws_worker.py
#   pyodide/           Pyodide core, self-hosted (web/node_modules/pyodide, as web/build.sh)
#   wheels/ wheels.json  msgpack, pandas (+ numpy, dateutil, pytz, six, tzdata), requests
#                      (+ pyodide_http, urllib3, idna, charset_normalizer, certifi) from the
#                      Pyodide release; pypinyin, korean_romanizer, transliterate from PyPI
#   src/mecab.mjs wasm/mecab.*  MeCab for Japanese without a romanization (web/build_wasm.sh)
#   shards.json        where the data lives: the Hugging Face dataset revision (upload_shards.py),
#                      or dist/shards -> WS_SHARDS (a local link, for testing; never deployed)
#   models.json        web/models.json (the MeCab IPAdic pin is shared with the translator)
#
#   web_selector/build.sh
#   WS_SHARDS=dir  PYODIDE_WHEELS=dir  PYPI_WHEELS=dir   override the default locations
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
DIST="$HERE/dist"
WS_SHARDS="${WS_SHARDS:-/media/paleos/Warehouse2/Language/Claude/word_selector_shards}"
PYODIDE_WHEELS="${PYODIDE_WHEELS:-/media/paleos/Warehouse2/Language/Claude/pyodide_full/pyodide}"
PYPI_WHEELS="${PYPI_WHEELS:-/media/paleos/Warehouse2/Language/Claude/pyodide_full/pypi}"
PYODIDE_VERSION="$(python3 -c "import json;print(json.load(open('$ROOT/web/package.json'))['devDependencies']['pyodide'])")"
WHEELS="msgpack-1.1.2-cp314-cp314-pyemscripten_2026_0_wasm32.whl
numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl
pandas-3.0.2-cp314-cp314-pyemscripten_2026_0_wasm32.whl
python_dateutil-2.9.0.post0-py2.py3-none-any.whl
pytz-2026.1.post1-py2.py3-none-any.whl
six-1.17.0-py2.py3-none-any.whl
tzdata-2025.3-py2.py3-none-any.whl
requests-2.33.1-py3-none-any.whl
pyodide_http-0.2.2-py3-none-any.whl
urllib3-2.6.3-py3-none-any.whl
idna-3.11-py3-none-any.whl
charset_normalizer-3.4.7-py3-none-any.whl
certifi-2026.4.22-py3-none-any.whl"
PYPI="pypinyin-0.55.0-py2.py3-none-any.whl
korean_romanizer-0.25.1-py3-none-any.whl
transliterate-1.10.2-py2.py3-none-any.whl"

# the Pyodide release's wheels (the npm package has the core only): fetched once
if [ ! -f "$PYODIDE_WHEELS/msgpack-1.1.2-cp314-cp314-pyemscripten_2026_0_wasm32.whl" ]; then
  REL="$(dirname "$PYODIDE_WHEELS")"
  mkdir -p "$REL"
  curl -L -C - -o "$REL/pyodide-$PYODIDE_VERSION.tar.bz2" \
    "https://github.com/pyodide/pyodide/releases/download/$PYODIDE_VERSION/pyodide-$PYODIDE_VERSION.tar.bz2"
  (cd "$REL" && tar -xjf "pyodide-$PYODIDE_VERSION.tar.bz2" $(printf 'pyodide/%s ' $WHEELS) pyodide/pyodide-lock.json)
fi
if [ ! -f "$PYPI_WHEELS/pypinyin-0.55.0-py2.py3-none-any.whl" ]; then
  mkdir -p "$PYPI_WHEELS"
  python3 -m pip download --no-deps --only-binary=:all: --python-version 3.14 --platform any \
    pypinyin==0.55.0 korean_romanizer==0.25.1 transliterate==1.10.2 -d "$PYPI_WHEELS"
fi
if [ ! -f "$ROOT/web/node_modules/pyodide/pyodide.asm.wasm" ]; then
  (cd "$ROOT/web" && npm ci --no-audit --no-fund)
fi
if [ ! -f "$ROOT/web/dist/wasm/mecab.wasm" ]; then
  echo "web/dist/wasm/mecab.wasm missing: run web/build_wasm.sh (Japanese without a romanization will fail)" >&2
fi

rm -rf "$DIST"
mkdir -p "$DIST/pyodide" "$DIST/wheels" "$DIST/src" "$DIST/wasm"
for f in pyodide.mjs pyodide.asm.mjs pyodide.asm.wasm python_stdlib.zip pyodide-lock.json; do
  cp "$ROOT/web/node_modules/pyodide/$f" "$DIST/pyodide/"
done
for w in $WHEELS; do cp "$PYODIDE_WHEELS/$w" "$DIST/wheels/"; done
for w in $PYPI; do cp "$PYPI_WHEELS/$w" "$DIST/wheels/"; done
python3 -c "import json,sys;json.dump(sys.argv[1:],open('$DIST/wheels.json','w'),indent=1)" $WHEELS $PYPI

# Python sources: what the worker imports, at the same paths as in the repository
python3 - "$ROOT" "$DIST/py.zip" <<'PY'
import os, sys, zipfile
root, out = sys.argv[1:3]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for base, dirs, files in os.walk(os.path.join(root, "word_selection")):
        dirs[:] = sorted(d for d in dirs if d not in ("tests", "docs", "__pycache__"))
        for f in sorted(files):
            if f.endswith(".py"):
                p = os.path.join(base, f)
                z.write(p, os.path.relpath(p, root))
    for f in ("wiktionary_db.py", "fast_ext.py"):
        z.write(os.path.join(root, f), f)
    z.write(os.path.join(root, "web_selector", "py", "ws_worker.py"), "ws_worker.py")
print(f"py.zip: {os.path.getsize(out) / 1e3:.0f} kB")
PY

cp "$ROOT/web/src/mecab.mjs" "$DIST/src/"
for f in mecab.mjs mecab.wasm MECAB-BSD.txt; do
  [ -f "$ROOT/web/dist/wasm/$f" ] && cp "$ROOT/web/dist/wasm/$f" "$DIST/wasm/"
done
cp "$HERE/site/adapter.js" "$HERE/site/worker.js" "$HERE/site/engine.mjs" "$DIST/"
cp "$ROOT/web/models.json" "$DIST/models.json"
cp "$HERE/shards.json" "$DIST/shards.json"
python3 - "$ROOT/word_selector.html" "$DIST/index.html" <<'PY'
import sys
src, out = sys.argv[1:3]
html = open(src, encoding="utf-8").read()
if html.count("<script>") != 1:
    sys.exit("word_selector.html: expected one inline <script> (the adapter goes before it)")
html = html.replace("<script>", '<script src="adapter.js"></script>\n<script>', 1)
html = html.replace("url('/fonts/", "url('../fonts/")    # the tools site root's fonts/ (deploy_site.sh)
html = html.replace("<title>", "<title>(browser) ", 1)
open(out, "w", encoding="utf-8").write(html)
PY
# no pinned revision: serve the local shard directory (testing only; deploy.sh refuses this)
if ! python3 -c "import json,sys;sys.exit(0 if (json.load(open('$HERE/shards.json'))['shards'] or {}).get('revision') else 1)"; then
  ln -sfn "$WS_SHARDS" "$DIST/shards"
  echo "shards.json has no revision: dist/shards -> $WS_SHARDS (local testing)"
fi
cp "$HERE/LICENSE.md" "$DIST/LICENSE.md"
touch "$DIST/.nojekyll"
du -shL --exclude=shards "$DIST" 2>/dev/null || du -sh "$DIST"
