# -----------------------------------------------
# Track Drawer — runs on your Mac, not on the hub!
#
# Two ways to use it:
#
#   1. Afterwards, from a saved log file (run from the repo root):
#        python3 recording/draw_track.py            (reads log.txt)
#        python3 recording/draw_track.py mylap.txt  (reads another file)
#      Draws your raw drive in gray and a version snapped to real
#      LEGO track pieces in blue — plus the parts list of your track.
#
#   2. LIVE while the train is driving (see recording/record.sh):
#        pybricksdev run ble --name police recording/record_lap.py | tee log.txt | python3 -u recording/draw_track.py --live
# -----------------------------------------------

import sys
import math
import turtle

# --- Tune this number to your train ----------------------------
# How fast your train really is at duty 100 (full power), in mm per second.
# (The snapping below also self-corrects this using your curves.)
SPEED_FULL = 600.0   # mm/s at duty 100

# --- LEGO track geometry (don't change) -------------------------
CURVE_RADIUS = 320.0   # mm, standard curved track (R40)
CURVE_ANGLE = 22.5     # degrees per curve piece (16 pieces = circle)
STRAIGHT_LEN = 128.0   # mm per straight piece
# ----------------------------------------------------------------

LIVE = "--live" in sys.argv
files = [a for a in sys.argv[1:] if not a.startswith("-")]
filename = files[0] if files else "log.txt"


def parse(line):
    """'1200,50,1' -> (time_ms, duty, curve) or None for other lines."""
    parts = line.strip().split(",")
    if len(parts) != 3:
        return None
    try:
        return int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None


def step_geometry(prev, now, x, y, heading):
    """Pure math: advance (x, y, heading) from one log sample to the next.
    Positions are in mm, heading in degrees. Returns (x, y, heading, dist)."""
    t_prev, duty, curve = prev
    dt = (now[0] - t_prev) / 1000.0    # seconds
    speed = SPEED_FULL * duty / 100.0  # mm/s
    dist = speed * dt                  # mm driven in this tick
    if curve != 0 and dist > 0:
        heading += math.degrees(dist / CURVE_RADIUS) * curve
    x += dist * math.cos(math.radians(heading))
    y += dist * math.sin(math.radians(heading))
    return x, y, heading, dist


screen = turtle.Screen()
screen.title("Police train track 🚂" + (" — LIVE" if LIVE else ""))
screen.bgcolor("white")


def fit_view(min_x, min_y, max_x, max_y):
    """Zoom the window so the rectangle (in mm) fits, keeping circles round."""
    margin = 200.0  # mm of breathing room around the track
    min_x -= margin; min_y -= margin
    max_x += margin; max_y += margin
    w, h = max_x - min_x, max_y - min_y
    aspect = screen.window_width() / screen.window_height()
    if w / h > aspect:   # track wider than window: grow height
        extra = w / aspect - h
        min_y -= extra / 2; max_y += extra / 2
    else:                # track taller than window: grow width
        extra = h * aspect - w
        min_x -= extra / 2; max_x += extra / 2
    screen.setworldcoordinates(min_x, min_y, max_x, max_y)


t = turtle.Turtle()
t.shape("turtle")
t.speed(0)
total_dist = 0.0


def finish():
    print(f"Total distance driven: {total_dist / 1000:.2f} m")
    print("Close the window to exit.")


# ================= LIVE MODE =====================================
if LIVE:
    import threading
    import queue

    t.color("blue")
    t.pensize(3)
    t.dot(10, "red")

    q = queue.Queue()

    def reader():
        for line in sys.stdin:
            q.put(line)
        q.put(None)  # stream ended

    threading.Thread(target=reader, daemon=True).start()

    state = {"prev": None, "x": 0.0, "y": 0.0, "h": 0.0,
             "view": [-1000.0, -1000.0, 1000.0, 1000.0]}
    fit_view(*state["view"])

    def tick():
        global total_dist
        while True:
            try:
                line = q.get_nowait()
            except queue.Empty:
                screen.ontimer(tick, 50)
                return
            if line is None:
                finish()
                return
            sample = parse(line)
            if sample is None:
                if line.strip():
                    print("hub:", line.strip())
                continue
            if state["prev"] is not None:
                x, y, h, dist = step_geometry(
                    state["prev"], sample, state["x"], state["y"], state["h"])
                total_dist += dist
                t.left(h - state["h"])
                t.goto(x, y)
                state["x"], state["y"], state["h"] = x, y, h
                v = state["view"]
                if x < v[0] or y < v[1] or x > v[2] or y > v[3]:
                    v[0] = min(v[0], x - 500); v[1] = min(v[1], y - 500)
                    v[2] = max(v[2], x + 500); v[3] = max(v[3], y + 500)
                    fit_view(*v)
            state["prev"] = sample

    print("Live mode: waiting for data from the hub...")
    tick()
    turtle.done()
    sys.exit(0)

# ================= FILE MODE =====================================
samples = []
with open(filename) as f:
    for line in f:
        sample = parse(line)
        if sample is not None:
            samples.append(sample)

if len(samples) < 2:
    print("No usable data found in", filename)
    sys.exit(1)

print(f"Loaded {len(samples)} samples, "
      f"{(samples[-1][0] - samples[0][0]) / 1000:.1f} seconds of driving.")

# --- Pass 1: raw path (what the stopwatch says) -------------------
raw_points = [(0.0, 0.0)]
x = y = h = 0.0
for i in range(1, len(samples)):
    x, y, h, dist = step_geometry(samples[i - 1], samples[i], x, y, h)
    total_dist += dist
    raw_points.append((x, y))

# --- Pass 2: split the drive into straight/curve segments ---------
# Each segment: (curve_state, distance_mm while in that state)
segments = []
for i in range(1, len(samples)):
    t_prev, duty, curve = samples[i - 1]
    dt = (samples[i][0] - t_prev) / 1000.0
    dist = SPEED_FULL * duty / 100.0 * dt
    if dist <= 0:
        continue  # train was standing still
    if segments and segments[-1][0] == curve:
        segments[-1][1] += dist
    else:
        segments.append([curve, dist])

# Merge tiny blips (shorter than half a piece) into the previous segment
cleaned = []
for curve, dist in segments:
    if cleaned and (dist < 60.0 or curve == cleaned[-1][0]):
        cleaned[-1][1] += dist
    else:
        cleaned.append([curve, dist])
segments = cleaned

# --- Pass 3: snap to real LEGO pieces ------------------------------
# Physics of a closed loop: all its curves MUST add up to exactly 360°
# (per lap). That calibrates the real speed, no matter how wrong the
# SPEED_FULL guess was. Drove more than one lap? Use --loops 2 etc.
LOOPS = 1
if "--loops" in sys.argv:
    LOOPS = int(sys.argv[sys.argv.index("--loops") + 1])

net_raw_deg = sum(math.degrees(d / CURVE_RADIUS) * c for c, d in segments if c)
if abs(net_raw_deg) > 45:
    corr = 360.0 * LOOPS / abs(net_raw_deg)
else:
    corr = 1.0  # no real net rotation (e.g. figure-eight): can't calibrate
turn_sign = 1 if net_raw_deg >= 0 else -1

# Apply the corrected speed to all measured distances
segments = [[c, d * corr] for c, d in segments]

# Snap each curve to whole pieces (n * 22.5°)
final = []
for curve, dist in segments:
    if curve == 0:
        n = round(dist / STRAIGHT_LEN)
        if n > 0:
            final.append(["straight", n, 0])
    else:
        n = max(1, round(math.degrees(dist / CURVE_RADIUS) / CURVE_ANGLE))
        final.append(["curve", n, curve])

# Rounding may leave the lap at e.g. 15 or 17 curve pieces — fix the
# total so it is exactly 16 per lap (a full circle), adjusting the
# curves whose rounding was most borderline.
target_pieces = 16 * LOOPS * turn_sign
seg_raw = [s for s in segments if s[0] != 0]
while True:
    net = sum(n * d for kind, n, d in final if kind == "curve")
    if net == target_pieces or not seg_raw:
        break
    need = 1 if net < target_pieces else -1
    best, best_err = None, None
    for idx, item in enumerate(final):
        if item[0] != "curve":
            continue
        k = [s for s in final[:idx] if s[0] == "curve"]
        raw_n = math.degrees(seg_raw[len(k)][1] / CURVE_RADIUS) / CURVE_ANGLE
        new_n = item[1] + need * item[2]
        if new_n < 1:
            continue
        err = abs(new_n - raw_n)
        if best_err is None or err < best_err:
            best, best_err = idx, err
    if best is None:
        break
    final[best][1] += need * final[best][2]

# --- Build the snapped path -----------------------------------------
def build_path(final):
    """Turn the piece sequence into drawing points. Returns (points, gap)."""
    pts = [(0.0, 0.0)]
    x = y = h = 0.0
    for kind, n, direction in final:
        if kind == "straight":
            x += n * STRAIGHT_LEN * math.cos(math.radians(h))
            y += n * STRAIGHT_LEN * math.sin(math.radians(h))
            pts.append((x, y))
        else:
            # draw the arc in small steps so it looks round
            step_deg = CURVE_ANGLE / 5 * direction
            step_len = CURVE_RADIUS * math.radians(CURVE_ANGLE / 5)
            for _ in range(n * 5):
                h += step_deg
                x += step_len * math.cos(math.radians(h - step_deg / 2))
                y += step_len * math.sin(math.radians(h - step_deg / 2))
                pts.append((x, y))
    return pts, math.hypot(pts[-1][0], pts[-1][1])


# The curve angles are now exact, but straight counts can still be off
# by a piece. Greedily add/remove one straight piece wherever it brings
# start and end closest together.
snap_points, gap = build_path(final)
for _ in range(20):
    best = None
    for idx, item in enumerate(final):
        if item[0] != "straight":
            continue
        for delta in (-1, 1):
            if item[1] + delta < 1:
                continue
            item[1] += delta
            _, g = build_path(final)
            item[1] -= delta
            if g < gap - 1 and (best is None or g < best[0]):
                best = (g, idx, delta)
    if best is None:
        break
    gap, idx, delta = best[0], best[1], best[2]
    final[idx][1] += delta
snap_points, gap = build_path(final)

# --- Parts list -------------------------------------------------------
n_straight = sum(n for kind, n, d in final if kind == "straight")
n_left = sum(n for kind, n, d in final if kind == "curve" and d > 0)
n_right = sum(n for kind, n, d in final if kind == "curve" and d < 0)
print()
print("Your track, snapped to LEGO pieces:")
print(f"  {n_straight} straight pieces")
print(f"  {n_left} curve pieces driven as LEFT curves")
print(f"  {n_right} curve pieces driven as RIGHT curves")
print(f"  speed self-calibration: x{corr:.2f} "
      f"(real SPEED_FULL is about {SPEED_FULL * corr:.0f} mm/s)")
print(f"  loop closes within {gap / 10:.0f} cm")
if gap > 300:
    print("  (big gap: a curve was probably marked too short/long — "
          "you can fix it in the track editor)")

# Save the piece sequence for the track editor
import json
with open("track.json", "w") as f:
    json.dump({"pieces": [{"kind": k, "n": n, "dir": d} for k, n, d in final],
               "speed_full": round(SPEED_FULL * corr)}, f, indent=1)
print("  piece sequence saved to track.json")

# --- Draw: raw in gray, snapped in blue ------------------------------
all_pts = raw_points + snap_points
fit_view(min(p[0] for p in all_pts), min(p[1] for p in all_pts),
         max(p[0] for p in all_pts), max(p[1] for p in all_pts))

t.color("gray85")
t.pensize(2)
t.penup(); t.goto(raw_points[0]); t.pendown()
for p in raw_points:
    t.goto(p)

t.color("blue")
t.pensize(4)
t.penup(); t.goto(snap_points[0]); t.pendown()
t.dot(12, "red")
for p in snap_points:
    t.goto(p)

finish()
turtle.done()
