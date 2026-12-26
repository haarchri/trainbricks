#!/bin/sh
# Confirmation drive: generate the timetable from track.json and
# send it to the train. Starts at the RED DOT of the map!
#
# Usage:  ./server/confirm.sh        (duty 50, 1 lap)
#         ./server/confirm.sh 60     (another duty, 20..100)
#         ./server/confirm.sh 50 6   (duty 50, 6 laps)
#
# Before running: switch 1 lever on BRANCH, switch 2 on STRAIGHT,
# loco at the red dot facing the 3x left curve, hub turned on.
cd "$(dirname "$0")/.." || exit 1
DUTY="${1:-50}"
LAPS="${2:-1}"
python3 server/make_drive.py "$DUTY" "$LAPS" || exit 1
echo ""
echo "Sending to the train — 5s red countdown, then it drives!"
PYTHONUNBUFFERED=1 .venv/bin/pybricksdev run ble --name police drive_map_police.py \
  | tee confirm_log.txt
