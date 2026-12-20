# How to record a test drive in Forza Horizon 6

## Play on Windows and record on a Mac

Forza can send telemetry straight to your Mac when both computers are on the same trusted home network. You only need to configure the game once on the gaming PC. If the Mac’s address changes, update it in Forza.

1. On the Mac, find the address of the active network interface. For example, if Wi-Fi uses `en0`, run `ipconfig getifaddr en0`. Start the receiver from the project root, replacing the example address with yours.

   ```sh
   cargo run --locked -p jh-drive-log -- --bind 192.168.1.20 --seconds 600
   ```

2. On the PC, open Settings → HUD and Gameplay and enable Data Out. Enter the same Mac IP address and UDP port `49000`. Start driving. The receiver window will show the path to the CSV file. Press Enter on the Mac to stop recording.
3. After the drive, disable Data Out or restore your previous settings. If the receiver gets no data, check the address, the app’s permission to accept incoming connections and connectivity between the devices. Guest networks may isolate clients. There’s no need to open a port on the router.

With `--bind`, the receiver waits up to 10 minutes for the first packet. The `--seconds` option sets the recording duration from the start of the drive. It accepts 1 to 900 seconds and defaults to 120. The example above records up to 10 minutes. The receiver updates the CSV roughly every half second and stops recording at 450,000 rows.

In `--bind` mode, the receiver listens on the specified private IPv4 address. The first matching packet sets the sender’s IP address for the rest of the recording. This use of UDP provides no source authentication. Only use this mode on a trusted network.

## Play and record on the same Windows PC

1. Extract the ZIP file to a folder you can write to. Run `jh-drive-log.exe` on the same PC as the game. Leave the window open.
2. Open Settings → HUD and Gameplay and enable Data Out. Enter IP address `127.0.0.1` and port `49000`. If you used another telemetry app, note the previous settings so you can restore them after the drive.
3. Start driving within five minutes. The app records for up to two minutes from the first matching packet, including pauses. To stop early, switch to the app window and press Enter. Wait for the message showing the file name before closing the window.
4. Keep the `jh-drive-*.csv` file from the indicated folder with the car’s name, any changes from stock and the assists you had enabled. Note when the car felt particularly good. After the drive, you can disable Data Out or restore your previous settings.

## Record a path for handling comparisons

Add `--trajectory` to include the car’s path in the game world. This uses the standard Data Out packets and requires no game modification. For example, on a Mac with the example address above, run

```sh
cargo run --locked -p jh-drive-log -- --bind 192.168.1.20 --seconds 600 --trajectory
```

On the Windows PC, run `jh-drive-log.exe --trajectory` to record on loopback. Keep the resulting CSV private. The default and `--dynamics` formats both omit coordinates and car model IDs.

`--trajectory` includes `--dynamics` and appends these fields in order. Wheel groups follow front left, front right, rear left and rear right.

| Fields | Meaning |
|---|---|
| `position_x_m`, `position_y_m`, `position_z_m` | Game world coordinates in meters |
| `yaw_rad`, `pitch_rad`, `roll_rad` | Orientation in radians |
| `car_ordinal`, `smash_dv_mps` | Car make/model ID and speed lost to a smashable object in m/s. Other collisions can go unmarked. |
| `received_ms` | Elapsed milliseconds since the receiver accepted its first packet, measured on its monotonic clock |
| `suspension_*_m`, `combined_slip_*` | Suspension travel in meters and normalized combined tire slip at each wheel |
| `boost_psi`, `clutch` | Boost above atmospheric pressure in psi and clutch input from 0 to 255 |
| `puddle_*`, `rumble_strip_*` | One flag per wheel, 1 on the feature and 0 elsewhere |

Use `t_ms` from the game for [headless replay and comparison plots](../physics-lab/README.md). Rows are written in arrival order. Compare `received_ms` to `t_ms` to spot gaps or delayed packets. Check for pauses, rewinds, car changes, collisions and position jumps before comparing a run. Keep one clean approach per maneuver. A straight approach followed by a gentle right turn helps verify the coordinate axes. The path shows where the car went. The road centerline, bank and surface still need a separate check.

## What to drive

Choose a familiar, lightweight rear-wheel-drive car, preferably with stock tires and engine. Keep your usual control settings. On a flat, dry road with no traffic, try three maneuvers in one recording.

- On a straight, reach 60 km/h and release all controls for about ten seconds.
- In a long bend, hold the stick steady and gradually add throttle until the rear starts to slide. Try to catch the slide with steering and throttle.
- Repeat the corner, briefly applying and releasing the handbrake.

## What the receiver records

By default the receiver listens only on `127.0.0.1:49000`. It sends nothing in either mode. It creates a CSV file in the current folder after the first matching packet. Each row includes elapsed time in milliseconds, speed and velocity components in m/s, engine RPM, accelerations in m/s², yaw rate in rad/s, normalized rear tire slip, throttle, brake and handbrake (0…255), gear and steering (−127…127). The receiver skips coordinates and identifiers.

To compare car setups, add `--dynamics` to the command. The receiver appends the car’s performance index, drivetrain type (0 for front-wheel drive, 1 for rear-wheel drive, 2 for all-wheel drive), maximum engine RPM, current power in watts and torque in N·m, front tire longitudinal slip, wheel speeds in rad/s and normalized slip angles to each row. Wheel order is front left, front right, rear left, rear right. Peak power during the drive may fall below the rated figure. Different cars and setups can share a performance index.

Packet frequency depends on the game’s frame rate. Use the timestamps in the CSV for comparisons. The slip scale is specific to Forza. For Japan Horizon, it’s more useful to compare when the tires break traction and how long they take to regain grip. The steering value in the file is a control input. You can’t derive the front wheel angle directly from it.

[Forza Support’s Data Out documentation](https://support.forza.net/hc/en-us/articles/51744149102611-Forza-Horizon-6-Data-Out-Documentation)

## Building from source

From the Japan Horizon project root, run `cargo build --release --locked -p jh-drive-log`. You can also compile the standalone `main.rs` from the archive with `rustc --edition 2024 -O main.rs -o jh-drive-log.exe` using Rust 1.88 or later. For a short recording, run `jh-drive-log.exe --seconds 30`.
