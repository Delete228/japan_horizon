# Debugging with MCP

![The agent control badge in the game client](agent-control.png)

`jh-mcp` runs on a computer and accepts commands over [MCP stdio](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports). In headless mode, it runs the physics steps itself. When connected to the game, it forwards requests over a local connection. The network thread waits for the reply while the game thread processes one command before each frame.

## Choosing a test profile

Client 0.1.13 starts with the B600. To use that profile in headless mode, run `jh-mcp --headless --b600`, `python3 scripts/mcp-smoke.py --b600` or `python3 scripts/drift-check.py --b600`. Without the flag, these checks still use the rear-wheel drive coupe. A live connection uses the car already loaded in the client. The `setup` field in `vehicle_state` shows the base profile, mass, share of drive torque at the front axle, wheelbase and redline. `vehicle_tune` changes only diagnostic multipliers and driving assists. See the [handling model](HANDLING.md) for details.

Set the `base` field of `vehicle_select` to `b600`, `supercar`, `suv` or `drift`, for example `{"base":"b600"}`. In a live client, call `agent_claim` first. Switching cars clears the agent’s inputs and preserves the distance along the figure eight or the world position and heading in the district. It stops the car and resets lap progress and tuning. A snapshot taken before the switch keeps the previous profile for `simulation_restore`. To test on a single-screen device, compare `screenshot` with the HUD on Mac. On Thor, the command captures only the main screen. The system detects the second display separately.

In `vehicle_state`, `road` is `circuit` on the figure eight and the road segment ID in the district. In the district, use `position` and `yaw`. The `distance` field shows the point where you leave the skidpad, and `track_length` remains the lap length. The autopilot is designed for the figure eight. To test the mile, select `supercar`, call `vehicle_travel` with `{"road":"mile"}` and apply full throttle for 1,800 steps, then another 836. Check that the car crosses x = −1,919 m without hitting anything. After the finish, brake until the car stops. Holding the brake longer engages R.

In a courtyard, `road` identifies the nearest street. The `off_road` field tells you whether the car’s centre has left the road surface in the district. The second coordinate in `position` is elevation in metres. The `loose` array holds gravel fractions from 0 to 1 under the wheels in FL, FR, RL, RR order. `vehicle.forward_accel` reflects longitudinal forces before adding the component of gravity along the slope. To measure speed changes on a slope, compare `speed` values a known number of steps apart.

To test a courtyard, choose the B600 and start on `electric` at 21 m/s. Apply `steer=-1` and `gas=0.3` for 180 steps. One bollard should be down (`posts_down=1`), the car’s centre should be beyond the road edge and `contacts=0`. Save a snapshot. Another 90 steps with the same inputs should bring the car into contact with a building. Restoring the snapshot also restores the bollards’ state. A fresh drive sets them upright again.

In the `drift-check.py` report, compare the change in direction of travel (`course deg`) with the body’s yaw rate (`yaw deg/s`) and sideslip angle (`slip deg`). Positive values indicate a right turn. The test uses half and full stick travel at 35% throttle at 60, 90 and 130 km/h. Samples at 0.3 and 0.6 s come from one continuous manoeuvre. Two more runs compare applying the handbrake for 0.2 and 0.7 s, followed by countersteering. Hitting a wall or stopping on the skidpad invalidates the measurement.

## Quick start without a device

```sh
cargo build --locked -p jh-mcp
target/debug/jh-mcp --headless <<'MCP'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"benchmark","arguments":{"test":"lap"}}}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"simulation_sequence","arguments":{"segments":[{"ticks":240,"gas":1},{"ticks":60,"brake":0.5}]}}}
MCP
```

To connect an agent, add an MCP server to its local configuration. Set the command to the absolute path to `target/debug/jh-mcp` and pass `--headless` as an argument. On Windows, the executable has an `.exe` extension. This sample TOML block for Codex uses a placeholder path.

```toml
[mcp_servers.japan_horizon_physics]
command = "/path/to/japan_horizon/target/debug/jh-mcp"
args = ["--headless"]
```

The process keeps one session open until stdin closes. Each new process starts a clean session. The `tools/list` request returns [tool descriptions](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) and argument schemas. The response contains JSON in `result.content[0].text` and sets `isError` if execution fails.

## Connecting to the game

The standard client ships without a server. For local debugging, generate a separate random token and rebuild the client with the `debug-api` feature enabled. The following commands assume macOS with the dependencies from the [README](../README.md).

```sh
export JH_DEBUG_TOKEN="$(openssl rand -hex 24)"
cargo build --locked -p jh-mcp
cargo run --locked -p client --bin japan-horizon --features debug-api &
target/debug/jh-mcp
```

For Android, use the same terminal with the environment variable set. During testing, the debug build replaces the regular build with the same signature. Only the debug manifest requests the `INTERNET` permission for the local socket.

```sh
JH_DEBUG=1 ./scripts/android.sh
adb install -r dist/japan-horizon-0.1.13-universal-debug.apk
adb shell am start -W -n org.japanhorizon.engine/.DriveActivity
adb forward --no-rebind tcp:37422 tcp:37421
target/debug/jh-mcp --port 37422
```

To connect an agent, use `args = []` on desktop or `args = ["--port", "37422"]` with ADB forwarding. The MCP process must receive **the same** `JH_DEBUG_TOKEN` in its environment. In the [Codex configuration](https://developers.openai.com/codex/mcp/), you can add `env_vars = ["JH_DEBUG_TOKEN"]` to the server block and start Codex with this variable set.

The game needs to keep rendering frames. When the app is in the background and frames stop, requests time out after three seconds. Use `simulation_pause` to pause physics while keeping the window active. Keep the game visible for the following commands. Call `agent_claim` and verify the yellow **AI AGENT IN CONTROL** badge before changing the session. Always call `agent_release`, even if a command fails.

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"agent_claim"}}
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"camera_set","arguments":{"mode":2,"overlay":true}}}
{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"screenshot"}}
{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"agent_release"}}
```

The server listens only on `127.0.0.1:37421`. Use it on a trusted device. The token consists of 32–128 hexadecimal characters. The build embeds it in the debug binary and the client sends it locally without encryption. Never publish these builds or store the token in the repository. After releasing control, check that the badge has disappeared, close the MCP client, remove your own port forward with `adb forward --remove tcp:37422` and run `unset JH_DEBUG_TOKEN`. Wait until the player finishes driving before installing the standard APK. Updating the app interrupts the game.

## Tools

The units are metres, seconds, radians and newtons. Speed is in m/s and is negative in reverse. The `skidpad_distance` field in `vehicle_state` gives the distance along the track to the centre of the wide skidpad. Wheel order is front left, front right, rear left, rear right. One step lasts 1/120 s.

| Tool | Action |
|---|---|
| `vehicle_state` | Read coordinates, position on the track, speed, gear, wheel loads and slip. A live client also provides FPS and average frame time |
| `vehicle_reset` | Return to the start and keep the settings |
| `vehicle_teleport` | Start at `distance` along the figure eight. Optionally set `speed` from 0 to 70 m/s |
| `vehicle_travel` | Set `road` to `mile`, `electric`, `oldtown`, `gravel`, `rural` or `hill` to move to that road. Optionally set `speed` from 0 to 70 m/s. Claim control first in a live client |
| `vehicle_tune` | Set the `grip`, `power` and `steer_gain` multipliers from 0.5 to 1.5 and the `abs`, `tcs`, `stability` and `smooth_steering` flags (`true` enables steering mode B) |
| `simulation_snapshot`, `simulation_restore` | Save one snapshot of physics and settings in memory, or restore it and pause. The snapshot excludes the camera and external commands |
| `simulation_step` | Run `ticks` steps with the specified inputs and pause |
| `simulation_sequence` | Run a `segments` array of 1–64 step commands. Return state after each segment and full telemetry at the end |

The `gas`, `brake` and `handbrake` axes range from 0 to 1. The `steer` axis ranges from −1 to +1, with positive values steering right. Omitted axes default to zero. For autopilot, set `autopilot_mps` from 1 to 23 instead of specifying axes. The total limit per request is 2,400 steps in the live client and 43,200 in headless mode. Long batches in the live client temporarily occupy the simulation thread.

### Live client only

In `vehicle_state`, the `display` block reports average `fps` and `frame_ms`. For the last frame it also reports draw calls (`draws`), triangle count (`triangles`), physics time (`physics_ms`) and rendering time (`render_ms`). Times are measured on the CPU in milliseconds. The `render_ms` value may include waiting for vertical sync or reading a frame back for capture. Measuring time spent on the GPU itself requires separate counters.

The HUD and MCP receive two more values once a second. `display.physics_hz` divides the number of steps actually executed by the elapsed wall time over the measurement interval. `display.step_ms` divides the total time spent in `Simulation::tick` by the number of steps and returns `null` when there are no steps. While paused, wait for one full interval without steps. Expect about 60 Hz at 0.5× simulation speed and about 120 Hz at normal speed. Manual `simulation_step` and `simulation_sequence` commands run outside the game loop and do not contribute to the count. Taking a screenshot may briefly lower the rate.

In `vehicle.wheels`, `steer_rad` gives the wheel’s steering angle, positive to the right, and `angle_rad` gives its rotation about the hub axis. Both are in radians. When the handbrake locks a rear wheel, its rotation angle stays fixed even if the car slides.

After the debug server starts successfully, the agent gets control for 15 seconds from the first frame. The game ignores driver input while the yellow **AI AGENT IN CONTROL** badge is visible. Pausing physics leaves the timer running. When the game loses focus, the lease expires or the agent calls `agent_release`, the game hands control back to the driver, unpauses, restores 1× speed and returns to the standard camera without debug lines. The car’s position and physics settings stay intact.

- `agent_claim` takes control for 15 seconds, even when the car is stationary. Every successful state change renews the lease. Repeat `agent_claim` before the deadline during longer pauses. `agent_status` returns `agent_active` and `lease_ms`. Reading state or capturing a frame leaves the deadline unchanged. Connections share the same token. Simultaneous control by multiple clients is unsupported.
- `agent_release` ends the control session. Call it in the cleanup path of every scenario, including on failure.

- `simulation_pause` and `simulation_resume` pause and resume physics. `simulation_speed` accepts a `factor` from 0.1 to 4.
- `menu_button` accepts `start`, `back`, `up`, `down`, `left`, `right` or `accept` in `button`. After calling `agent_claim` and verifying the badge, send `start` while driving. The next `vehicle_state` reports the applied settings in `menu`, the selected `row` (0–4 or `null`), reset confirmation, whether the lower panel is present and whether the game is paused. Compare `ticks`, position and speed before and after changing settings in the menu. Driving commands are blocked while the menu is open. `agent_release` closes the test menu and restores the player’s settings. The agent cannot change a menu the player opened.
- `vehicle_control` resumes driving with the specified axes for `ticks` steps, up to 2,400 within the control lease. `vehicle_release` zeroes the agent’s inputs for the rest of the session.
- `camera_set` selects a view by number. Use 0 for chase, 1 for hood, 2 for overhead, 3 for far chase, 4 for a custom viewpoint and 5 for bumper. Mode 4 requires `eye` and `target` arrays of three XYZ coordinates each, with Y pointing up. The `overlay` flag shows the car outline, path and wheel forces.
- In modes 0, 1, 3 and 5, set `yaw_deg` from −180 to 180 (positive right) and `pitch_deg` from −12 to 18 (positive down). Omitted angles default to zero. `agent_release` restores the player’s view.
- Check the next frame with `vehicle_state`. The `display.last_camera` and `display.last_look_rad` fields show the applied view and angles in radians. `audio.active` indicates an open audio stream, even when muted on pause. `audio.skid` gives the requested tyre squeal intensity from 0 to 1. Neither field measures speaker volume.
- `screenshot` returns the next game frame as a Base64-encoded PNG in `result.content[0].data` if the device supports capture. The PNG size limit is 16 MiB and capture times out after 8 seconds.

### Headless only

`benchmark` takes a scenario name in the `test` argument. Each scenario runs on a copy of the simulation with the current settings and returns the duration, horizontal distance travelled, peak loads and final state. The `completed` field indicates whether the goal was reached or the scenario ran to completion. Check `end.contacts` for the number of barrier contacts.

| Scenario | Test |
|---|---|
| `acceleration`, `braking` | Accelerate to 100 km/h and brake from 100 km/h on the lower straight |
| `lane_change` | Change lanes with a prescribed steering waveform and return to the original path |
| `arc` | Follow a constant-radius bend |
| `slide` | Apply the handbrake briefly on the wide skidpad and countersteer |
| `bridge` | Drive up and down the bridge |
| `lap` | Complete one lap on autopilot at a target speed of 18 m/s |

Use these runs to compare versions and settings. The bridge section tests changes in slope. The test does not yet include a separate strip of bumps.

### Comparing power oversteer and handbrake slides

Run `python3 scripts/drift-check.py` after building `jh-mcp`. To compare with an older version, pass its binary via `--binary`. The test runs in a separate headless process. First it measures coasting from 60 km/h on the lower straight until speed drops below 0.05 m/s or the car reaches the end of the 240 m test section. It then tests steering at rest and mirrored manoeuvres on the skidpad. The report lists wheelspin separately for the rear wheel with the most slip and the load-weighted rear pair. In the skidpad comparison, each row marked `>` shows one second of driving from the same snapshot taken at handbrake release.

The test ends with five eight-second runs holding throttle and steering against a barrier. In 0.1.3, the `contacts` counter records an impact at a closing speed above 0.5 m/s. It can count another impact once every contact point has moved more than 8 cm away from the barrier along the road’s lateral axis. When comparing versions, also look at the motion of the body itself. `peak` shows the highest absolute yaw rate since the first impact. `reversals` counts sign changes in successive yaw rate increments after the first 0.5 s of contact. The test samples at 60 Hz and both adjacent increments must exceed 0.5°/s in magnitude. This count helps detect repeated jolts. Assess the severity of the first impact and camera comfort separately.

For both experiments in `--headless` mode, call `vehicle_teleport` with a speed of 17 m/s and a distance 12 m short of `skidpad_distance`. Then call `simulation_step` for each segment. The angle in degrees between the car’s longitudinal axis and the direction of travel is `atan2(vehicle.side_speed, speed) × 180 / π`. Compare runs with no barrier contact.

1. Hold steering at 0.4 and throttle at 0.1 for 60 steps. Keep the same steering and apply full throttle for 180 steps. Release both axes for 120 steps. Run `cargo test -p simulation full_throttle_mid_corner` to check 56 combinations of speed and steering on a flat surface without barriers.
2. Teleport the car back to the starting point. Set steering to 0.45 and the handbrake to 1 for 66 steps. Release the handbrake and countersteer. The test `cargo test -p simulation deliberate_slide` recalculates countersteering every five steps and checks that grip returns in both directions.

## Checking the protocol

After building `jh-mcp`, run `python3 scripts/mcp-smoke.py` for all seven scenarios. On a connected Android device, `python3 scripts/mcp-smoke.py --live --port 37422 --capture dist/test.png` takes control, **replaces** the saved snapshot, runs 120 steps, requests an overhead image, restores the physics state and releases control. Specify a new PNG filename or omit `--capture`. For the desktop client, use port 37421.
