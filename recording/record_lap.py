# -----------------------------------------------
# Track Recorder for the "police" train
#
# Runs on: LEGO City Hub + train motor on Port A + LEGO Remote
# Use with: https://code.pybricks.com/
#
# How to record your track:
#   1. Start this program, press a remote button to connect the remote.
#   2. Left  "+" / "-"  : speed up / slow down (keep speed CONSTANT while recording!)
#   3. Left  red button : stop the train
#   4. Right "+" (hold) : train is currently in a LEFT curve
#   5. Right "-" (hold) : train is currently in a RIGHT curve
#   6. Center (green)   : finish recording (prints END)
#
# The terminal in Pybricks Code fills with lines like "1200,50,1".
# After one full lap: copy ALL of them into a file called log.txt
# in the repo root, then run on your Mac:
#   python3 recording/draw_track.py
# (or do it all in one go with ./recording/record.sh)
# -----------------------------------------------

from pybricks.hubs import CityHub
from pybricks.pupdevices import DCMotor, Remote
from pybricks.parameters import Port, Color, Button
from pybricks.tools import wait, StopWatch

MOTOR_DIR = 1       # set to -1 if the train drives backwards
SPEED_STEP = 10     # duty change per button press
LOG_EVERY_MS = 100  # one log line every 100 ms

hub = CityHub()
hub.light.on(Color.ORANGE)

motor = DCMotor(Port.A)

print("Waiting for remote... press its green center button now!")
try:
    remote = Remote(timeout=60000)
except OSError:
    print("No remote found within 60 s. Start again and press")
    print("the green button on the remote while the hub light is orange.")
    raise SystemExit
hub.light.on(Color.GREEN)
print("Remote connected! Recording starts now.")
print("time_ms,duty,curve")

duty = 0
prev_pressed = ()
watch = StopWatch()
running = True

while running:
    try:
        pressed = remote.buttons.pressed()
    except OSError:
        pressed = ()
        hub.light.on(Color.RED)

    # React only to NEW button presses for speed changes
    if Button.LEFT_PLUS in pressed and Button.LEFT_PLUS not in prev_pressed:
        duty = min(duty + SPEED_STEP, 100)
    if Button.LEFT_MINUS in pressed and Button.LEFT_MINUS not in prev_pressed:
        duty = max(duty - SPEED_STEP, 0)
    if Button.LEFT in pressed:
        duty = 0
    if Button.CENTER in pressed:
        running = False

    # Curves: hold right "+" for left curve, right "-" for right curve
    if Button.RIGHT_PLUS in pressed:
        curve = 1    # left curve
        remote.light.on(Color.BLUE)
    elif Button.RIGHT_MINUS in pressed:
        curve = -1   # right curve
        remote.light.on(Color.MAGENTA)
    else:
        curve = 0
        remote.light.on(Color.GREEN)

    prev_pressed = pressed

    if duty == 0:
        motor.stop()
    else:
        motor.dc(duty * MOTOR_DIR)

    # One CSV log line per tick: time, speed, curve state
    print(watch.time(), duty, curve, sep=",")

    wait(LOG_EVERY_MS)

motor.stop()
print("END")
hub.light.on(Color.ORANGE)
