#!/usr/bin/env bash
# Final renders: the four sequences with the material calibrated to the real
# jello (Stage K1; scenes scene/jello/final_{drop,shake}_{ms,xpbd}.json), plus
# 256 spp hero stills.
#
#   scripts/render_final.sh [export|render|hero|encode|all]    (default: all)
#
#   export  simulate each scene for 4 s (121 frames) and write one .dae per
#           frame with the backdrop template, into out/sim/final/<seq>/frames
#           (skipped if already exported).
#   render  path trace every frame at 960x540, 64 spp, 4 light samples, max
#           depth 8, into out/render/final/<seq>/ (resumable: finished frames
#           are skipped). Drop pair first, then the shake pair.
#   hero    256 spp stills of the most deformed frame of each sequence (the
#           drop's lowest height, the shake's largest lean), picked from
#           out/sim/final/<seq>/metrics.csv, into out/render/final/hero/.
#   encode  out/render/final/<seq>.mp4 and the side-by-sides
#           drop_ms_vs_xpbd.mp4 and shake_ms_vs_xpbd.mp4 (needs every frame).
#
# Splitting across laptops: every machine runs the same export (it is
# deterministic), then
#   STRIDE=4 OFFSET=k scripts/render_final.sh render     # k = 0, 1, 2, 3
# renders frames k, k+4, k+8, ... of every sequence. Copy all the PNGs into
# out/render/final/<seq>/ on one machine and run `encode` there. Keep -t the
# same on every machine if you want to compare render times.
#
# Budget (I1, same settings): ~50-65 s per frame on one laptop, 7.4 h for all
# 484 frames; ~2 h split four ways. Hero stills: ~2-4 min each.
# Keep laptops plugged in and wrap in `caffeinate -is` so they do not sleep.
set -euo pipefail
cd "$(dirname "$0")/.."

SEQS=(final_drop_ms final_drop_xpbd final_shake_ms final_shake_xpbd)
PT_ARGS=(-t "${THREADS:-10}" -s 64 -l 4 -m 8 -r 960 540)
HERO_ARGS=(-t "${THREADS:-10}" -s 256 -l 4 -m 8 -r 960 540)
TEMPLATE=dae/jello/template_backdrop.dae
STRIDE=${STRIDE:-1}
OFFSET=${OFFSET:-0}
STAGE=${1:-all}

log() { echo "[$(date '+%H:%M:%S')] $*"; }

do_export() {
  for n in "${SEQS[@]}"; do
    if [[ ! -f "out/sim/final/$n/frames/frame_0120.dae" ]]; then
      log "exporting $n"
      ./build/jellosim --run "scene/jello/$n.json" --seconds 4 --export "out/sim/final/$n/frames" \
        --template "$TEMPLATE" --out "out/sim/final/$n" --label "$n" --quiet
    fi
  done
}

do_render() {
  for n in "${SEQS[@]}"; do
    log "rendering $n (stride $STRIDE, offset $OFFSET)"
    python3 scripts/render_sequence.py "out/sim/final/$n/frames" "out/render/final/$n" \
      --stride "$STRIDE" --offset "$OFFSET" -- "${PT_ARGS[@]}"
  done
}

# Most deformed frame: drop = lowest height, shake = largest |top_x - bottom_x|.
hero_frame() {
  python3 - "$1" <<'EOF'
import csv, sys
name = sys.argv[1]
rows = list(csv.DictReader(open(f"out/sim/final/{name}/metrics.csv")))
if "drop" in name:
    best = min(rows, key=lambda r: float(r["height"]))
else:
    best = max(rows, key=lambda r: abs(float(r["top_x"]) - float(r["bottom_x"])))
print(int(best["frame"]))
EOF
}

do_hero() {
  mkdir -p out/render/final/hero
  for n in "${SEQS[@]}"; do
    f=$(hero_frame "$n")
    out=$(printf "out/render/final/hero/%s_f%04d.png" "$n" "$f")
    if [[ -f "$out" ]]; then continue; fi
    log "hero still $n frame $f (256 spp)"
    ./build/pathtracer "${HERO_ARGS[@]}" -f "$out" "$(printf "out/sim/final/%s/frames/frame_%04d.dae" "$n" "$f")" > /dev/null
    rm -f "${out%.png}_rate.png"
  done
}

do_encode() {
  for n in "${SEQS[@]}"; do
    count=$(ls "out/render/final/$n"/frame_*.png 2>/dev/null | wc -l | tr -d ' ')
    if [[ "$count" != 121 ]]; then
      echo "out/render/final/$n has $count of 121 frames; render (or copy) the rest first" >&2
      exit 1
    fi
  done
  log "encoding videos"
  for n in "${SEQS[@]}"; do
    ffmpeg -hide_banner -loglevel error -y -framerate 30 -i "out/render/final/$n/frame_%04d.png" \
      -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart "out/render/final/$n.mp4"
  done
  MAX_WIDTH=1920 scripts/make_video.sh --hstack out/render/final/drop_ms_vs_xpbd.mp4 \
    out/render/final/final_drop_ms.mp4 "mass-spring" out/render/final/final_drop_xpbd.mp4 "XPBD"
  MAX_WIDTH=1920 scripts/make_video.sh --hstack out/render/final/shake_ms_vs_xpbd.mp4 \
    out/render/final/final_shake_ms.mp4 "mass-spring" out/render/final/final_shake_xpbd.mp4 "XPBD"
}

case "$STAGE" in
  export) do_export ;;
  render) do_export; do_render ;;
  hero) do_export; do_hero ;;
  encode) do_encode ;;
  all) do_export; do_render; do_hero; do_encode ;;
  *) echo "usage: $0 [export|render|hero|encode|all]" >&2; exit 2 ;;
esac
log "done ($STAGE)"
