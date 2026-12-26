# Trolley screen

Fullscreen touch UI for an autonomous shopping trolley with a 10-inch display.
It runs on plain Python 3 (no pip packages) and Chromium, works offline, and comes with a simulated robot.

## Install on any Ubuntu machine

```bash
git clone <your repository URL> smart-trolley
cd smart-trolley
./install.sh
./run.sh
```

- `./install.sh --autostart` also opens the screen at login and turns off screen blanking and locking.
- `./run.sh --server` starts it without a browser; open <http://localhost:8090>.
- Alt+F4 closes the kiosk.
- `python3 -m unittest` runs the tests.

## Flow

Welcome → Manual or Autonomous
- **Manual**: push it like a normal trolley.
- **Autonomous → Follow**: stand still to be scanned → following, with a stop button.
- **Autonomous → Guide**: new shopper builds a list, or existing shopper scans a QR code → route → live map.

Then: keep using (back to Manual or Autonomous), or done → empty the trolley → it drives to its nest.
Ads change with the section the trolley is in while it follows, guides or drives home.

## Make it yours

| File | What it holds |
|---|---|
| `config/config.json` | Defaults: brand, robot type, speeds, mobile app API |
| `config/local.json` | Changes for one machine only (not in git), merged over the defaults |
| `config/store.json` | Floor plan in metres: shelves, sections, stops, nest, checkout |
| `config/products.json` | Items, prices, extra search words |
| `config/ads.json`, `ui/ads/` | Ads per section and their images (SVG, PNG, JPG) |
| `config/shoppers.json` | Demo lists used until a mobile API is set |

The store, prices, brands and ads are all invented samples.

## Connect the real robot (ROS 2)

Put this in `config/local.json`:

```json
{"robot": "ros", "ros": {"store_origin": {"x": 0.0, "y": 20.0, "yaw": 0.0}}}
```

`store_origin` is where the **top-left corner** of the floor plan sits in your ROS map, and `yaw` is the
direction of the plan's x axis. `run.sh` sources `/opt/ros/*`; set `TROLLEY_WS` to source your own workspace.

| Direction | Name | Type | Meaning |
|---|---|---|---|
| out | `/trolley/mode` | `std_msgs/String` | `idle`, `manual`, `scan`, `follow`, `guide`, `return` (latched) |
| in | `/trolley/target_status` | `std_msgs/String` | `{"state": "scanning\|locked\|lost", "progress": 0.6, "distance": 1.1}` |
| in | `/trolley/qr_code` | `std_msgs/String` | Optional: code read by a robot camera |
| in | `/battery_state` | `sensor_msgs/BatteryState` | Optional |
| TF | `map` → `base_link` | | Position, used for the map and to sense the section |
| action | `navigate_to_pose` | `nav2_msgs/NavigateToPose` | Guide and return drives |

Your side has to provide:
- a person tracker that locks one person on `scan`, drives after them on `follow`, and **stops on any other mode**;
- a base driver that lets the wheels turn freely on `manual`.

Try the wiring without hardware, in a second sourced terminal: `python3 tools/fake_ros_robot.py`.

## Connect the mobile app

The app's QR code holds `trolley:<code>`. Set the address in `config/local.json`:

```json
{"mobile_api": {"url": "https://api.example.com/lists/{code}"}}
```

The reply must look like `{"name": "Aina", "items": [{"name": "Fresh milk", "qty": 2}]}`. Items are matched
to `products.json` by `id` or name. A secret token goes in `config/secrets.env` as `TROLLEY_API_TOKEN=...`
and is sent as a Bearer token. Until then, <http://localhost:8090/phone> shows demo QR codes.

## Safety

The on-screen stop is not an emergency stop. Fit a hardware E-stop that cuts motor power. If the screen
disconnects while the trolley is moving, the server stops it after 5 seconds, but this depends on the software running.

## Licences of bundled files

Rubik font (OFL, `ui/fonts/OFL.txt`), jsQR (Apache 2.0, `ui/vendor/jsQR-LICENSE`), qrcode-generator (MIT, header in the file).
