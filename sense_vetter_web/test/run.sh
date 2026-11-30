#!/usr/bin/env bash
# All web vetter tests on a COPY of the senses sheet (never the original):
#   sense_vetter_web/test/run.sh COPY.xlsx OUTDIR
# Needs: venv/, `npm ci` in sense_vetter_web/, site_build/vetter/ (venv/bin/python export_vetter_site.py).
# Node runs capped (web/test/capped.py, GLOBASA_MEM_GB) and niced; peak memory is printed per step.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
COPY="$1"; OUT="$2"
mkdir -p "$OUT"
NODE="${NODE:-node}"
cd "$ROOT"
nice venv/bin/python sense_vetter_web/test/rank_parity.py "$COPY" "$OUT/rank_py.json"
nice python3 web/test/capped.py "$NODE" sense_vetter_web/test/roundtrip.mjs "$COPY" "$OUT" "$OUT/rank_py.json"
nice venv/bin/python sense_vetter_web/test/check_roundtrip.py "$COPY" "$OUT"
nice python3 web/test/capped.py "$NODE" sense_vetter_web/test/ui_smoke.mjs "$COPY" "$OUT"
