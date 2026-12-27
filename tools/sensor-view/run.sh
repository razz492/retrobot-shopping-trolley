#!/usr/bin/env bash
# Live view of a YDLidar and a RealSense camera. Starts only those two sensors; the motors are not involved.
# LIDAR_PARAMS = the lidar's settings file. YDLIDAR_WS = the ROS workspace that holds its driver.
cd "$(dirname "$(readlink -f "$0")")"
if pgrep -f "ydlidar_ros2_driver_node|realsense2_camera_node" >/dev/null; then echo "The sensors are already in use by another program." >&2; exit 1; fi
for f in /opt/ros/*/setup.bash; do source "$f"; done
source "${YDLIDAR_WS:-$HOME/ydlidar_ros2_ws}/install/setup.bash"
export ROS_DOMAIN_ID=77 ROS_LOCALHOST_ONLY=1 QT_QPA_PLATFORM=xcb       # kept apart from the robot's own ROS network
CFG=$(mktemp --suffix=.yaml)
sed -E 's/(angle_max:).*/\1 180.0/; s/(angle_min:).*/\1 -180.0/' "${LIDAR_PARAMS:-$HOME/workspace/robofun-1.0/platform/scuttle/ROS2/src/generic_robot_driver/config/ydlidar.yaml}" > "$CFG"
"$(ros2 pkg prefix ydlidar_ros2_driver)/lib/ydlidar_ros2_driver/ydlidar_ros2_driver_node" --ros-args --params-file "$CFG" -r scan:=/chk/scan & L=$!
"$(ros2 pkg prefix realsense2_camera)/lib/realsense2_camera/realsense2_camera_node" --ros-args -r __ns:=/chk -r __node:=cam -p enable_infra1:=false -p enable_infra2:=false \
  -p enable_gyro:=false -p enable_accel:=false \
  -r "~/color/image_raw:=/chk/color/image_raw" -r "~/depth/image_rect_raw:=/chk/depth/image_rect_raw" & R=$!
V=
trap 'kill $V 2>/dev/null; kill -INT $L $R 2>/dev/null; for i in 1 2 3 4 5 6; do kill -0 $L 2>/dev/null || kill -0 $R 2>/dev/null || break; sleep .5; done; kill $L $R 2>/dev/null; rm -f "$CFG"' EXIT
trap 'exit' INT TERM HUP
python3 view.py & V=$!; wait $V
