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

# One screen at a time: a second click on the desktop icon does nothing.
exec 9> "${XDG_RUNTIME_DIR:-/tmp}/trolley-screen.lock"
flock -n 9 || { echo "The trolley screen is already open." >&2; exit 0; }

BROWSER=
for b in chromium chromium-browser google-chrome google-chrome-stable firefox; do
  command -v "$b" >/dev/null && { BROWSER=$b; break; }
done
[ -n "$BROWSER" ] || { echo "No Chromium, Chrome or Firefox found. Run ./install.sh first." >&2; exit 1; }

# Developer options on the welcome screen: the server writes the wanted mode (full, window or close)
# to this file and sends USR1, and the loop at the end restarts the browser that way.
TROLLEY_KIOSK_FILE=$(mktemp) || exit 1
export TROLLEY_KIOSK_FILE TROLLEY_KIOSK_PID=$$
echo full > "$TROLLEY_KIOSK_FILE"
SWITCH= PID= SERVER=
trap 'SWITCH=1' USR1

stop_browser() {
  [ -n "$PID" ] || return 0
  kill "$PID" 2>/dev/null
  for _ in $(seq 50); do kill -0 "$PID" 2>/dev/null || break; sleep 0.1; done
  kill -9 "$PID" 2>/dev/null
  wait "$PID" 2>/dev/null
  PID=
}

# Keep the server alive for as long as the kiosk runs.
( trap 'kill "$pid" 2>/dev/null; wait "$pid"; exit' TERM INT
  while true; do python3 -m trolley & pid=$!; wait "$pid"; sleep 1; done ) 9>&- &
SERVER=$!
trap 'stop_browser; kill "$SERVER" 2>/dev/null; wait "$SERVER" 2>/dev/null; rm -f "$TROLLEY_KIOSK_FILE"' EXIT
trap 'exit' TERM INT HUP

for _ in $(seq 60); do
  python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:$PORT/api/info', timeout=1)" 2>/dev/null && break
  sleep 0.5
done

PROFILE="$HOME/.local/share/trolley-screen"
if [ "$BROWSER" = firefox ]; then
  # The snap version of Firefox can only write inside its own folder.
  [ -x /snap/bin/firefox ] && PROFILE="$HOME/snap/firefox/common/trolley-screen"
  mkdir -p "$PROFILE"
  cat > "$PROFILE/user.js" <<'JS'
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.translations.enable", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.startup.max_resumed_crashes", -1);
user_pref("termsofuse.bypassNotification", true);
user_pref("apz.allow_zooming", false);
user_pref("full-screen-api.warning.timeout", 0);
JS
  export MOZ_USE_XINPUT2=1          # touch input on X11
  ARGS=(--no-remote --profile "$PROFILE")
  FULL=(--kiosk)
else
  [ -d "$HOME/snap/chromium" ] || [ -x /snap/bin/chromium ] && PROFILE="$HOME/snap/chromium/common/trolley-screen"
  mkdir -p "$PROFILE"
  FULL=(--kiosk --start-fullscreen)
  ARGS=(--no-first-run --noerrdialogs --disable-session-crashed-bubble
    --disable-pinch --overscroll-history-navigation=0 --password-store=basic --ozone-platform-hint=auto
    --user-data-dir="$PROFILE")
fi

# A browser crash restarts it; closing it on purpose (Alt+F4) ends the kiosk.
while true; do
  SWITCH=
  MODE=$(cat "$TROLLEY_KIOSK_FILE")
  [ "$MODE" = close ] && break
  if [ "$MODE" = window ]; then
    "$BROWSER" "${ARGS[@]}" "http://localhost:$PORT/" 9>&- &
  else
    "$BROWSER" "${ARGS[@]}" "${FULL[@]}" "http://localhost:$PORT/" 9>&- &
  fi
  PID=$!
  wait "$PID"; CODE=$?
  if [ -n "$SWITCH" ]; then stop_browser; continue; fi
  PID=
  [ "$CODE" = 0 ] && break
  sleep 2
done
