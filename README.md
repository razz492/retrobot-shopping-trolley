# Trolley screen

Fullscreen touch UI for an autonomous shopping trolley with a 10-inch display.
It runs on plain Python 3 (no pip packages) and Chromium (or Firefox), works offline, and comes with a simulated robot.

## Install on any Ubuntu machine

```bash
git clone <your repository URL> smart-trolley
cd smart-trolley
./install.sh
./run.sh
```

- `./install.sh --autostart` also opens the screen at login and turns off screen blanking and locking.
- `./install.sh --icon` puts a **RetroBot Trolley** icon on the desktop that opens the screen.
- `./run.sh --server` starts it without a browser; open <http://localhost:8090>.
- Alt+F4 closes the kiosk. Without a keyboard, tap the gear on the welcome screen and enter the developer PIN to
  leave full screen or close it. The PIN is `1234`; set your own with `"dev_pin": "..."` in `config/local.json`.
- **Sensor test** in the same menu shows the lidar and camera live. To add it on a robot with a YDLidar and a RealSense
  camera, set `"sensor_test": "tools/sensor-view/run.sh"` in `config/local.json`.
- `python3 -m unittest` runs the tests.

## Flow

Welcome → Manual or Autonomous
- **Manual**: push it like a normal trolley.
- **Autonomous → Follow**: stand still to be scanned → following, with a stop button.
- **Autonomous → Guide**: new shopper builds a list, or existing shopper scans the trolley's QR code with their phone → route → live map.

Then: keep using (back to Manual or Autonomous), or done → empty the trolley → it finds its position → it drives to its nest.
Ads change with the section the trolley is in while it follows, guides or drives home. When it stops during a guide,
a big promo for that section pops out over the map for 12 seconds. The stop button always stays visible.

When following, the trolley drives **in reverse**, handle side first, so the person sensor must face the handle side.

## No-go areas (such as the parking lot)

Shoppers may take the trolley anywhere except the `restricted` areas in `config/store.json`. Within `warn_distance` metres of
one, the screen and a sound ask them to turn back. Inside it, the wheels lock and the screen asks them to take their items.
After they confirm, the trolley finds its own position and drives home. If it can't find itself, it stays put.

Ways to show it:
- **On a laptop:** choose Manual (or Follow), then tap **Demo: walk to the parking lot** in the top bar. Tap **Demo: turn back**
  in time and the warning clears. The button only exists with the simulated robot.
- **In a room with the real robot:** put tape on the floor and set that rectangle as the `restricted` zone in `store.json`.
  Push the trolley over the tape.
- **Without a map position:** `ros2 topic pub --once /trolley/boundary std_msgs/msg/Bool "{data: true}"` acts like a floor
  sensor. Send `false` afterwards.

On the real trolley, holding the wheels against a push needs brakes. Use ones that also hold without power, and slow down
before locking. Put the line well before the traffic lane, so that nobody is left standing among cars. Indoor maps are
often poor outdoors, so back up the map line with a floor sensor, such as magnetic tape across the exit.

## Make it yours

| File | What it holds |
|---|---|
| `config/config.json` | Defaults: brand, robot type, speeds, mobile app API |
| `config/local.json` | Changes for one machine only (not in git), merged over the defaults |
| `config/store.json` | Floor plan in metres: shelves, sections, stops, nest, checkout |
| `config/products.json` | Items, prices, extra search words |
| `config/ads.json`, `ui/ads/` | Ads per section and their images (SVG, PNG, JPG); `"big": true` marks pop-out promos |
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
| out | `/trolley/mode` | `std_msgs/String` | `idle`, `manual`, `scan`, `follow`, `guide`, `return`, `lock`, `locate` (latched) |
| in | `/trolley/target_status` | `std_msgs/String` | `{"state": "scanning\|locked\|lost", "progress": 0.6, "distance": 1.1}` |
| in | `/trolley/boundary` | `std_msgs/Bool` | Optional floor sensor: `true` where a no-go area starts |
| in | `/battery_state` | `sensor_msgs/BatteryState` | Optional |
| TF | `map` → `base_link` | | Position, used for the map and to sense the section |
| action | `navigate_to_pose` | `nav2_msgs/NavigateToPose` | Guide and return drives |

Your side has to provide:
- a person tracker that locks one person on `scan`, drives after them on `follow` (in reverse, handle side first), and **stops on any other mode**;
- a base driver that lets the wheels turn freely on `manual` and brakes them on `lock`;
- on `locate`, localisation refreshed while standing still (for example, a new scan match).

Try the wiring without hardware, in a second sourced terminal: `python3 tools/fake_ros_robot.py`.

## Connect the mobile app

It works like linking WhatsApp Web: the trolley shows a one-time QR code, the shopper scans it in your app, and the app
sends the list. The code changes every 90 seconds (`pair_seconds`) and dies once used. Set the addresses in `config/local.json`:

```json
{"mobile_api": {"open_url": "https://app.example.com/link?t={token}",
                "poll_url": "https://api.example.com/trolley-links/{token}"}}
```

1. The QR code holds `open_url`. Your app opens it, signs the shopper in and sends the token with their list to your server.
2. The trolley asks `poll_url` every 1.5 seconds. Your server answers 404 until the code is scanned, then
   `{"status": "scanned"}`, then `{"status": "linked", "name": "Aina", "items": [{"name": "Fresh milk", "qty": 2}]}`.

Items are matched to `products.json` by `id` or name. A secret for your server goes in `config/secrets.env` as
`TROLLEY_API_TOKEN=...` and is sent as a Bearer token.

Until `poll_url` is set, the QR code opens a demo page served by the trolley on port 8091. The phone must be on the same
network. That port only serves the demo page and accepts a list with the current code; it cannot drive the trolley. If the
trolley's address is detected wrongly, set `{"phone_demo": {"public_host": "192.168.1.50"}}`.

## Safety

The on-screen stop is not an emergency stop. Fit a hardware E-stop that cuts motor power. If the screen
disconnects while the trolley is moving, the server stops it after 5 seconds, but this depends on the software running.

## Licences of bundled files

Rubik font (OFL, `ui/fonts/OFL.txt`), qrcode-generator (MIT, header in the file).

## Following one person (RealSense camera)

```bash
./install.sh --camera
```

This sets up the camera software in `.venv` and turns on `vision` in `config/local.json`. After **Follow me**, the
trolley looks for one person standing 1 to 2 metres in front of the camera, learns their clothes and shape (standing still,
then turning around slowly, about 6 seconds in all), and locks on to them. No face recognition, and no pictures are saved or sent anywhere.

- Other people are ignored. When it isn't sure, it stands still instead of picking someone else.
- Out of sight: it waits. The same person can step back in within 3 seconds; after that they scan again.
- People dressed alike are the hard case. Test with your own staff uniforms.
- It does not drive the wheels itself. With `"robot": "ros"` it tells your follow node when to go by publishing `follow` or
  `idle` on `/trolley/mode`. The person's position is at `http://127.0.0.1:8092/status`: `x` metres ahead of the camera, `y` metres to its left.
- To find out why a lock fails, set `vision.log` to a file name in `config/local.json`: it records positions and
  look-alike numbers (no pictures) of the last run. Turn it off again afterwards.
- Only one program can use the camera at a time, so stop the ROS camera driver first.

The rules and their limits are at the top of `trolley/vision/lock.py`.
