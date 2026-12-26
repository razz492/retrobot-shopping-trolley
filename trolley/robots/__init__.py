"""Robot adapters.

Every adapter offers the same small surface, so the UI never knows which one is running:

    manual()          release the drive so a person can push the trolley
    scan()            look for one person and lock on to them
    follow()          follow the locked person
    goto(path, mode)  drive to path[-1]; mode is "guide" or "return"
    stop()            stop moving and drop the current job
    status()          dict: pose (x, y, th) in store metres or None,
                      nav    idle | moving | arrived | failed
                      target none | scanning | locked | lost
                      progress 0..1 (scan), distance (m) or None, battery 0..100 or None,
                      qr     code read by an onboard scanner since the last call, or None
    close()
"""


def make_robot(cfg, store):
    kind = cfg["robot"]
    if kind == "sim":
        from .sim import SimRobot
        return SimRobot(cfg, store)
    if kind == "ros":
        from .ros import RosRobot
        return RosRobot(cfg, store)
    raise SystemExit("config: robot must be 'sim' or 'ros', not %r" % kind)
