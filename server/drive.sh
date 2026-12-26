#!/bin/sh
# Rail Wizard signal box — starts the server in the background (it
# survives closing the terminal) and opens the cockpit. Run it as
# often as you like: if the server is already up, it just opens
# the browser.
cd "$(dirname "$0")/.." || exit 1
if ! curl -s -o /dev/null --max-time 1 http://localhost:8477/; then
  nohup python3 server/live_server.py --no-browser >> server.log 2>&1 &
  sleep 1.5
  if curl -s -o /dev/null --max-time 2 http://localhost:8477/; then
    echo "signal box started (log: server.log)"
  else
    echo "could not start — see server.log:"
    tail -5 server.log
    exit 1
  fi
else
  echo "signal box already running"
fi
open http://localhost:8477/
