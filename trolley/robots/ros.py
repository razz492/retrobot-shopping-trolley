"""ROS 2 adapter (Humble, Jazzy or newer). Needs a sourced ROS environment and nav2_msgs.

Topics and actions
    out  /trolley/mode           std_msgs/String  idle | manual | scan | follow | guide | return (latched)
    in   /trolley/target_status  std_msgs/String  JSON {"state": "scanning|locked|lost", "progress": 0..1, "distance": m}
    in   /trolley/qr_code        std_msgs/String  optional, if a robot camera reads the QR code
    in   /battery_state          sensor_msgs/BatteryState  optional
    tf   map -> base_link        trolley position
    act  navigate_to_pose        nav2_msgs/action/NavigateToPose
"""
import json
import math
import threading
import time

import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import BatteryState
from std_msgs.msg import String
from tf2_ros import Buffer, TransformException, TransformListener


class RosRobot:
    def __init__(self, cfg, store):
        c = cfg["ros"]
        self.cfg, self.lock = c, threading.RLock()
        o = c["store_origin"]
        self.ox, self.oy, self.oyaw = float(o["x"]), float(o["y"]), float(o["yaw"])
        self.nav, self.target, self.progress = "idle", "none", 0.0
        self.distance = self.battery = self.qr = self.goal = None
        self.mode, self.job = "idle", 0

        rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
        self.node = rclpy.create_node("trolley_ui")
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.mode_pub = self.node.create_publisher(String, "/trolley/mode", latched)
        self.node.create_subscription(String, "/trolley/target_status", self._on_target, 10)
        self.node.create_subscription(String, "/trolley/qr_code", self._on_qr, 10)
        self.node.create_subscription(BatteryState, "/battery_state", self._on_battery,
                                      qos_profile_sensor_data)
        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self.node)
        self.client = ActionClient(self.node, NavigateToPose, c["nav_action"])
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        self.thread = threading.Thread(target=self.executor.spin, daemon=True)
        self.thread.start()
        self._set_mode("idle")

    # Store plan: y points down. ROS map: y points up. store_origin is where the plan's
    # top-left corner sits in the ROS map, and yaw is the direction of the plan's x axis.
    def to_map(self, x, y, th=0.0):
        c, s = math.cos(self.oyaw), math.sin(self.oyaw)
        return self.ox + c * x + s * y, self.oy + s * x - c * y, self.oyaw - th

    def to_store(self, mx, my, yaw=0.0):
        c, s = math.cos(self.oyaw), math.sin(self.oyaw)
        dx, dy = mx - self.ox, my - self.oy
        return c * dx + s * dy, s * dx - c * dy, self.oyaw - yaw

    def _set_mode(self, mode):
        self.mode = mode
        self.mode_pub.publish(String(data=mode))

    def _on_target(self, msg):
        try:
            d = json.loads(msg.data)
            state = d["state"]
            progress = float(d.get("progress") or 0)
            distance = float(d["distance"]) if d.get("distance") is not None else None
        except (ValueError, KeyError, TypeError, AttributeError):
            self.node.get_logger().warn("bad /trolley/target_status: %r" % msg.data)
            return
        with self.lock:
            if self.mode in ("scan", "follow") and state in ("scanning", "locked", "lost"):
                self.target, self.progress, self.distance = state, progress, distance

    def _on_qr(self, msg):
        with self.lock:
            self.qr = msg.data

    def _on_battery(self, msg):
        p = msg.percentage
        if not math.isnan(p):
            self.battery = round(p * 100 if p <= 1.0 else p)

    def manual(self):
        with self.lock:
            self.stop()
            self._set_mode("manual")

    def scan(self):
        with self.lock:
            self.stop()
            self.target = "scanning"
            self._set_mode("scan")

    def follow(self):
        with self.lock:
            self._set_mode("follow")

    def goto(self, path, mode):
        with self.lock:
            self._cancel()
            job = self.job
            if not self.client.server_is_ready():
                self.node.get_logger().error("Nav2 action server is not available")
                self.nav = "failed"
                return
            (x, y), th = path[-1], 0.0
            for px, py in reversed(path[:-1]):
                if math.hypot(x - px, y - py) > 0.05:
                    th = math.atan2(y - py, x - px)
                    break
            mx, my, yaw = self.to_map(x, y, th)
            p = PoseStamped()
            p.header.frame_id = self.cfg["map_frame"]
            p.header.stamp = self.node.get_clock().now().to_msg()
            p.pose.position.x, p.pose.position.y = mx, my
            p.pose.orientation.z, p.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
            self.nav = "moving"
            self._set_mode(mode)
            goal = NavigateToPose.Goal(pose=p)
            self.client.send_goal_async(goal).add_done_callback(lambda f: self._accepted(f, job))

    def _accepted(self, future, job):
        handle = future.result()
        with self.lock:
            if job != self.job:          # stopped before Nav2 answered
                if handle.accepted:
                    handle.cancel_goal_async()
                return
            if not handle.accepted:
                self.nav = "failed"
                self._set_mode("idle")
                return
            self.goal = handle
        handle.get_result_async().add_done_callback(lambda f: self._finished(f, job))

    def _finished(self, future, job):
        with self.lock:
            if job != self.job:
                return
            self.goal = None
            ok = future.result().status == GoalStatus.STATUS_SUCCEEDED
            self.nav = "arrived" if ok else "failed"
            self._set_mode("idle")

    def _cancel(self):
        self.job += 1
        if self.goal is not None:
            self.goal.cancel_goal_async()
            self.goal = None

    def stop(self):
        with self.lock:
            self._cancel()
            self.nav, self.target, self.progress, self.distance = "idle", "none", 0.0, None
            self._set_mode("idle")

    def status(self):
        pose = None
        try:
            t = self.tf.lookup_transform(self.cfg["map_frame"], self.cfg["base_frame"],
                                         rclpy.time.Time()).transform
            q = t.rotation
            yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
            pose = self.to_store(t.translation.x, t.translation.y, yaw)
        except TransformException:
            pass
        with self.lock:
            qr, self.qr = self.qr, None
            return {"pose": pose, "nav": self.nav, "target": self.target, "progress": self.progress,
                    "distance": self.distance, "battery": self.battery, "qr": qr}

    def close(self):
        self.stop()
        time.sleep(0.3)              # let the cancel and the "idle" message go out
        self.executor.shutdown(timeout_sec=1)
        self.thread.join(timeout=2)
        self.node.destroy_node()
        rclpy.shutdown()
