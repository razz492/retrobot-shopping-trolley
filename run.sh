#!/usr/bin/env bash
# Start the trolley screen. "./run.sh" = fullscreen kiosk, "./run.sh --server" = no browser.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")"

read -r PORT ROBOT < <(python3 -c 'from trolley.__main__ import load_config as c; c = c(); print(c["port"], c["robot"])') || {
  echo "Could not read config/config.json or config/local.json" >&2; exit 1; }

if [ "$ROBOT" = ros ]; then
  set +u
  if [ -z "${ROS_DISTRO:-}" ]; then
    for f in /opt/ros/*/setup.bash; do [ -f "$f" ] && . "$f"; done
  fi
  # Your own ROS workspace, if any: export TROLLEY_WS=~/ros2_ws
  [ -n "${TROLLEY_WS:-}" ] && . "$TROLLEY_WS/install/setup.bash"
  set -u
fi
# Secrets such as TROLLEY_API_TOKEN=... (not tracked by git)
if [ -f config/secrets.env ]; then set -a; . config/secrets.env; set +a; fi

[ "${1:-}" = --server ] && exec python3 -m trolley

BROWSER=
for b in chromium chromium-browser google-chrome google-chrome-stable; do
  command -v "$b" >/dev/null && { BROWSER=$b; break; }
done
[ -n "$BROWSER" ] || { echo "No Chromium or Chrome found. Run ./install.sh first." >&2; exit 1; }

# Keep the server alive for as long as the kiosk runs.
( trap 'kill "$pid" 2>/dev/null; wait "$pid"; exit' TERM INT
  while true; do python3 -m trolley & pid=$!; wait "$pid"; sleep 1; done ) &
SERVER=$!
trap 'kill "$SERVER" 2>/dev/null; wait "$SERVER" 2>/dev/null' EXIT
trap 'exit' TERM INT

for _ in $(seq 60); do
  python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:$PORT/api/info', timeout=1)" 2>/dev/null && break
  sleep 0.5
done

PROFILE="$HOME/.local/share/trolley-screen"
[ -d "$HOME/snap/chromium" ] || [ -x /snap/bin/chromium ] && PROFILE="$HOME/snap/chromium/common/trolley-screen"
mkdir -p "$PROFILE"

# A browser crash restarts it; closing it on purpose (Alt+F4) ends the kiosk.
until "$BROWSER" --kiosk --start-fullscreen --no-first-run --noerrdialogs --disable-session-crashed-bubble \
    --disable-pinch --overscroll-history-navigation=0 --password-store=basic --ozone-platform-hint=auto \
    --use-fake-ui-for-media-stream --user-data-dir="$PROFILE" "http://localhost:$PORT/"; do
  sleep 2
done
