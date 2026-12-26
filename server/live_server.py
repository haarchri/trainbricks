#!/usr/bin/env python3
# -----------------------------------------------
# live_server.py — the Rail Wizard signal box 🚂🚂
#
# Serves the track editor at http://localhost:8477 with live view
# and drive controls — for MULTIPLE trains: each hub gets its own
# timetable, its own calibration and its own dot on the map.
#
# Usage (from the repo root):
#   python3 server/live_server.py      (or ./server/drive.sh)
# -----------------------------------------------
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

# repo root (this file lives in server/)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8477

clients = []
lock = threading.Lock()
procs = {}          # hub name -> running pybricksdev process


def broadcast(obj):
    msg = ("data: " + json.dumps(obj) + "\n\n").encode()
    with lock:
        for q in list(clients):
            q.put(msg)


def run_train(hub, duty, laps, start="", ready=None):
    try:
        where = f" from '{start}'" if start else ""
        broadcast({"type": "status", "hub": hub,
                   "text": f"{hub}: building timetable (duty {duty}, {laps} rounds{where})..."})
        subprocess.run([sys.executable, "server/make_drive.py",
                        str(duty), str(laps), hub, start],
                       cwd=ROOT, check=True, capture_output=True)
        broadcast({"type": "plan", "hub": hub})
        broadcast({"type": "status", "hub": hub,
                   "text": f"{hub}: connecting..."})
        env = dict(os.environ, PYTHONUNBUFFERED="1")
        proc = subprocess.Popen(
            [os.path.join(ROOT, ".venv/bin/pybricksdev"),
             "run", "ble", "--name", hub, f"drive_map_{hub}.py"],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, env=env)
        procs[hub] = proc
        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            print(f"[{hub}] {line}")
            if ready is not None and line.startswith("Start in"):
                ready.set()   # program flashed & countdown running
            if line.startswith("@SEC"):
                _, i, lap = line.split()
                broadcast({"type": "sec", "hub": hub,
                           "i": int(i), "lap": int(lap)})
            elif line.startswith("@DONE"):
                broadcast({"type": "done", "hub": hub})
            elif "TimeoutError" in line:
                broadcast({"type": "status", "hub": hub, "text":
                           f"hub '{hub}' not found — press its button "
                           "(blue blink?) and try Play again"})
            else:
                broadcast({"type": "line", "hub": hub, "text": line})
        proc.wait()
    except Exception as e:
        broadcast({"type": "status", "hub": hub, "text": f"{hub}: error: {e}"})
    finally:
        procs.pop(hub, None)
        broadcast({"type": "idle", "hub": hub})


def stop_hub(hub):
    proc = procs.get(hub)
    if proc:
        proc.send_signal(signal.SIGINT)


def run_both(a, b):
    """All-or-nothing double launch: train B only starts after train A is
    confirmed flashed & counting down. If B fails, A is stopped — no
    crash with a parked train on the track."""
    ready_a = threading.Event()
    threading.Thread(target=run_train,
                     args=(a["hub"], a["duty"], a["laps"], a["start"]),
                     kwargs={"ready": ready_a}, daemon=True).start()
    if not ready_a.wait(45):
        stop_hub(a["hub"])
        broadcast({"type": "status", "text":
                   f"⚠️ {a['hub']} not flashed — {b['hub']} NOT started "
                   "(no crash). Wake the hub, try again."})
        return
    broadcast({"type": "status", "text":
               f"{a['hub']} rolling ✓ — now flashing {b['hub']}..."})
    ready_b = threading.Event()
    threading.Thread(target=run_train,
                     args=(b["hub"], b["duty"], b["laps"], b["start"]),
                     kwargs={"ready": ready_b}, daemon=True).start()
    if not ready_b.wait(45):
        stop_hub(b["hub"])
        stop_hub(a["hub"])
        broadcast({"type": "status", "text":
                   f"⚠️ {b['hub']} not flashed — {a['hub']} STOPPED "
                   "(no crash). Wake both hubs, try again."})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def serve_file(self, name, ctype):
        try:
            data = open(os.path.join(ROOT, name), "rb").read()
        except OSError:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path
        if path == "/":
            self.serve_file("server/track_editor.html", "text/html")
        elif path == "/track.json":
            self.serve_file("track.json", "application/json")
        elif path == "/drive_plan.json":
            hub = parse_qs(url.query).get("hub", ["police"])[0]
            self.serve_file(f"drive_plan_{os.path.basename(hub)}.json",
                            "application/json")
        elif path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            q = queue.Queue()
            with lock:
                clients.append(q)
            try:
                while True:
                    try:
                        msg = q.get(timeout=15)
                    except queue.Empty:
                        msg = b": ping\n\n"
                    self.wfile.write(msg)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                with lock:
                    if q in clients:
                        clients.remove(q)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        if url.path == "/start":
            hub = qs.get("hub", ["police"])[0].strip() or "police"
            if hub in procs:
                self.reply(409, {"error": f"{hub} is already driving"})
                return
            duty = max(20, min(100, int(qs.get("duty", ["50"])[0])))
            laps = max(1, min(99, int(qs.get("laps", ["1"])[0])))
            start = qs.get("start", [""])[0]
            threading.Thread(target=run_train, args=(hub, duty, laps, start),
                             daemon=True).start()
            self.reply(200, {"ok": True})
        elif url.path == "/track.json":
            # the editor saves the track directly to the server
            try:
                length = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(length))
                assert isinstance(data.get("pieces"), list)
            except Exception:
                self.reply(400, {"error": "invalid track.json"})
                return
            with open(os.path.join(ROOT, "track.json"), "w") as f:
                json.dump(data, f, indent=1)
            broadcast({"type": "status", "text": "track.json saved 💾"})
            self.reply(200, {"ok": True})
        elif url.path == "/start_both":
            try:
                length = int(self.headers.get("Content-Length", 0))
                specs = json.loads(self.rfile.read(length))
                assert isinstance(specs, list) and len(specs) == 2
                for s in specs:
                    s["hub"] = str(s["hub"]).strip()
                    s["duty"] = max(20, min(100, int(s.get("duty", 50))))
                    s["laps"] = max(1, min(99, int(s.get("laps", 1))))
                    s["start"] = str(s.get("start", ""))
            except Exception:
                self.reply(400, {"error": "need exactly two trains"})
                return
            for s in specs:
                if s["hub"] in procs:
                    self.reply(409, {"error": f"{s['hub']} is already driving"})
                    return
            threading.Thread(target=run_both, args=(specs[0], specs[1]),
                             daemon=True).start()
            self.reply(200, {"ok": True})
        elif url.path == "/stop":
            hub = qs.get("hub", [None])[0]
            stopped = []
            for name, proc in list(procs.items()):
                if hub is None or name == hub:
                    proc.send_signal(signal.SIGINT)
                    stopped.append(name)
            self.reply(200, {"stopped": stopped})
        else:
            self.send_response(404)
            self.end_headers()


server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
print(f"Rail Wizard signal box: http://localhost:{PORT}/   (Ctrl+C to quit)")
if "--no-browser" not in sys.argv:
    webbrowser.open(f"http://localhost:{PORT}/")
try:
    threading.Event().wait()
except KeyboardInterrupt:
    for proc in procs.values():
        proc.send_signal(signal.SIGINT)
    print("\nbye!")
