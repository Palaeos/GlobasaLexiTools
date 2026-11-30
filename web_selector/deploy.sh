#!/usr/bin/env bash
# Build, test and audit the web Word Selector, then put web_selector/dist into selector/ of the
# Globasa tools site (Palaeos/globasa-tools, GitHub Pages from main), as web/deploy.sh does for
# translator/. The data stays on Hugging Face (shards.json pins the dataset revision).
#
#   web_selector/deploy.sh          build, test, audit, commit selector/ in the site checkout
#   web_selector/deploy.sh --push   ... then push
#   SITE_DIR=path   site checkout (default: ../globasa-tools next to GlobasaLexiTools)
#   SKIP_TESTS=1    skip parity + smoke (only for a page-only change already tested)
#   NODE=path       a Node >= 18
# Refuses to deploy without a pinned shard revision (upload_shards.py), with any KaamelDict or
# Camel Morph file in the bundle or the data, or with a wheel missing from LICENSE.md.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
SITE_DIR="${SITE_DIR:-$(dirname "$ROOT")/globasa-tools}"
SITE_REMOTE="https://github.com/Palaeos/globasa-tools.git"
NODE="${NODE:-$(ls -d "$HOME"/.nvm/versions/node/*/bin/node 2>/dev/null | sort -V | tail -1)}"
NODE="${NODE:-node}"
PY="${PYTHON:-$ROOT/venv/bin/python}"
WS_SHARDS="${WS_SHARDS:-/media/paleos/Warehouse2/Language/Claude/word_selector_shards}"
PUSH=""; [ "${1:-}" = --push ] && PUSH=1

python3 -c "import json,sys;sys.exit(0 if json.load(open('$HERE/shards.json'))['shards'].get('revision') else 1)" ||
  { echo "shards.json has no revision: upload the data first (web_selector/upload_shards.py --upload)" >&2; exit 1; }
"$HERE/build.sh"
if [ -z "${SKIP_TESTS:-}" ]; then
  nice "$PY" "$HERE/test_parity.py"
  (cd "$ROOT" && nice python3 web/test/capped.py "$NODE" web_selector/test/smoke.mjs)
fi

# licence / GPL audit of what is deployed and of the data it loads
python3 - "$HERE/dist" "$WS_SHARDS/manifest.json" "$HERE/LICENSE.md" <<'PY'
import json, os, sys
dist, manifest, licence = sys.argv[1:4]
problems = []
for base, dirs, files in os.walk(dist):
    for n in files:
        low = n.lower()
        if "kaamel" in low or "camel" in low:
            problems.append(f"bundle: {os.path.join(base, n)} (KaamelDict / Camel Morph never ship)")
if os.path.islink(os.path.join(dist, "shards")) or os.path.isdir(os.path.join(dist, "shards")):
    problems.append("bundle: dist/shards (the data is served from Hugging Face, not Pages)")
m = json.load(open(manifest))
for name in list(m.get("families", {})) + list(m.get("files", {})) + list(m.get("fs_files", {})):
    if "kaamel" in name.lower() or "camel" in name.lower():
        problems.append(f"data: {name}")
text = open(licence, encoding="utf-8").read().lower()
for w in json.load(open(os.path.join(dist, "wheels.json"))):
    name = w.split("-")[0].lower()
    if name.replace("_", "-") not in text and name not in text:
        problems.append(f"wheel without a LICENSE.md row: {w}")
if problems:
    print("AUDIT FAILED:\n  " + "\n  ".join(problems))
    sys.exit(1)
print("audit passed: no KaamelDict / Camel Morph, every wheel listed in LICENSE.md")
PY

if [ ! -d "$SITE_DIR/.git" ]; then
  if ! git clone -q "$SITE_REMOTE" "$SITE_DIR" 2>/dev/null; then
    echo "($SITE_REMOTE not reachable: starting a local repository)"
    git init -q -b main "$SITE_DIR"
    git -C "$SITE_DIR" remote add origin "$SITE_REMOTE"
  fi
fi
rm -rf "${SITE_DIR:?}/selector"
mkdir -p "$SITE_DIR/selector"
cp -r "$HERE/dist/." "$SITE_DIR/selector/"
rm -rf "${SITE_DIR:?}/selector/shards"
touch "$SITE_DIR/.nojekyll"

cd "$SITE_DIR"
if [ -z "$(git config user.email || true)" ]; then
  export GIT_AUTHOR_NAME="$(git -C "$ROOT" log -1 --format=%an)" GIT_AUTHOR_EMAIL="$(git -C "$ROOT" log -1 --format=%ae)"
  export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
fi
git add -A selector .nojekyll
REV="$(python3 -c "import json;print(json.load(open('$HERE/shards.json'))['shards']['revision'][:10])")"
if git diff --cached --quiet; then
  echo "selector/ already up to date"
else
  git commit -q -m "Web Word Selector (data $REV, from GlobasaLexiTools $(git -C "$ROOT" rev-parse --short HEAD))"
  echo "committed selector/ to $SITE_DIR"
fi
du -sh "$SITE_DIR/selector" | sed 's/^/size: /'
if [ -n "$PUSH" ]; then git push origin main; fi
