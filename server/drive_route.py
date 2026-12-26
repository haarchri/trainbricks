# -----------------------------------------------
# Scripted drive for the "police" train
#
# Runs on: LEGO City Hub + train motor on Port A
# Use with: https://code.pybricks.com/
#
# The train follows the ROUTE list below all by itself —
# no remote needed. Each step is (power, seconds):
#   power: -100..100  (0 = stop, negative = backwards)
#   seconds: how long to do it
#
# Tip: record a lap with recording/record_lap.py first, then you know
# how many seconds your train needs for each part of the track!
# -----------------------------------------------

from pybricks.hubs import CityHub
from pybricks.pupdevices import DCMotor
from pybricks.parameters import Port, Color
from pybricks.tools import wait

MOTOR_DIR = 1  # set to -1 if the train drives backwards

ROUTE = [
    (40, 5),    # gentle start: power 40 for 5 seconds
    (70, 10),   # faster for 10 seconds
    (40, 3),    # slow down before the station
    (0, 4),     # stop at the station, doors open :)
    (-40, 3),   # a bit backwards
    (60, 8),    # and off again
    (0, 0),     # final stop
]

LOOP = False  # True = repeat the route forever

hub = CityHub()
motor = DCMotor(Port.A)

while True:
    hub.light.on(Color.GREEN)
    for power, seconds in ROUTE:
        print("power", power, "for", seconds, "s")
        if power == 0:
            motor.stop()
            hub.light.on(Color.RED)
        else:
            motor.dc(power * MOTOR_DIR)
            hub.light.on(Color.GREEN)
        wait(int(seconds * 1000))
    motor.stop()
    if not LOOP:
        break

hub.light.on(Color.ORANGE)
print("Route finished!")
