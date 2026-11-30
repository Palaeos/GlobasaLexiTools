#!/usr/bin/env bash
# Build and test the browser translator, then put web/dist into translator/ of the Globasa tools
# site (Palaeos/globasa-tools, GitHub Pages from main; the Word Viewer at the root is
# deploy_site.sh's, which leaves translator/ alone).
#
# The bundle is built here, not in CI: the pairs need the whole Apertium toolchain and the
# monolingual checkouts, and the parity test needs the native tools to compare with.
#
#   web/deploy.sh            build, test, write SOURCES.json, commit translator/ in the site checkout
#   web/deploy.sh --push     ... only if every source is public (write_sources.py --check), then push
#   SITE_DIR=path            site checkout (default: ../globasa-tools next to GlobasaLexiTools)
#   SKIP_WASM=1              reuse web/dist/wasm
#   SKIP_TESTS=1             skip smoke + parity + word-choice tests (only for a page-only change already tested)
#   NODE=path                a Node >= 18 (the tests use top-level await)
# Model folders with a Hugging Face revision in models.json (web/upload_models.py) are left out.
# Tests run under web/test/capped.py (GLOBASA_MEM_GB, default 40% of RAM).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
SITE_DIR="${SITE_DIR:-$(dirname "$ROOT")/globasa-tools}"
SITE_REMOTE="https://github.com/Palaeos/globasa-tools.git"
NODE="${NODE:-$(ls -d "$HOME"/.nvm/versions/node/*/bin/node 2>/dev/null | sort -V | tail -1)}"
NODE="${NODE:-node}"
PUSH=""; [ "${1:-}" = --push ] && PUSH=1

if [ -n "${SKIP_WASM:-}" ]; then "$HERE/build.sh" --no-wasm; else "$HERE/build.sh"; fi
if [ -z "${SKIP_TESTS:-}" ]; then
  (cd "$HERE" && python3 test/capped.py "$NODE" test/smoke_tools.mjs && python3 test/capped.py "$NODE" test/parity.mjs \
     && python3 test/capped.py "$NODE" test/aide.mjs && python3 test/capped.py "$NODE" test/aide_page.mjs)
fi
if [ -n "$PUSH" ]; then python3 "$HERE/write_sources.py" --check; else python3 "$HERE/write_sources.py"; fi
cp "$HERE/LICENSE" "$HERE/dist/LICENSE"

if [ ! -d "$SITE_DIR/.git" ]; then
  if ! git clone -q "$SITE_REMOTE" "$SITE_DIR" 2>/dev/null; then
    echo "($SITE_REMOTE not reachable: starting a local repository)"
    git init -q -b main "$SITE_DIR"
    git -C "$SITE_DIR" remote add origin "$SITE_REMOTE"
  fi
fi
rm -rf "${SITE_DIR:?}/translator"
mkdir -p "$SITE_DIR/translator"
cp -r "$HERE/dist/." "$SITE_DIR/translator/"
# folders hosted on Hugging Face (models.json revision set) are fetched from there, not deployed
python3 -c "import json;[print(k) for k, v in json.load(open('$HERE/models.json')).items() if isinstance(v, dict) and v.get('revision')]" |
  while read -r folder; do rm -rf "${SITE_DIR:?}/translator/$folder"; echo "not deployed (on Hugging Face): $folder"; done
touch "$SITE_DIR/.nojekyll"

cd "$SITE_DIR"
if [ -z "$(git config user.email || true)" ]; then
  export GIT_AUTHOR_NAME="$(git -C "$ROOT" log -1 --format=%an)" GIT_AUTHOR_EMAIL="$(git -C "$ROOT" log -1 --format=%ae)"
  export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
fi
git add -A translator .nojekyll
VERSION="$(python3 -c "import json;print(json.load(open('$HERE/dist/pairs/index.json'))['version'])")"
if git diff --cached --quiet; then
  echo "translator/ already has bundle $VERSION"
else
  git commit -q -m "Browser translator bundle $VERSION (from GlobasaLexiTools $(git -C "$ROOT" rev-parse --short HEAD))"
  echo "committed bundle $VERSION to $SITE_DIR (translator/)"
fi
du -sh "$SITE_DIR/translator" | sed 's/^/size: /'
if [ -n "$PUSH" ]; then git push origin main; fi
