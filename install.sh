#!/usr/bin/env bash
# Set up the trolley screen on an Ubuntu machine. Safe to run again.
#   ./install.sh               install what is missing
#   ./install.sh --icon        also put an icon on the desktop that opens the screen
#   ./install.sh --camera      also set up the RealSense person lock and turn it on
#   ./install.sh --autostart   also open the screen at login and turn off screen blanking
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if ! command -v python3 >/dev/null; then
  sudo apt-get update && sudo apt-get install -y python3
fi
if ! command -v chromium >/dev/null && ! command -v chromium-browser >/dev/null && ! command -v google-chrome >/dev/null && ! command -v firefox >/dev/null; then
  sudo apt-get update
  sudo apt-get install -y chromium-browser || sudo apt-get install -y chromium
fi

[ -f config/local.json ] || echo '{}' > config/local.json

if [ "${1:-}" = --icon ]; then
  DESK=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
  mkdir -p "$DESK"
  cat > "$DESK/trolley-screen.desktop" <<D
[Desktop Entry]
Type=Application
Name=RetroBot Trolley
Comment=Open the trolley screen
Exec="$PWD/run.sh"
Icon=$PWD/ui/icon.svg
Terminal=false
D
  chmod +x "$DESK/trolley-screen.desktop"
  # Ubuntu only opens desktop icons that are marked as trusted ("Allow Launching").
  gio set "$DESK/trolley-screen.desktop" metadata::trusted true 2>/dev/null ||
    echo "Right-click the new icon and choose Allow Launching."
fi

if [ "${1:-}" = --camera ]; then
  [ -x .venv/bin/pip ] || python3 -m venv .venv || { echo "First run: sudo apt-get install python3-venv"; exit 1; }
  .venv/bin/pip install -q -r requirements-camera.txt
  python3 -c 'import json
f = "config/local.json"
c = json.load(open(f))
c.setdefault("vision", {})["enabled"] = True
json.dump(c, open(f, "w"), indent=2)'
fi

if [ "${1:-}" = --autostart ]; then
  mkdir -p ~/.config/autostart
  cat > ~/.config/autostart/trolley-screen.desktop <<D
[Desktop Entry]
Type=Application
Name=Trolley screen
Exec="$PWD/run.sh"
X-GNOME-Autostart-enabled=true
D
  if command -v gsettings >/dev/null; then
    gsettings set org.gnome.desktop.session idle-delay 0 || true
    gsettings set org.gnome.desktop.screensaver lock-enabled false || true
  fi
  echo "The screen will open at login. Turn on automatic login in Settings > Users."
fi
echo "Done. Start it with ./run.sh"
