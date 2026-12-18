# Japan Horizon

**[Download the game](https://github.com/Delete228/japan_horizon/releases/latest)** · [All releases](https://github.com/Delete228/japan_horizon/releases) · [Builds and checks](https://github.com/Delete228/japan_horizon/actions/workflows/release.yml)

Japan Horizon is a driving sandbox built with Rust and wgpu. Pick one of four cars and head from the figure-eight practice track into a Japanese neighbourhood. On the outskirts, asphalt gives way to gravel and the road past the rice fields winds up into the mountains. The game runs offline. The current district is fictional. We plan to recreate real roads in Japan at 1:1 scale and let you race on your favourite routes.

| Platform | Release file | How to play |
| --- | --- | --- |
| Android 8+, Vulkan 1.1 | `universal.apk` | Install the APK. It supports four architectures. On AYN Thor, the second screen shows the navigation map |
| macOS, Apple Silicon | `macos-arm64.zip` | Unzip and open Japan Horizon.app. The app is signed locally without Apple notarisation |
| Windows x64 | `windows-x64.zip` | Unzip and run `japan-horizon.exe`. The executable has no publisher signature |
| Linux x64 | `linux-x64.tar.gz` | Extract the archive and run `./japan-horizon`. This build targets Ubuntu 24.04 with Vulkan |

![The Electric shopping district in Japan Horizon 0.1.12](docs/electric.png)

**Graphics in 0.1.12** · [Art Workshop and artist guide](ART_GUIDE.md) · [Source assets](art/) · [Design agent brief and texture budget](art/AGENTS.md)

[Art direction](ART_DIRECTION.md) · [Research](docs/art/RESEARCH.md) · [Decision log](docs/art/DECISIONS.md)

The game now has shared materials, facades for three districts and interchangeable car bodies. The image above shows a frame from the game renderer with the interface hidden. [Old Town](docs/old-town.png) · [Starting out on Thor in 0.1](docs/figure-eight.png)

**0.1 · First lap.** The 1.22 km figure-eight practice track has two distinct bends, a 7.5 m high bridge and a wide skidpad for drifting. The track is fictional. Code generates the road, the scenery and the lightweight coupe. Each lap takes you over the crossing first, then under it. [Track from above in 0.1.13](docs/circuit.png) · [Wheel diagnostics under the bridge in 0.1.13](docs/bridge-debug.png)

[Concept](CONCEPT.md) · [Architecture](ARCHITECTURE.md) · [Roadmap](PLAN.md) · [Contribution guidelines](AGENTS.md) · [MCP and automated tests](docs/DEBUG.md)

## How to drive

**Pause and settings in 0.1.13.** Press Start or Esc, or tap the top left corner on Android. On AYN Thor, the top screen freezes with a pause icon and the menu replaces the map on the bottom screen. On a single screen, the **PAUSED** menu opens over the game.

Use ↑ / ↓ on the D-pad to select a row and ← / → to change the value. Press A or Enter to confirm, or tap a row. Press Start or choose **RESUME** to keep driving. B or Esc cancels the **CONFIRM RESET** prompt if it’s open. Otherwise it closes the menu. If you were holding a pedal or the handbrake, release it before pressing it again.

Compare settings from the same camera angle while paused. **ANTI-ALIASING** (off or MSAA 4×) smooths jagged edges on buildings and road markings. **ANISOTROPY** (off, 2× or 4×) controls texture detail at an angle. Both are off on first launch. Use **SOUND** to mute the engine and tyres. The game saves your changes on the device and marks unavailable modes in the menu.

**Exploring the district.** Press X to reach the skidpad, then follow the green arrows to the right. Another 10.23 km of roads lie west of the figure eight. This fictional district connects shopping streets, Old Town, rice fields, a gravel loop and a mountain pass. The straight with the marked mile and braking zone stays level.

In town you can take shortcuts through courtyards and gaps between buildings. Bollards bend on light contact and fall over if you hit them hard. You can collide with walls. Barriers line the edges of the district and the country roads.

**Six starting points.** Press Y to cycle through the mile, Electric, Old Town, the gravel loop, the rice fields and the mountain switchbacks. On Thor the pass is labelled MOUNTAINS. The 2.15 km mountain road joins the country road at both ends. To return to the figure eight, drive through the starting arch at the mile, press X or choose **RETURN TO START** in the pause menu.

**Compare steering modes.** Press LB while driving to switch steering response. STEER A is the standard setting. STEER B smooths out short stick movements. Take the same corner at the same speed in both modes to compare them.

Use ← / → on the D-pad to switch cars. On the figure eight, the new car appears on the centre line. In the district, it keeps your position and heading. Switching cars resets speed, lap count, tuning and steering mode. Returning to the start or pressing X or Y keeps your car and steering mode. All profiles share the same [handling model](docs/HANDLING.md).

| Car | Characteristics | 0–100 km/h | 100–0 km/h |
| --- | --- | ---: | ---: |
| B600 AWD | Lightweight coupe with rear-biased all-wheel drive | 3.21 s | 32.6 m |
| Supercar | Low red body, grippy tyres and a quick-shifting gearbox | 2.04 s | 21.7 m |
| SUV | Heavy vehicle with all-wheel drive and soft suspension | 5.82 s | 38.6 m |
| Drift RWD | Rear-wheel drive, wheelspin off the line and a wide countersteering range | 4.32 s | 32.6 m |

We measured acceleration at full throttle and stopping distance under full braking on level asphalt in the simulation. [Short drives for comparing versions](docs/HANDLING.md#how-to-compare-versions) help you assess the physics and the sense of speed separately.

At speed, the B600 responds more quickly to steering. Try holding 85–90 km/h with light throttle through the first bend. Start at 75–80 km/h on the second. If the rear steps out, move the stick in the direction of the slide.

Friction slows the car when the body rubs against a barrier. If you get pinned against the outside of a bend, lift off the throttle, steer away from the barrier and brake gently.

To try a slide on the skidpad (X), accelerate to 60 km/h, move the left stick just under halfway and squeeze RT all the way. Centre the stick when the rear steps out. Try holding about half throttle to sustain the slide, then release RT and steer into the slide.

On the figure eight, follow the right-hand bend after the bridge. Pass underneath the bridge and turn left. Lifting off the throttle engages engine braking, though the car may keep rolling on a slope. Tap A to start a slide more abruptly. Holding the handbrake too long can spin the car.

| Action | Keyboard | Gamepad | Touchscreen |
| --- | --- | --- | --- |
| Steer | A / D | Left stick | Left half |
| Switch cars | ← / → | D-pad ← / → | — |
| Throttle | W or ↑ | RT | Lower part of the right third |
| Brake, hold to reverse | S or ↓ | LT | Upper part of the right third |
| Handbrake | Space | A | Vertical strip from 50% to 65% of screen width |
| Switch cameras | C | RB / R1 | Top centre |
| Look around | I / J / K / L | Right stick | — |
| Pause | Esc | Start | Top left corner |
| Return to start | R while driving | Confirm twice in the menu | Confirm twice in the menu |
| Go to skidpad | T | X | Top right corner |
| Next road | Y | Y | Top, 62–82% of screen width |
| Compare steering A/B | V | LB / L1 | Top, 18–38% of screen width |

To reverse quickly, keep holding LT after stopping. A firm press shifts the gearbox into R after 0.125 s. To stay put, use the handbrake.

On desktop, close the window to quit. Fast travel resets lap progress. The gearbox is automatic and ABS is on. Traction control and stability control are off by default. Some profiles limit drive force at launch. The gamepad input ranges are 6–88% for steering, 15–90% for throttle and 4–86% for braking. The game normalises steering input linearly before applying the car’s steering curve.

The cameras cycle through near chase, far chase, hood and bumper views. Pull the right stick down to look behind you and release it for a smooth return. On Android, the game handles B and Back on the gamepad. The system Back gesture remains available.

Engine pitch follows RPM and the tone changes with the throttle. Sideways slides, wheelspin and wheel lock each sound different. The game goes quiet when paused or in the background. If the audio output device is unavailable, the game keeps running and tries to reopen it the next time the window regains focus.

The green throttle bar and red brake bar sit below the speedometer at the bottom right. On Thor, the bottom screen shows a map with building outlines and district boundaries, RPM, speed, slip and steering angles, input latency, FPS and physics metrics. The car stays in the centre facing up. The map zooms out as you pick up speed. On a single screen, the map stays at the bottom left and the performance metrics at the top right. **IN** measures the time from an input change to the simulation step that processes it.

Two readings below FPS update once a second. **PHYS** shows the actual number of physics steps per second, with a target of 120 Hz. **MS/STEP** shows the average time to compute one step in milliseconds. At 60 FPS, most frames have two steps. After a full interval on pause with no steps, the display shows `0 HZ` and a dash.

The yellow **AI AGENT IN CONTROL** badge appears when an agent takes control in a debug build. The game blocks local driving input while the badge is visible. The badge disappears when the agent releases control or after 15 seconds without control commands. Standard builds have no debug server.

## Building

Work on a separate branch and open a pull request. GitHub Actions automatically checks formatting, simulation logic and headless driving scenarios. To build for all four platforms, manually select **Actions → Build and release → Run workflow**. To publish a release, choose `main` and enable publishing to [Releases](https://github.com/Delete228/japan_horizon/releases). See the [release guide](docs/RELEASE.md).

Run the commands from the repository root. You need Rust 1.99 or later and Cargo. The macOS and Linux scripts also need Python 3. `Cargo.lock` pins dependencies. The scripts place the finished files in `dist/`.

### macOS · Apple Silicon

Install Xcode Command Line Tools. For development, run `cargo run --locked --bin japan-horizon`. Use the following commands to build and open a locally signed ARM64 app.

```sh
rustup target add aarch64-apple-darwin
./scripts/macos.sh
open "dist/Japan Horizon.app"
```

### Android · Universal APK

The game requires Android 8 or later and Vulkan 1.1. To build on macOS or Linux x86-64, install a JDK with `javac` and `keytool`, `zip` and the Android SDK. Set `ANDROID_HOME` and add `sdkmanager` and `adb` to `PATH`. If you installed the NDK separately, set `ANDROID_NDK_HOME`.

```sh
sdkmanager "platforms;android-36" "build-tools;36.0.0" "ndk;28.2.13676358" "platform-tools"
rustup target add aarch64-linux-android armv7-linux-androideabi i686-linux-android x86_64-linux-android
./scripts/android.sh
adb install -r dist/japan-horizon-0.1.13-universal.apk
adb shell am start -W -n org.japanhorizon.engine/.DriveActivity
```

A single APK contains arm64-v8a, armeabi-v7a, x86 and x86_64. The script verifies the signature and alignment. It generates a test key with a publicly known password in `.tools/android-dev.keystore`. Keep the key locally so you can update an installed build. The public APK has its own key and application ID, `org.japanhorizon.game`, so you can keep both versions on the same device.

### Windows · x64

To build on Windows, install Visual Studio Build Tools with the Desktop development with C++ workload, the Windows SDK and the Rust MSVC toolchain. Run these commands in PowerShell.

```powershell
rustup target add x86_64-pc-windows-msvc
.\scripts\windows.ps1
.\dist\japan-horizon.exe
```

The script also creates a separate archive for [jh-drive-log](tools/drive-log/README.md). This optional tool records a test drive via Data Out in Forza Horizon 6. Japan Horizon runs independently.

### Linux · x64

On Ubuntu 24.04, install the build dependencies and the Vulkan driver for your GPU. The build requires GNU tar.

```sh
sudo apt-get install build-essential pkg-config libasound2-dev libudev-dev libxkbcommon-dev libwayland-dev python3
./scripts/linux.sh
./target/x86_64-unknown-linux-gnu/release/japan-horizon
```

## Repository layout

- [apps/client](apps/client/src) handles window and input events, runs simulation steps and passes state to the renderer. It uses winit on desktop and NativeActivity on Android.
- [crates/model](crates/model/src) defines driver commands and the fixed step of 1/120 s.
- [crates/simulation](crates/simulation/src) models motion, the response of all four wheels, the engine, gearbox, load transfer, slope, gravel under each wheel and collisions with barriers, buildings and bollards. The body follows the road elevation. The simulation does not yet model jumps or wheels lifting off the road.
- [crates/presentation](crates/presentation/src) renders the same track with wgpu. It contains the geometry, cameras, instruments and shaders.
- [crates/debug-api](crates/debug-api/src) and [tools/mcp](tools/mcp/src) let you run headless scenarios or connect to the debug client over a local port, using ADB on Android.

## Checking changes

```sh
cargo fmt --all --check
cargo test --workspace --locked
cargo test --workspace --all-features --locked
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo build --locked -p jh-mcp
python3 scripts/mcp-smoke.py
python3 scripts/drift-check.py
```

On the device, press each trigger in turn and then both together. Check that the bars move independently, the stick returns to neutral and the throttle resets when you put the game in the background. Return to the game and check that frames update again.

## Credits

© 2026 [Delete228](https://github.com/Delete228). The code and [original artwork](art/CREDITS.md) are licensed under [GPL-3.0-only](LICENSE). See [AUTHORS](AUTHORS). Third-party dependencies retain their own licences. The repository contains no map data.
