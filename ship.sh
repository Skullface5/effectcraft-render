#!/bin/bash
# Re-stage the current rome ec-build into project/ and push to the CI repo.
set -euo pipefail
SRC=${1:-/home/Alucard/Projects/vintage-dossier/02-videos/fall-of-rome/ec-build}
cd "$(dirname "$0")"
rm -rf project; mkdir -p project
cp -a "$SRC/rome.ecproj" "$SRC/mix.m4a" project/
cp -a "$SRC/vo-part1.mp3" project/ 2>/dev/null || true
cp -a "$SRC/img" project/
git add -A
git commit -m "stage: $(date +%F_%H%M)" || echo "(nothing to commit)"
git push
echo "pushed. dispatch with:"
echo "  gh workflow run render.yml -R Skullface5/effectcraft-render -f comp=RomePart1 -f ecproj=rome.ecproj -f stage_dir=$SRC -f out=part1"
