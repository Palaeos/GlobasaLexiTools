#!/usr/bin/env bash
# Build the static browser translator into web/dist/ (served as is, e.g. GitHub Pages):
#   wasm/     multicall Apertium binary + trimmed ICU data     (build_wasm.sh)
#   pairs/    mode manifests and the compiled pair files       (build_modes.py)
#   pyodide/  Pyodide core, self-hosted (pinned in package.json)
#   ort/      onnxruntime-web, plain wasm build (pinned in package.json)
#   tagger/en/ the English PoS taggers and parser for the eng->qgb neural steps
#             (tagger/export_stanza_pos.py, tagger/export_stanza_depparse.py;
#             TAGGER_EXPORT / PARSER_EXPORT, default on Warehouse2)
#   coref/en/ the LitBank mode's coreference model, only if exported
#             (tagger/export_litbank_coref.py; COREF_EXPORT, default on Warehouse2)
#   mecab/ipadic-utf8/  MeCab's dictionary for jpn->qgb, gzipped (MECAB_DIC)
#   glosses.json  short English glosses of Globasa words (word alternatives; build_glosses.py)
#   src/ py/  the pipeline runner;  index.html, worker.js      (site/)
#
#   web/build.sh            everything
#   web/build.sh --no-wasm  reuse web/dist/wasm (pairs or page changed only)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
PY="${PYTHON:-$ROOT/venv/bin/python}"
[ -x "$PY" ] || PY=python3

[ "${1:-}" = --no-wasm ] || "$HERE/build_wasm.sh"
"$PY" "$HERE/build_modes.py"
"$PY" "$HERE/build_glosses.py"

if [ ! -f "$HERE/node_modules/pyodide/pyodide.asm.wasm" ]; then
  (cd "$HERE" && npm ci --no-audit --no-fund)
fi
mkdir -p "$HERE/dist/pyodide" "$HERE/dist/src" "$HERE/dist/py"
for f in pyodide.mjs pyodide.asm.mjs pyodide.asm.wasm python_stdlib.zip pyodide-lock.json; do
  cp "$HERE/node_modules/pyodide/$f" "$HERE/dist/pyodide/"
done
mkdir -p "$HERE/dist/ort" "$HERE/dist/tagger/en"
for f in ort.wasm.min.mjs ort-wasm-simd-threaded.mjs ort-wasm-simd-threaded.wasm; do
  cp "$HERE/node_modules/onnxruntime-web/dist/$f" "$HERE/dist/ort/"
done
TAGGER_EXPORT="${TAGGER_EXPORT:-/media/paleos/Warehouse2/Language/Claude/browser_tagger/export_100000}"
if [ ! -f "$TAGGER_EXPORT/combined_nocharlm.sent.onnx" ]; then
  PRETRAIN_TOP=100000 python3 "$HERE/test/capped.py" "$PY" "$HERE/tagger/export_stanza_pos.py" "$TAGGER_EXPORT"
fi
cp "$TAGGER_EXPORT/"*.onnx "$TAGGER_EXPORT/"*.vocab.json "$TAGGER_EXPORT/"pretrain.* "$HERE/dist/tagger/en/"
PARSER_EXPORT="${PARSER_EXPORT:-/media/paleos/Warehouse2/Language/Claude/browser_tagger/export_parser}"
if [ ! -f "$PARSER_EXPORT/parser.sent.onnx" ]; then
  PRETRAIN_TOP=100000 python3 "$HERE/test/capped.py" "$PY" "$HERE/tagger/export_stanza_depparse.py" "$PARSER_EXPORT"
fi
cp "$PARSER_EXPORT/"parser.* "$PARSER_EXPORT/"lemma.dict.json "$HERE/dist/tagger/en/"
COREF_EXPORT="${COREF_EXPORT:-/media/paleos/Warehouse2/Language/Claude/browser_coref/export}"
rm -rf "$HERE/dist/coref"
if [ -f "$COREF_EXPORT/coref.json" ]; then
  mkdir -p "$HERE/dist/coref/en"
  cp "$COREF_EXPORT/"coref.json "$COREF_EXPORT/"coref.bert.onnx.* "$COREF_EXPORT/"coref.heads.onnx \
     "$COREF_EXPORT/"coref.consts.f32 "$COREF_EXPORT/"coref.vocab.txt "$HERE/dist/coref/en/"
else
  echo "no LitBank export in $COREF_EXPORT: the page is built without the LitBank mode" >&2
fi
# MeCab's IPAdic for jpn->qgb (src/mecab.mjs), gzipped: the installed mecab-ipadic-utf8 files
# unchanged (the dictionary native tokenize.py uses), with the upstream COPYING and mecab.json
# (raw sizes and sha256). Hosted on Hugging Face once models.json pins a revision.
MECAB_DIC="${MECAB_DIC:-/var/lib/mecab/dic/ipadic-utf8}"
MECAB_SRC="${WASM_WORK:-/media/paleos/Warehouse2/Language/Claude/wasm}/src/mecab"
if [ -f "$MECAB_DIC/sys.dic" ]; then
  "$PY" - "$MECAB_DIC" "$MECAB_SRC/mecab-ipadic/COPYING" "$HERE/dist/mecab/ipadic-utf8" <<'PY'
import gzip, hashlib, json, os, shutil, sys
dic, copying, out = sys.argv[1:4]
shutil.rmtree(out, ignore_errors=True)
os.makedirs(out)
files = []
for name in ["char.bin", "dicrc", "matrix.bin", "sys.dic", "unk.dic"]:
    with open(os.path.join(dic, name), "rb") as f:
        raw = f.read()
    with open(os.path.join(out, name + ".gz"), "wb") as f:
        f.write(gzip.compress(raw, compresslevel=9, mtime=0))
    files.append({"name": name, "url": name + ".gz", "size": len(raw),
                  "gz_size": os.path.getsize(os.path.join(out, name + ".gz")),
                  "sha256": hashlib.sha256(raw).hexdigest()})
shutil.copyfile(copying, os.path.join(out, "COPYING"))
json.dump({"dictionary": "mecab-ipadic 2.7.0-20070801, UTF-8 (Debian/Ubuntu mecab-ipadic-utf8 "
                         "2.7.0-20070801+main-3, compiled files unchanged)",
           "files": files}, open(os.path.join(out, "mecab.json"), "w"), indent=1)
print(f"mecab/ipadic-utf8: {sum(f['gz_size'] for f in files) / 1e6:.1f} MB gzipped")
PY
else
  echo "no MeCab dictionary at $MECAB_DIC: jpn->qgb will not load (apt install mecab-ipadic-utf8)" >&2
fi

cp "$HERE/src/"*.mjs "$HERE/dist/src/"
cp "$HERE/py/runner.py" "$HERE/dist/py/"
cp "$HERE/site/index.html" "$HERE/site/worker.js" "$HERE/models.json" "$HERE/dist/"
touch "$HERE/dist/.nojekyll"
du -sh "$HERE/dist"
