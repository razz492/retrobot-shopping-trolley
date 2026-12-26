#!/usr/bin/env python3
"""Stand-in for the real robot, to try "robot": "ros" without hardware.

Serves navigate_to_pose, publishes map -> base_link and /trolley/target_status.
It drives in straight lines and ignores shelves. Run it in a sourced ROS 2 shell:
    python3 tools/fake_ros_robot.py [start_x start_y] [speed]
"""
import json
import math
import sys
import time

import rclpy
from geometry_msgs.msg import TransformStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionServer, CancelResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import String
from tf2_ros import TransformBroadcaster


class FakeRobot(Node):
    def __init__(self, x, y, speed):
        super().__init__("fake_robot")
        self.x, self.y, self.yaw, self.speed = x, y, 0.0, speed
        self.mode, self.scan_t = "idle", 0.0
        self.tf = TransformBroadcaster(self)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.create_subscription(String, "/trolley/mode", self.on_mode, latched)
        self.status = self.create_publisher(String, "/trolley/target_status", 10)
        self.create_timer(0.05, self.publish)
        self.server = ActionServer(self, NavigateToPose, "navigate_to_pose", self.drive,
                                   cancel_callback=lambda g: CancelResponse.ACCEPT,
                                   callback_group=ReentrantCallbackGroup())

    def on_mode(self, msg):
        self.get_logger().info("mode: " + msg.data)
        self.mode, self.scan_t = msg.data, time.monotonic()

    def publish(self):
        t = TransformStamped()
        t.header.stamp = self.get_clock().now().to_msg()
        t.header.frame_id, t.child_frame_id = "map", "base_link"
        t.transform.translation.x, t.transform.translation.y = self.x, self.y
        t.transform.rotation.z, t.transform.rotation.w = math.sin(self.yaw / 2), math.cos(self.yaw / 2)
        self.tf.sendTransform(t)
        if self.mode in ("scan", "follow"):
            p = min(1.0, (time.monotonic() - self.scan_t) / 2) if self.mode == "scan" else 1.0
            self.status.publish(String(data=json.dumps(
                {"state": "locked" if p >= 1 else "scanning", "progress": p, "distance": 1.1})))

    def drive(self, goal):
        p = goal.request.pose.pose.position
        self.get_logger().info("goal: %.2f %.2f" % (p.x, p.y))
        while rclpy.ok():
            if goal.is_cancel_requested:
                goal.canceled()
                self.get_logger().info("goal cancelled")
                return NavigateToPose.Result()
            d, step = math.hypot(p.x - self.x, p.y - self.y), self.speed * 0.05
            if d <= step:
                self.x, self.y = p.x, p.y
                goal.succeed()
                self.get_logger().info("goal reached")
                return NavigateToPose.Result()
            self.yaw = math.atan2(p.y - self.y, p.x - self.x)
            self.x += (p.x - self.x) * step / d
            self.y += (p.y - self.y) * step / d
            time.sleep(0.05)
        return NavigateToPose.Result()


def main():
    a = [float(v) for v in sys.argv[1:]]
    rclpy.init()
    node = FakeRobot(a[0] if a else 2.0, a[1] if len(a) > 1 else 2.0, a[2] if len(a) > 2 else 1.0)
    try:
        rclpy.spin(node, executor=MultiThreadedExecutor())
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


if __name__ == "__main__":
    main()
