#!/bin/sh
# Record a lap AND watch the track being drawn live.
#
# Usage:  ./recording/record.sh
#
# Sends record_lap.py to the hub "police" over Bluetooth, saves everything
# the hub prints into log.txt, and draws the track live with the turtle.
# Turn the hub ON first (blinking light), then run this.
cd "$(dirname "$0")/.." || exit 1
PYTHONUNBUFFERED=1 .venv/bin/pybricksdev run ble --name police recording/record_lap.py \
  | tee log.txt \
  | .venv/bin/python3 -u recording/draw_track.py --live
