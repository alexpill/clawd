#!/bin/bash
# Renders every shot (resumes: frames already on disk are skipped), then the FR and EN videos.
#   PY=path/to/python-with-bpy ./render.sh [W H SAMPLES]
set -e
cd "$(dirname "$0")"
PY=${PY:-python3}
W=${1:-1280}; H=${2:-720}; N=${3:-12}
OUT=${CLAWD_WORK:-work}
for s in boot hero working waiting done quota sleep outro; do
  $PY shots.py $s $OUT/frames/$s $W $H $N > $OUT/log_$s.txt 2>&1 || { tail -5 $OUT/log_$s.txt; exit 1; }
  echo "shot $s done $(date +%T)"
done
${POST_PY:-$PY} post.py fr $OUT/frames clawd-promo-fr.mp4
${POST_PY:-$PY} post.py en $OUT/frames clawd-promo-en.mp4
