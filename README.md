# Japan Horizon

**[Download the game](https://github.com/Delete228/japan_horizon/releases/latest)** · [All releases](https://github.com/Delete228/japan_horizon/releases) · [Builds and checks](https://github.com/Delete228/japan_horizon/actions/workflows/release.yml)

Japan Horizon is an offline driving sandbox for handhelds and computers, built with Rust and wgpu. Choose one of five cars, take a side street past a station or practice a mountain descent with a gamepad.

![A white B600 passing the yellow Radio Kaikan entrance opposite Akihabara Station](docs/kanto/akihabara.png)

**We’re building a compact, hand-designed version of Japan, starting in Kanto.** The original plan called for reproducing Honshu at 1:1 scale. Now we keep the turns and sightlines that help you recognize a place and shorten repetitive stretches between districts. Tools lay out the first draft. Artists and agents choose the buildings, shape each road and check the view in both directions.

[Try Kanto](#start-a-drive) · [Game concept](CONCEPT.md) · [What’s next](PLAN.md) · [How to drive](#how-to-drive) · [Build from source](#building) · [Contribute](AGENTS.md)

## Two places to try in Kanto

**Akihabara.** Cross Manseibashi, pass under the railway and follow the mint line to the yellow corner of Radio Kaikan. The short drive covers 667 m. On the next lap, stay on Chuo-dori for three more shopping blocks and return by the quieter parallel street. Across the tracks, look for the boarding island in front of Yodobashi. [Street plan](docs/proposals/kanto/streets/streets.svg) · [Station and crossings](docs/proposals/kanto/streets/README.md)

| The lane beside the railway shops | Yodobashi and the boarding island |
| --- | --- |
| ![Blue Drift RWD between shop fronts and the occupied railway bays](docs/kanto/station-lane.png) | ![The curved corner of Yodobashi facing the bus shelters across the road](docs/kanto/yodobashi.png) |

**Haruna.** Start with **B2 Wide**. The road drops 410 m over 6.2 km. Watch the next hairpins come into view, pull off at Takane and turn around to see the same bends on the climb. Try B2 for a narrower road, or A and B to compare the rhythm of the turns. [Pass design](docs/proposals/kanto/pass/B2.md) · [Lane widths](docs/proposals/kanto/roads/PROFILES.md)

![Looking uphill at the three hairpins on Haruna B2 Wide](docs/kanto/haruna-hairpins.png)

| [The 6.2 km route from the valley](docs/kanto/haruna-route.png) | [Driving back up at sunset](docs/kanto/haruna-ascent.png) |
| --- | --- |
| ![The valley road climbs from the houses on the left toward the distant ridge](docs/kanto/haruna-route.png) | ![Supercar climbing between the cedars and a retaining wall](docs/kanto/haruna-ascent.png) |

*All six views use the game renderer with the HUD hidden. [Camera positions and capture settings](docs/art/RESEARCH.md#r-009).*

### Start a drive

These are **separate drives**. The regular game still opens in the fictional **Tokyo Bay** region. To play the Kanto pilot on desktop, run either command from a source checkout with [Rust and the platform dependencies](#building).

```sh
cargo run --locked -p client --bin japan-horizon -- --pilot akihabara
cargo run --locked -p client --bin japan-horizon -- --pilot haruna-b2-wide
```

On Android, build the separate [ARM64 Kanto Pilot](docs/proposals/kanto/README.md#play-on-ayn-thor) with `JH_KANTO=1 ./scripts/android.sh`. Use **Start → Change route** to switch drives. The regular universal APK opens Tokyo Bay. See [all five starts and checkpoints](docs/proposals/kanto/README.md#drive-the-five-scenes).

## Release downloads

| Platform | Release file | How to play |
| --- | --- | --- |
| Android 8+, Vulkan 1.1 | `universal.apk` | Install the APK. It supports four architectures. On AYN Thor, the second screen shows the navigation map |
| macOS, Apple Silicon | `macos-arm64.zip` | Unzip and open Japan Horizon.app. The app is signed locally without Apple notarization |
| Windows x64 | `windows-x64.zip` | Unzip and run `japan-horizon.exe`. The executable has no publisher signature |
| Linux x64 | `linux-x64.tar.gz` | Extract the archive and run `./japan-horizon`. This build targets Ubuntu 24.04 with Vulkan |

**Earlier builds** · [Electric in 0.1.12](docs/electric.png) · [Old Town](docs/old-town.png) · [First lap on Thor](docs/figure-eight.png) · [Figure eight from above](docs/circuit.png) · [Wheel diagnostics](docs/bridge-debug.png)

The 1.22 km practice circuit crosses itself on a 7.5 m bridge. Each lap takes you over the crossing first, then under it. A wide skidpad gives you room to practice slides.

## How to drive

**Pause and settings.** Press Start or Esc, or tap the top left corner on Android. On AYN Thor, the top screen shows the paused scene and the menu replaces the map on the bottom screen. On a single screen, the **PAUSED** menu opens over the game.

Use the D-pad or arrow keys to move ↑ / ↓ and change a setting with ← / →. A or Enter selects a row or cycles to the next value. You can also click or tap a row or its arrows. Press Start or choose **RESUME** to keep driving. B or Esc cancels **CONFIRM RESET** if it’s open. Otherwise it closes the menu. If you were holding a pedal or the handbrake, release it before pressing it again.

The game saves these settings on the device. You can compare graphics from the same camera angle while paused. The menu marks unavailable graphics modes.

| Setting | Choices | What changes |
| --- | --- | --- |
| **ANTI-ALIASING** | Off (default), MSAA 4× | Smooths jagged edges on buildings and road markings |
| **ANISOTROPY** | Off (default), 2×, 4× | Keeps distant road textures clear when viewed at an angle |
| **SOUND** | On (default), off | Switches all audio on or off, including music and ambience in Kanto |
| **FPS LIMIT** | Auto (default), 30, 60, 90, 120 | Caps the frame rate. Auto lets the display and renderer set the pace |
| **SPEED FOV** | 0%, 50%, 100%, 150% (default), 200% | Controls how much the field of view widens as you accelerate and pick up speed |
| **CHASE LAG** | 0%, 50%, 100% (default), 150%, 200% | Higher values let the car rotate farther before the chase view catches up. Choose 0% for the earlier close follow |

On Android, choosing 120 FPS also requests 120 Hz on a compatible main screen. The system may keep a lower refresh rate, and the actual frame rate depends on the device and scene. All settings keep the same 120 Hz physics step.

**Tokyo Bay preview.** The fictional world has about 97 km of district roads plus the 1.22 km practice circuit. Start in Arcade, drive past the station clock and take the diagonal left at the scramble crossing to reach the temple gate. Continue straight for the suspension bridge. The other bridge leads back to the elevated loops around the parking area. Follow the rice terraces west for a winding pass, a forest climb and a 520 m lookout.

**World map.** Press Select / View or M, or tap **VIEW/M MAP**. The car pauses. Move the cursor with a stick, the D-pad or the arrow keys, or select a point on the map. LB and RB zoom out and in, as do − and +. The map also has touch buttons.

| While the map is open | Gamepad | Keyboard |
| --- | --- | --- |
| Set a route to the nearest road | A | Enter |
| Jump to the selected road for testing | X | X |
| Clear the route | Y | Backspace |
| Resume driving | B or Select | Esc or M |
| Switch to the pause menu | Start | — |

The guidance line follows roads and changes when you miss a turn. On the pavement, teal arrows turn amber for bends and red for approaching tight turns at speed. A jump, reset or vehicle change starts a fresh run and clears the destination.

**Tokyo Bay shortcuts.** Cut through the courtyards or leave the road on the rice plain and the beach. Sand and dirt change grip at each wheel. Trees and light guardrail panels in these open areas can fall on impact. They disappear after two seconds and return after you leave the area. Buildings, bridge rails and perimeter fences remain solid.

**Fifteen starting points in Tokyo Bay.** Y cycles through Mile, Electric, Old Town, Gravel, Rural, Hill, Test, Arcade, Temple, Harbor, Fields, Trail, Pass, Summit and Beach. While driving, X takes you to the skidpad. Use **RETURN TO START** in the pause menu or R to return to the circuit. The starting arch at the measured mile also connects to the circuit.

**Kanto checkpoints.** While driving, press **Y** three times from the start to reach the Radio Kaikan approach in town or the approach to the second hairpin on Haruna. Five presses from the start on B2 Wide take you to the lookout. **R** and **T** both restart the selected drive.

**Tokyo Bay proving ground.** Press Y once after Hill. The main HUD shows **TEST** and Thor shows **PROVING GROUND**. You start facing down a marked 400 m stretch on a 500 × 500 m asphalt pad. Drive straight through the connecting lane to try the same circles and figure eight on gravel. Take the S-bend back or follow the northern exit to the mile.

**Compare steering modes.** Click the left stick (L3) or press G while driving. The top left of the screen shows **CURVE** or **LINEAR**. The game starts in CURVE, which gives you finer control near the center. Half stick travel sends a 20% steering command in CURVE and 50% in LINEAR. Both reach full steering input at 90% travel.

Press LB or V to change how quickly the front wheels respond. **STEER A** is the standard setting. **STEER B** smooths out short movements. To compare the two stick responses, keep STEER A and take the same corner at the same speed.

Use ← / → on the D-pad to switch cars. On the figure eight, the new car appears on the centerline. In the district, it keeps your position and heading. Switching cars keeps CURVE or LINEAR, resets speed, lap count and tuning, and restores STEER A. Returning to the start or pressing X or Y keeps your car and both steering settings. All profiles share the same [handling model](docs/HANDLING.md). The updated [chassis dimensions and wheel positions](docs/physics/CHASSIS.md) affect handling and contact in both Tokyo Bay and Kanto.

| Car | Characteristics | 0–100 km/h | 100–0 km/h |
| --- | --- | ---: | ---: |
| B600 AWD | Lightweight coupe with rear-biased all-wheel drive | 3.32 s | 36.9 m |
| Supercar | Four long gears, strong downforce at speed and little grip on gravel | 2.08 s | 14.6 m |
| SUV | Heavy vehicle with soft suspension and steady handling on gravel | 4.40 s | 20.3 m |
| Rally AWD | Short gearing, quick turn-in on asphalt and precise steering on gravel | 3.81 s | 27.0 m |
| Drift RWD | Rear-wheel drive, wheelspin off the line and a wide countersteering range | 4.37 s | 22.4 m |

These [simulation tests](crates/simulation/src/profiles.rs) ran on macOS ARM64 with level asphalt and full braking from 100 km/h. Launches use full throttle except for the Drift RWD, which uses 70% to limit wheelspin. [Short drives for comparing versions](docs/HANDLING.md#how-to-compare-versions) help you assess the physics and the sense of speed separately.

At speed, the B600 responds more quickly to steering. Try holding 85–90 km/h with light throttle through the first bend. Start at 75–80 km/h on the second. If the rear steps out, move the stick in the direction of the slide.

Friction slows the car when the body rubs against a barrier. If you get pinned against the outside of a bend, lift off the throttle, steer away from the barrier and brake gently.

To try a slide on the skidpad (X), accelerate to 60 km/h, move the left stick about 60% of the way in CURVE or 42% in LINEAR and squeeze RT all the way. Center the stick when the rear steps out. Try holding about half throttle to sustain the slide, then release RT and steer into the slide.

On the figure eight, follow the right-hand bend after the bridge. Pass underneath the bridge and turn left. Lifting off the throttle engages engine braking, though the car may keep rolling on a slope. Tap A to start a slide more abruptly. Holding the handbrake too long can spin the car.

| Action | Keyboard | Gamepad | Touchscreen |
| --- | --- | --- | --- |
| Steer | A / D | Left stick | Left half |
| Switch cars | ← / → | D-pad ← / → | — |
| Throttle | W or ↑ | RT | Lower part of the right third |
| Brake, hold to reverse | S or ↓ | LT | Upper part of the right third |
| Handbrake | Space | A | Vertical strip from 50% to 65% of screen width |
| Switch cameras | C | RB / R1 | Top center |
| Look around | I / J / K / L | Right stick | — |
| Pause | Esc | Start | Top left corner |
| World map | M | Select / View | VIEW/M MAP |
| Return to start | R while driving | Confirm twice in the menu | Confirm twice in the menu |
| Go to skidpad in Tokyo Bay / restart in Kanto | T | X | Top right corner |
| Next road or pilot checkpoint | Y | Y | Top, 62–82% of screen width |
| Switch stick response (CURVE / LINEAR) | G | Click left stick (L3) | — |
| Compare steering A/B | V | LB / L1 | Top, 18–38% of screen width |

To reverse quickly, keep holding LT after stopping. A firm press shifts the gearbox into R after 0.125 s. To stay put, use the handbrake.

On desktop, close the window to quit. Fast travel resets lap progress. The gearbox is automatic and ABS is on. Traction control and stability control are off by default. Some profiles limit drive force at launch. The gamepad input ranges are 10–90% for steering, 15–90% for throttle and 15–95% for braking. CURVE and LINEAR affect only the gamepad stick. Each car applies its own steering curve to the resulting command.

The cameras cycle through near chase, far chase, hood and bumper views. Pull the right stick down to look behind you and release it for a smooth return. On Android, the game handles B and Back on the gamepad. The system Back gesture remains available.

Try the same straight at **SPEED FOV** 0% and 150%. At rest, all five cars start with the same vertical field of view of about 55°. At 0% it stays fixed. The chase camera can still move closer under braking and follow the rear axle through a slide.

Each car has its own [engine sound](docs/physics/AUDIO.md). Listen for the change in tone under load, the brief cut on upshifts and the blip on downshifts. Tires start to scrub before a sustained slide. Wheelspin, locked wheels and loose gravel each sound different. On asphalt, look behind you to see the marks left by individual tires. They fade as you drive.

Kanto adds local ambience and six original instrumental pieces. Akihabara and Haruna each have three, with quiet intervals between them. The mix is still in progress. Music can be difficult to hear over the engine and tires.

The game goes quiet when paused or in the background. If the audio output device is unavailable, the game keeps running and tries to reopen it the next time the window regains focus.

The green throttle bar and red brake bar sit below the speedometer at the bottom right. On Thor, the bottom screen shows a map with building outlines and district boundaries, RPM, speed, slip and steering angles, input latency, FPS and physics metrics. The car stays in the center facing up. The map zooms out as you pick up speed. On a single screen, the map stays at the bottom left and the performance metrics at the top right. **IN** measures the time from an input change to the simulation step that processes it.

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
- [tools/physics-lab](tools/physics-lab/README.md) replays private [drive logs](tools/drive-log/README.md) through the vehicle simulation at 120 Hz. Compare launches, braking, slides and paths offline.

## Design and development

- [Kanto pilot](docs/proposals/kanto/README.md) · [Rebuild the plans and 3D study](docs/proposals/kanto/README.md#review-the-six-sheets) · [Review a familiar place](docs/art/authoring/PLACE_REVIEW.md)
- [Art direction](ART_DIRECTION.md) · [Art Workshop and artist guide](ART_GUIDE.md) · [Source assets](art/) · [Design brief and texture budget](art/AGENTS.md)
- [Research](docs/art/RESEARCH.md) · [Design decisions](docs/art/DECISIONS.md) · [Architecture](ARCHITECTURE.md) · [MCP and automated tests](docs/DEBUG.md)

## Checking changes

```sh
cargo fmt --all --check
cargo test --workspace --locked
cargo test --workspace --all-features --locked
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo build --locked -p jh-mcp
python3 scripts/mcp-smoke.py
python3 scripts/mcp-smoke.py --b600
python3 scripts/drift-check.py
python3 scripts/drift-check.py --b600
python3 -B -m unittest discover -s tools/physics-lab
```

On the device, press each trigger in turn and then both together. Check that the bars move independently, the stick returns to neutral and the throttle resets when you put the game in the background. Return to the game and check that frames update again.

## Credits

© 2026 [Delete228](https://github.com/Delete228). The code and [original artwork](art/CREDITS.md) are licensed under [GPL-3.0-only](LICENSE). See [AUTHORS](AUTHORS). Third-party dependencies retain their own licenses. This repository includes original street plans and mountain road profiles. Source map datasets and private drive recordings stay outside the repository.
