#!/bin/sh
# Vérification rapide, sans rendu : chaque build_<etape>.py construit sa scène (dans un
# dossier temporaire, sans toucher blender/*.blend), puis le contrat GLB ↔ page est relu
# et la page des sources comparée à index.html.
# Échoue au premier script qui lève une exception.
#
#     sh tools/smoke.sh
set -eu
cd "$(dirname "$0")/.."
BLENDER=${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

for script in blender/scripts/build_*.py; do
  step=$(basename "$script" .py | sed 's/^build_//')
  if "$BLENDER" -b --factory-startup --python-exit-code 1 -P "$script" -- \
      --no-render --blend "$tmp/$step.blend" >"$tmp/$step.log" 2>&1; then
    echo "[ok] $step"
  else
    cat "$tmp/$step.log"
    echo "[ko] $step"
    exit 1
  fi
done
python3 tools/check_assets.py
python3 tools/build_sources.py --check
node --test 'web/test/*.test.js'
