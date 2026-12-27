"""Live lidar and camera view, 1280x800. Tap Close (or press q) to end. Moves nothing."""
import math, time
import cv2, numpy as np, rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image, LaserScan
W, H, C, SC = 1280, 800, (400, 430), 118          # window, lidar centre, pixels per metre
now, got, close = time.monotonic, {}, []
rclpy.init(); node = rclpy.create_node("sensor_view")
q = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
for k, t, m in (("scan", LaserScan, "/chk/scan"), ("color", Image, "/chk/color/image_raw"), ("depth", Image, "/chk/depth/image_rect_raw")):
    node.create_subscription(t, m, lambda msg, k=k: got.__setitem__(k, (now(), msg)), q if k == "scan" else 1)
def text(im, s, p, size=.6, c=(255, 255, 255), w=1): cv2.putText(im, s, p, cv2.FONT_HERSHEY_SIMPLEX, size, c, w, cv2.LINE_AA)
def fresh(k): return k in got and now() - got[k][0] < 2
def draw():
    im = np.full((H, W, 3), (45, 43, 13), np.uint8)
    cv2.ellipse(im, C, (355, 355), 0, -185, 5, (72, 70, 30), -1)          # the angles the robot uses
    for r in (1, 2, 3):
        cv2.circle(im, C, r * SC, (120, 115, 70), 1, cv2.LINE_AA); text(im, "%d m" % r, (C[0] + 5, C[1] - r * SC + 18), .5, (180, 180, 150))
    text(im, "Lidar", (20, 36), .9, w=2); text(im, "FRONT", (C[0] - 32, 66), .6, (77, 216, 255), 2)
    if fresh("scan"):
        m = got["scan"][1]; front = []
        for i, r in enumerate(m.ranges):
            if not (max(m.range_min, .04) < r < m.range_max): continue
            a = m.angle_min + i * m.angle_increment; x, y = int(C[0] - r * math.sin(a) * SC), int(C[1] - r * math.cos(a) * SC)
            if abs(a) < math.radians(45): front.append(r)
            if 0 <= x < 795 and 45 < y < 700: cv2.circle(im, (x, y), 4, (90, 90, 255) if r < .5 else (120, 230, 120), -1, cv2.LINE_AA)
        n = min(front) if front else None
        text(im, "Nearest in front: %s" % ("%.2f m" % n if n else "nothing seen"), (20, 740), .8, (90, 90, 255) if n and n < .5 else (255, 255, 255), 2)
    else: text(im, "Waiting for the lidar...", (280, 440), .8)
    text(im, "Red = closer than 0.5 m.  Lighter half = the part the robot uses.", (20, 775), .55, (190, 190, 170))
    cv2.fillConvexPoly(im, np.array([(C[0], C[1] - 13), (C[0] - 9, C[1] + 9), (C[0] + 9, C[1] + 9)]), (77, 216, 255))
    for k, y, name in (("color", 45, "Camera"), ("depth", 405, "Depth: red near, blue 5 m, black no reading")):
        text(im, name, (805, y - 10), .6, w=1); cv2.rectangle(im, (805, y), (1264, y + 344 - 25), (30, 28, 8), -1)
        if not fresh(k): text(im, "Waiting for the camera...", (900, y + 165), .7); continue
        m = got[k][1]
        if k == "color":
            f = np.frombuffer(m.data, np.uint8).reshape(m.height, m.step)[:, :m.width * 3].reshape(m.height, m.width, 3)
            f = f[..., ::-1] if m.encoding == "rgb8" else f
        else:
            z = np.frombuffer(m.data, np.uint16).reshape(m.height, m.step // 2)[:, :m.width]
            f = cv2.applyColorMap(255 - np.clip(z / 5000. * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_JET); f[z == 0] = 0
            c = z[m.height // 2 - 15:m.height // 2 + 15, m.width // 2 - 15:m.width // 2 + 15]; c = c[c > 0]
        s = min(459 / f.shape[1], 319 / f.shape[0]); f = cv2.resize(np.ascontiguousarray(f), None, fx=s, fy=s); h, w = f.shape[:2]
        if k == "depth":
            cv2.drawMarker(f, (w // 2, h // 2), (255, 255, 255), cv2.MARKER_CROSS, 20, 2)
            text(f, "%.2f m" % (np.median(c) / 1000) if c.size else "no reading", (w // 2 + 14, h // 2 - 10), .7, w=2)
        im[y:y + h, 805 + (459 - w) // 2:805 + (459 - w) // 2 + w] = f
    cv2.rectangle(im, (1064, 735), (1264, 790), (77, 216, 255), -1); text(im, "Close", (1125, 771), .9, (45, 43, 13), 2)
    return im
cv2.namedWindow("Sensors", cv2.WINDOW_NORMAL); cv2.setWindowProperty("Sensors", cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
cv2.setMouseCallback("Sensors", lambda e, x, y, *_: close.append(1) if e == cv2.EVENT_LBUTTONDOWN and x > 1040 and y > 720 else None)
last = 0
while not close:
    rclpy.spin_once(node, timeout_sec=.02)
    if now() - last > .08:
        last = now(); cv2.imshow("Sensors", draw())
        if cv2.waitKey(1) & 255 in (27, ord("q")): break
        if cv2.getWindowProperty("Sensors", cv2.WND_PROP_VISIBLE) < 1: break
