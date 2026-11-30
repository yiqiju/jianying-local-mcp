#!/usr/bin/env bash
# Contact sheets for reviewing footage: one tile every N seconds, read left to right,
# top to bottom, so tile k (0-based) is at about start + k*N seconds.
# Also prints duration, resolution, frame rate and colour range for each file.
#
# Usage: contact_sheet.sh <out_dir> [interval_s=2] [start_s=0] [length_s=all] -- file...
#   contact_sheet.sh /tmp/sheets 2 -- ~/Downloads/trip/*.mp4
#   contact_sheet.sh /tmp/sheets 1 20 36 -- clip.mp4      # 1 s tiles for 20-56 s
# (This ffmpeg build may lack drawtext, so tiles carry no timestamps: count tiles.)
set -euo pipefail
out=$1; shift
interval=2; start=0; length=""
[[ ${1:-} != "--" ]] && { interval=$1; shift; }
[[ ${1:-} != "--" ]] && { start=$1; shift; }
[[ ${1:-} != "--" ]] && { length=$1; shift; }
[[ ${1:-} == "--" ]] && shift
mkdir -p "$out"
for f in "$@"; do
  base=$(basename "${f%.*}")
  info=$(ffprobe -v error -select_streams v:0 \
    -show_entries stream=width,height,avg_frame_rate,color_range:format=duration -of csv=p=0 "$f" | tr '\n' ',')
  echo "$base: $info"
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f")
  span=${length:-$(python3 -c "print(max(0.1, $dur - $start))")}
  n=$(python3 -c "import math; print(max(1, math.ceil($span / $interval)))")
  cols=6; rows=$(( (n + cols - 1) / cols ))
  sheet="$out/${base}_${start}s_every${interval}s.jpg"
  ffmpeg -v error -y -ss "$start" -t "$span" -i "$f" \
    -vf "fps=1/$interval:round=down,scale=320:-1,tile=${cols}x${rows}:padding=4" \
    -frames:v 1 "$sheet"
  echo "  -> $sheet ($n tiles, ${cols} per row)"
done
