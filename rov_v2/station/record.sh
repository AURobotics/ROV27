#!/usr/bin/env bash
# usage: ./record.sh [run_name]      Ctrl+C to stop
here="$(cd "$(dirname "$0")" && pwd)"
out="${BAG_DIR:-$HOME/rov_bags}/$(date +%Y%m%d_%H%M%S)_${1:-pool}"
mkdir -p "$(dirname "$out")"
echo "recording -> $out"
exec ros2 bag record -s mcap -o "$out" --topics $(cat "$here/topics.txt")
