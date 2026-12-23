# Driving sandbox architecture

[Current milestone](PLAN.md#current-milestone) · [World design](CONCEPT.md) · [Kanto driving checks](docs/proposals/kanto/README.md#reproduce-the-driving-checks)

## Playable worlds

The default client opens Tokyo Bay. On desktop `--pilot` selects one [Kanto scene](crates/simulation/src/pilot.rs) at startup. The separate Android pilot starts a new drive through the route selector. Each drive uses a resident track. District streaming, downloadable packages, races and network sessions in the numbered sections below are design targets.

- **Akihabara.** The [street exporter](docs/proposals/kanto/streets/export.py) checks the authored plan against [baked Rust data](crates/simulation/src/akiba/baked.rs). Run it with `--write` only to regenerate that file. [Ground footprints](crates/simulation/src/akiba.rs), supports and barriers define vehicle access independently of elevated spans.
- **Haruna.** The [path sampler](crates/simulation/src/pilot_path.rs) uses embedded [A and B](docs/proposals/kanto/pass/centerline.csv) and [B2](docs/proposals/kanto/pass/b2.csv) tables. B2 Wide uses the B2 centerline and grade. Its wider lanes and one-sided turnout change the road edges, collision and maps together.
- **Shared driving.** Both worlds use the same 120 Hz simulation, [chassis and hub positions](docs/physics/CHASSIS.md) and [engine and tire synthesis](docs/physics/AUDIO.md). Changes to these systems also affect Tokyo Bay. The selected pilot adds district music and ambience. No map service or source dataset is required at runtime.

## Client behavior and implementation history

**Pause and preferences.** The client receives individual `MenuButton` presses from the adapters and manages the menu in [menu.rs](apps/client/src/menu.rs). Opening or closing the menu clears accumulated time and driver commands. Starting a new input generation lets the client ignore held axes until they return to neutral. While paused, the client keeps presenting frames and processing input. It suspends simulation steps and sends silence to the audio stream. On focus loss, the client keeps a player-initiated pause in effect and clears restart confirmation. The in-game pause is independent of the debug clock freeze.

The main HUD and Android panel receive the same `PauseView` snapshot. Its eight standard rows expand to ten in the Android pilot with Change route and Exit game. The client checks the selected mode when it creates or resizes the surface. MSAA 4× requires compatible color and depth formats and support for resolving color into a single-sample frame. If the driver rejects the mode, the client falls back to 1×. The 1×, 2× and 4× sampler pairs share textures.

After a local change, the client writes a temporary file and renames it to `display-v1.bin`. The filename stays the same across format versions. Version 3 stores seven bytes in order, one per field.

| Field | Accepted values | Default |
| --- | --- | --- |
| Format version | 3 | 3 |
| MSAA samples | 1, 4 | 1 |
| Anisotropy | 1, 2, 4 | 1 |
| Sound | 0, 1 | 1 |
| FPS limit | 0 (Auto), 30, 60, 90, 120 | 0 |
| Speed FOV (%) | 0, 50, 100, 150, 200 | 150 |
| Chase lag (%) | 0, 50, 100, 150, 200 | 100 |

The reader preserves graphics and sound from four-byte version 1 records and also preserves the frame limit and field of view from six-byte version 2 records. Missing fields take the defaults above. Unknown values and incorrect lengths invalidate the entire record. Agent changes are temporary. Releasing control restores the original preferences without writing to disk.

**Frame pacing.** [FramePacer](apps/client/src/pacing.rs) schedules the next draw from the previous deadline. A small late wake preserves the schedule. Missing a full interval starts a fresh one. Winit waits until the deadline and Android rounds the remaining wait up to whole milliseconds for its looper. Input and lifecycle events can wake either loop early. Auto removes the foreground timer limit. FIFO presentation still follows the display, and skipped frames back off for at least 16 ms between starts. A background desktop debug window caps draws at 60 FPS or the selected lower limit. The simulation continues to use elapsed time and 1/120 s steps.

Android posts a refresh request to the UI thread when the limit changes. [DriveActivity](android/DriveActivity.java) requests a main-window mode at the current resolution within 0.5 Hz of the target. Without a match, it sets a preferred refresh rate on Android 14 and later. On older versions it requests the next higher rate at the same resolution if available. The system chooses the actual mode. Auto and activity pause clear the request. Resume and main display changes reapply the preference.

**Graphics in 0.1.12.** [Source assets](art/) → jh-art with the `authoring` feature → build.rs in presentation → embedded JHA package → RGBA8 sRGB layer array with separate mip levels and static meshes. Layer 0 is white. The SLOTS table assigns layer IDs within a single build. Future downloadable districts will require stable bindings by name and version. The entire test area currently uses one library. See the [large-world estimates](art/AGENTS.md) and [import contract](ART_GUIDE.md).

On desktop, `art-dev` and `JH_ART_DIR` enable background checks of source assets. Replacing a PNG updates the textures. Changes to palettes and models deliver prepared geometry along with materials. The renderer applies a consistent update at a frame boundary and keeps the previous scene if import fails. Normal play requires no artist source files on disk. The game retains control over dynamic wheels, brake lights and collisions.

**Implemented in 0.1.** Driver commands come from client adapters. The client maintains a time accumulator, calls simulation at a fixed time step and passes borrowed state to presentation. Physics and graphics share track geometry. The longitudinal coordinate keeps the car on the correct branch at the crossing. Physics depends on model and requires neither a window nor a GPU.

In the [debug build](docs/DEBUG.md), a local server validates command parameters and forwards commands to the game thread between frames. Remote input has limits on both duration and step count. The control ownership indicator and the manual input lock use the same state. In headless mode, the same scenarios access a separate simulation directly. The [README](README.md) covers platform details and the limits of the current physics model.

**Driver feedback.** The client passes right-stick input to `presentation::DriverCamera`. The view changes between frames independently of the physics step. MCP supplies its own view while it holds control. On focus loss, the client releases the audio stream and centers the view.

The client publishes one [64-bit atomic word](apps/client/src/audio.rs) per frame. From low to high bits it carries RPM (14), throttle (8), slip intensity (7), contact from lockup through lateral scrub to wheelspin (5), gravel rolling noise (6), ground speed in m/s (7), gear plus one (4), engine voice (3), tractive load (6) and the fraction of sliding power on loose ground (4). Zero mutes the output. The CPAL callback reads the word once per block, smooths the targets and synthesizes sound without accessing the simulation or recorded samples. Headless tests require no audio device.

A separate atomic byte selects the [area mix](apps/client/src/audio/district.rs) once per block. Akihabara and the Haruna variants have independent instrumental scores and ambient layers. The mixer keeps their playback positions while the stream lives, fades through ambience on a district change and freezes the music clocks when muted. Recreating the stream starts a fresh mix. The client sends stereo when available. Audio cannot change simulation timing or state.

The [engine synthesizer](apps/client/src/audio/engine.rs) models combustion pulses, intake and exhaust resonances and changes of gear. B600 uses a modified flat-four sound. Supercar blends the banks of a V12. SUV and Rally use turbocharged diesel and gasoline fours respectively. Drift uses a turbo three-rotor sound. See [engine sound](docs/physics/AUDIO.md) for the evidence and approximations. The [tire synthesizer](apps/client/src/audio/synth.rs) uses a separate noise source. Contact load and slip control the blend of scrub, squeal and gravel noise.

**Coupé in 0.1.2.** In `simulation::vehicle`, the `COUPE` profile groups tire, drive, differential and rolling resistance parameters. The `Tune` debug multipliers apply on top of the profile. Wheelspin progressively reduces the cornering stiffness of the driven wheels. When the driver lifts off the throttle, the engine slows the rear axle through the current gear. Each step records the wheel rotation angle. The renderer uses that angle along with the physical hub coordinates and steering angle. External cameras follow the motion of the rear axle and lag slightly in turns. All wheels still share a single support plane.

The client measures the duration of `Simulation::tick` calls with a monotonic clock and counts steps per second of real time. The HUD and MCP read the same result. Step cost excludes rendering and sound synthesis.

**Contact in 0.1.3.** After a free-motion step, `simulation::collision` checks the four corners and the midpoint of each side against the local road boundary. The normal accounts for curvature and changes in width. Impulses depend on the velocity of each point, including body rotation. Position correction runs separately. Track progress updates after contact resolution. The simulation stores ongoing contact in its state and clears it on teleportation. Six points approximate the outline, so sharp bends can introduce errors between them.

The handbrake applies braking torque. The transition to the lateral grip of a rolling tire depends on tread speed relative to the road. The external camera uses simulation time to smooth only the automatic component of rotation. The renderer owns camera history. The right stick controls the view directly. A [separate telemetry receiver](tools/drive-log/README.md) supports handling comparisons. It runs independently of the client and simulation.

**Driving model under development.** Five playable profiles share one 120 Hz integrator. Each has its own procedural body and [chassis](docs/physics/CHASSIS.md). The axles can have different tire radii, widths and tracks. Deflection is measured from static equilibrium at each axle. The [GLB importer](ART_GUIDE.md#models-from-blender-and-other-editors) retains the JHA1 B600 override as a fallback for Rally. A dedicated Rally override uses a fifth slot in JHA2. Desktop and Android map steering over 10–90% of stick travel, throttle over 15–90% and brake over 15–95%. Digital handbrake pressure builds inside the simulation. Commands from bots, MCP and replays enter in normalized units. [Factory profiles](crates/simulation/src/presets.rs) pair a display identity and version with a `VehicleSpec`. The integrator receives only that specification, including gearing, shaft and torque splits, launch mode, brake response, steering assistance, per-surface tire properties and aerodynamic coefficients. Authoring limits are independent of the display identity. Upgrades are checked against the original specification. The vehicle owns clutch, shift, brake and wheel state. Snapshots also preserve the standing start latch and boost buildup so that resuming a rolling pull keeps its torque history. Profiles can specify engine inertia reflected through the current gearing to the driven wheels. With zero engine inertia the original wheel inertia and clutch take-up rules apply. Each wheel tracks the magnitude of recent lateral saturation. Recovery depends on rolling distance, with separate front and rear stiffness losses. A stopped or unloaded contact clears this history. The chassis rotates the velocity vector through the integrated heading change after applying forces. See [handling](docs/HANDLING.md) for units, measurements and tuning constraints.

For offline comparisons, `simulation::FlatRun` owns one vehicle, its setup, tune, four constant loose surface fractions and an optional fixed grade. It calls the same fixed-step vehicle integrator as the practice track on an unbounded plane. Grade is rise per horizontal meter along the initial forward direction. Gravity stays in world space as the car turns. The [physics lab](tools/physics-lab/README.md) owns file I/O, clock alignment, segmentation, metrics and reports. Recorded commands drive the simulation after initialization. Reference observations stay outside the feedback loop. The client never reads these logs or starts the receiver.

**Vehicle in 0.1.4.** Coupé parameters moved from constants into [Setup](docs/HANDLING.md). Profiles define chassis, engine and component properties. A common force calculation supports front-, rear- and all-wheel drive. The simulation stores the original specification and the current setup. Taking a snapshot copies both along with the state. The renderer can access hub geometry, wheel radius and the redline through `Car`. The client uses the B600 profile. We retain `Simulation::default()` for regression tests of the original car.

**Brakes and barriers in 0.1.5.** `Setup` specifies total braking torque, brake bias between axles and the longitudinal grip limit under braking. In `vehicle`, a simplified ABS limits torque at each wheel. During contact, `collision` accounts for contact point velocity, including body rotation. The normal impulse limits the friction impulse along the barrier, which affects both linear velocity and rotation. At sliding speeds below 15 m/s, the friction coefficient falls quadratically from 0.45 to zero. This allows low-speed maneuvering.

**Steering input.** The adapters supply normalized `Input`. The client and raw gamepad lab call `model::StickResponse::gamepad` once per set of axes. The client starts in CURVE and retains the selection across car changes. The lab defaults to LINEAR for past comparisons. Normalized telemetry, MCP and keyboard commands bypass both curves. The client owns this choice independently of the simulation snapshot and `Tune::smooth_steering`.

**Steering and grip.** In the simulation, `Car` shapes the command according to the profile and limits steering lock based on speed, slip and handbrake input. Lifting off the throttle on asphalt can reduce lock further into a slide. The effect fades with throttle, loose ground and handbrake recovery. Countersteering changes the available front wheel angle only on driver input. The rear axle receives a smaller share of torque when the driver applies the handbrake. Lateral and longitudinal grip can be tuned independently. Torques determine body rotation. To verify the behavior, we compare body rotation with the change in direction of the velocity vector.

**Acceleration and camera.** The simulation snapshot stores how strongly launch mode is engaged in `launch_slip`. The [camera](crates/presentation/src/camera.rs) filters ground speed, acceleration, braking and rear-axle slip in simulation time. Pausing freezes these filters and resetting the run clears their history. Reflectors are positioned by distance in meters along the centerline and take no part in collisions.

Near chase, far chase, hood and bumper share a vertical field of view of 0.96 rad at rest on all five cars. At 100% Speed FOV, steady speed adds up to 0.145 rad by 216 km/h and another 0.052 rad by 360 km/h. Acceleration briefly adds up to 0.025 rad. The percentage scales only these additions. The overhead and custom views and diagnostic overlay ignore this setting. Chase camera motion is independent of the lens. Near and far chase maintain a world heading and an angular rate. They smoothly follow the rear axle through a slide, interpolating each target at simulation cadence. Chase lag adjusts response time, angular speed and acceleration limits. At 0% the camera uses the earlier body-relative filter. The right stick controls a separate look offset. The SUV omits the speed and acceleration offsets to the camera position but still responds to braking and uses the same lens as the other cars.

**Cars and second display in 0.1.7.** `Base::PLAYABLE` defines profile order. `Simulation::select_vehicle` reuses the track, replaces the original specification and resets state at the current marker. Car bodies are prepared when the scene is created. Only the selected vertex range is drawn each frame. The car snapshot records how much drive torque is suppressed while the handbrake is engaged.

On Android, `DriveActivity` extends `NativeActivity`. The secondary `Presentation` window updates about 30 times per second without taking focus. If the window stops requesting data for more than 0.5 s, the main HUD restores the map and diagnostics.

**Test area in 0.1.9.** `Track` combines the figure eight and an immutable `District`. Simulations share the same instance. On the figure eight, local projection onto the centerline distinguishes the two levels at the bridge. District roads consist of segments with semicircular ends. The union of their surfaces keeps intersections open. Near the exit from the skidpad, the solver compares both boundaries for each point on the body. West of x = −261 m, only the district solver applies. In the district, the lap coordinate stays fixed at the skidpad and any partial lap progress resets. World coordinates x, z and heading define the car’s pose in the district. `Simulation::travel` starts a separate run on the selected street. In this version, the center of the car determined the surface type.

When the panel is created, the lower screen receives edge offsets, figure-eight elevations and road segments with widths and color codes. This one-time JNI transfer uses the same `Arc<Track>`. The [panel](apps/client/src/panel.rs) reads a 26-float header followed by up to 256 navigation points in world XZ meters. The first 13 carry telemetry and road type. The next nine encode the selected item (0 for the map, 1–8 for ordinary menu rows and 9–10 for the local Android pilot actions), MSAA, anisotropy, sound, confirmation of the selected reset or exit action, agent control, FPS limit, Speed FOV and Chase lag. The final four hold route distance, destination X and Z, and the point count. A completed touch while paused sends a zero-based row number and direction. The client checks both values and control ownership before acting. If the panel disappears while paused, the full menu moves to the main display. Map rotation, zoom and camera filtering have no effect on force calculations. The panel refreshes its paths on scene changes.

The separate [Kanto APK](docs/proposals/kanto/README.md#play-on-ayn-thor) opens a route selector before starting the native activity. Its startup intent chooses one immutable pilot for the session. The lower display uses scene codes 17 to 21 for Akihabara and Haruna A, B, B2 and B2 Wide. A positive sample count wraps the circuit. A negative count follows both edges of an open descent, including shoulder tapers, without drawing a closing link. At a one-sided turnout the strip midpoint moves halfway toward the outer rail. The route and car keep their original coordinates. A zero count skips that strip in town. The remaining records use the ordinary six-float road format. Tags −7 and −8 give the Kanda bank and the suggested station drive. Tags −9, −10 and −11 carry footprint polygons, landmark points and the loading bay. A user-selected route takes priority over that guide.

`Tune::smooth_steering` selects steering response and persists in the simulation snapshot. To engage reverse, the simulation accumulates the elapsed fraction of a delay determined by brake position.

**Terrain and city in 0.1.10–0.1.11.** `District::height` defines elevation in meters. The same function provides the surface gradient. In the district, `Simulation::ground` returns a tangent plane with the uphill direction and slope. The components of gravitational acceleration depend on the car’s heading. The figure eight retains its separate level selection by distance along the path. The elevation and tilt of the body, wheels and contact shadow match the support plane. Suspension adds roll and pitch. The simulation still integrates horizontal position in X/Z and does not model airborne motion above the road.

`District::wheel_surfaces` measures the gravel fraction at each wheel with a smooth transition at the boundary. Asphalt takes priority at intersections. The tire profile determines how much grip is retained and how much tractive force is lost during wheelspin. Gravel rolling noise uses the load-weighted gravel fraction and ground speed. The renderer owns the visual spray of stones and resets it when the car is relocated.

**Skid marks.** [Skids](crates/presentation/src/skid.rs) samples the four contact patches at most once per four simulation steps. Load, contact speed, slip and the paved fraction control opacity. Fully loose ground leaves no rubber. The renderer keeps up to 2,048 segments, fades them over 60 seconds of simulation time and omits segments 80 m or more from the car. Gaps over 12 ticks or 5 m break the trail. A backward time jump clears the history. The marks follow the road plane, freeze on pause and never change grip.

An open area supplements the roadway within the city. Barriers run around the perimeter with gaps at exits. Oriented `Plot` footprints define walls for the contact solver, house positions, camera limits and map outlines. Barriers and walls share the same impulse calculation. Bollard positions belong to the immutable district. `Simulation` stores their fall direction, angle and breakage flag and includes them in snapshots. Relocating or changing the car starts a new run.

**Tokyo Bay preview.** The playable client starts in Arcade. Headless runs and circuit resets retain the original lap coordinate. The fictional district uses authored centerlines, synthetic Building Studio models and deterministic infill. Commercial plots have independent width and depth along the tangent and facade normal. A 64 m spatial index preserves road and plot insertion order. The solver takes the union of road surfaces, open city blocks, the rice plain and the beach. Paved surfaces override loose ground at each wheel. Fixed fixtures share the wall solver. Breakaway panels and trees store an impact tick and direction per run. Their animation lasts two seconds and they reset outside 240 m.

The flyover uses the previous deck elevation to select a contact at the crossing. The ramps around the parking area use separate annular height profiles. Bridge spans, grades and tire contacts share the same vertical datum. The camera uses reversed depth with a 9.6 km far plane. An 84 m building cell draws full models up to 215 m from its center, then a shell with window strips. Beyond 780 m only the shell remains. Landmark geometry stays visible. Small roadside details drop out beyond 1.1 km. The meshes remain resident in a single buffer. These thresholds affect drawing only.

The local atlas pauses the vehicle and respects input ownership. The first route or test jump builds a graph from centerlines at intervals of at most 4 m. Nodes connect in three dimensions. The circuit keeps its own arc order. A pin selects a road node and runs reverse Dijkstra once with centimeter costs. Every 12 physics steps a moving car can join the stored paths from another node. Route changes use preallocated space. The HUD, lower display and road arrows consume the resulting positions. The route is guidance and does not steer the car or award progress.

The generator subdivides road triangles according to their deviation from the surface and levels foundations. Before presenting a frame, `Visibility` tests the bounds of triangle groups against the camera frustum and merges adjacent visible ranges. The sky and distant background follow the camera and always render. On Android, static JNI records contain six numbers each. Codes 1–6 describe the original roads, 7 denotes the proving ground, 8 marks its gravel pad, −1 defines a house by its width, center and façade normal, and −2 defines a barrier segment. A negative road width encodes a rectangular pad with flat ends. The width magnitude is in meters. The pads use the same endpoints and widths for rendering, surface queries and both maps. Fast travel to the proving ground starts on the east end of the asphalt pad.

**Target architecture.** The [concept](CONCEPT.md) has been approved. This document records the proposed code boundaries, module responsibilities and decisions to test. Type names and call sequences are illustrative. The figures describe targets and measurement scenarios. We make no claims about profiling results yet.

**Core decision.** The session is the sole owner of game state. It runs locally today and will be able to run on a server later. The world ships as versioned, immutable packages. A race temporarily changes road access, collisions and scenery within its own session. Route preparation finishes before the countdown. Dropped frames, display refresh rate and network speed have no bearing on race results.

| Questions for a first reading | Sections |
|---|---|
| Where does the code live and who may change state? | [Boundaries](#modules) · [Session](#session) · [Threads](#threads) |
| How does the car drive on real roads? | [World](#world) · [Physics](#physics) · [Build](#builder) |
| How do we install districts and switch maps? | [Packages](#packages) · [Streaming](#streaming) |
| What happens between selecting a race and finishing it? | [Rules](#race) · [Preloading](#preload) · [Bots](#authoring) |
| How do the mobile client and future online modes work? | [Android and graphics](#android) · [Results and networking](#online) |
| How do we test decisions and when should we revisit them? | [Budgets](#budgets) · [Tests](#tests) · [Test sequence](#decisions) |

<a id="modules"></a>
## 1. Code boundaries and dependency direction

Use one [Cargo workspace](https://doc.rust-lang.org/cargo/reference/workspaces.html) with a shared dependency manifest, a pinned Rust version and Cargo.lock. Split modules into separate crates where we need to prohibit a dependency or reuse code in another build. The list below defines the target boundaries. Create crates only when they have a use.

```text
apps/
  client/       desktop and Android, application assembly and platform adapters
  worldc/       source preparation and package production
  racectl/      drive import, event compilation and bot checks
  server/       future authority for network sessions
crates/
  model/        identifiers, units, coordinates, clocks, versions
  world/        graph, surface, indices, layer and chunk descriptions
  rules/        RaceSpec, RacePlan, progress, results, compatibility keys
  simulation/   physics, cars, bots, traffic, game session step
  session/      commands, snapshots, events, client interface
  host/         session owner, clock, command admission and result recording
  content/      package reading, validation, installation, version management
  streaming/    demand plans, priorities, memory reservations and data delivery
  presentation/ camera, interface, audio, rendering and visual ghosts
tools/          geodata import, generators, author edits, reports
fixtures/       small in-house worlds, routes and reference recordings
```

**Allowed direct dependencies between internal libraries** are listed from consumer to provider. To use types from a transitive dependency, explicitly declare a direct dependency. Applications assemble the parts they need.

| Consumer | Available dependencies | Responsibility |
|---|---|---|
| `model` | Basic types and maths | Stable values, free of engine libraries |
| `world` | model | Queries on prepared data and geometry operations only |
| `rules` | model, world | Route compilation and processing of motion observations |
| `session` | model, rules | Command and snapshot vocabulary, free of sockets and simulation implementation |
| `simulation` | model, world, rules | Sole internal owner of mutable bodies, contacts and progress |
| `content` | model, world, rules | Formats, catalog, installation transactions and block reads |
| `streaming` | model, world, rules, content | What will be needed, when, how many bytes and for whom |
| `host` | model, world, rules, session, simulation | Maps participants to cars, accepts commands and runs the step |
| `presentation` | model, world, rules, session | Presents completed snapshots and manages local camera and UI settings |

`apps/client` connects host, streaming and presentation. The client uses narrowly scoped methods to pass ready blocks to host and resources to presentation. A background task prepares the input arrays. Only the physics owner creates active Rapier objects. Only the graphics thread submits GPU commands. The host expresses world requests using types from world, such as a list of required areas, so we can test host with an in-memory world. A bot receives observations and returns input in simulation terms. The host converts commands from session. The rules crate has no reverse dependency on simulation.

The graphical client, local headless runner and future server have separate entry points. Check the contents of each dependency tree in CI. Exclude wgpu, winit, audio, Android and the editor from the headless build. CityGML import and expensive transformations stay in the tools. Network and on-disk formats have separate schemas with explicit conversions. Never serialize the internal memory of the ECS or Rapier.

### Technology choices

| Option | Benefits | Costs |
|---|---|---|
| Rust, wgpu, winit, Rapier, custom loop | Control over streaming, scene format, memory and rendering | We implement materials, resource management, diagnostics, UI, audio and mobile integration ourselves |
| Rust with selected parts of Bevy | Existing organization for game objects and systems alongside a custom renderer | Dependency updates, careful ordering and the need to avoid splitting the static scene into millions of objects |
| Full Bevy | Unified scene, asset and rendering tools make a prototype easier to demonstrate | City-specific tasks require adapting the standard loading and rendering paths |
| C++ with existing libraries | Access to a wide range of native libraries and SDKs | Extra responsibility for resource lifetimes, builds and language support |

Our working choice is the first option, with the possibility of using [bevy_ecs on its own](https://docs.rs/bevy_ecs/latest/bevy_ecs/) for mutable objects. [wgpu](https://wgpu.rs/) provides native Vulkan, Metal and DirectX 12 backends. On desktop, winit creates the window. Android uses NativeActivity through android-activity. If we need additional platform features, we will evaluate [GameActivity](https://developer.android.com/games/agdk/game-activity/get-started). A small Kotlin layer is acceptable for platform features. All driving and simulation code stays in Rust. Consider using Vulkan directly only if profiling a specific frame identifies the graphics layer as a bottleneck.

Start with ordinary structs and dense arrays for dynamic cars. Pack static data into blocks for rendering and spatial queries. Introduce an ECS when several independent systems need similar queries. Keep Rapier integration in the physics module. Our vehicle representation uses meters, seconds, kilograms and radians. Convert to UI units at the boundary.

<a id="session"></a>
## 2. Session and control contract

`Authority` is the object in host that decides which commands to accept and which result is valid. In `LocalSession` it runs in the same process. A future `RemoteSession` will add transport and client-side prediction. Offline play opens no sockets, requires no account and never passes its own state through a network protocol.

```text
gamepad / touch / editor       bot controller
           ↓                         ↓
       client port            participant input
           ↓                         ↓
  local host or remote server running the same host
           ↓
  host validates commands → simulation (physics → rules → progress) → host records result
           ↓
  snapshots for visuals, audio, telemetry and recording
```

| Contract | Key fields and semantics |
|---|---|
| `SessionId, Epoch, Tick` | Session, generation after a full reset, monotonic step number within the generation |
| `PlayerId → VehicleId` | Explicit right to control a car. Bots and a second player use the same path. A local spectator may have no car at all |
| `submit(InputFrame)` | Participant, generation, sequence number, requested step, steering, throttle, brake, handbrake. Acknowledging a queued command gives no guarantee that it has been applied |
| `request(ActionId, Action)` | Discrete commands for start, gear change, recovery, rewind, restart, pause and fast travel. Repeating an ID never repeats the action |
| `sample()` | The two latest consistent snapshots with time, position, velocities, wheel state, progress and last processed input number |
| `events_after(cursor)` | Ordered events keyed by (session, generation, step, sequence number). Full synchronization and the saved result are available if the reader falls behind |
| `ReadyWorldView` | Fixed revision, pinned surfaces and active race changes for the current step |

Validate input for finite values, ranges, ownership, the permitted time window and duplicates. Losing a controller neutralizes the axes and activates safe mode. The UI never modifies the car transform, timer or gate count directly. Internal pointers, buffer indices, body handles and the main camera’s address are unsuitable as game identifiers.

### Order of operations in a step

The host maintains an integer counter. The initial frequency is 120 Hz with the exact step duration expressed as the ratio 1/120 s. Graphics frames and physics steps are independent. The following in-process call sequence performs no file operations or waits within a step.

```text
check world readiness for all active bodies and possible movements
if data is missing → MissingBlocks, leave the world, input and game time unchanged
between steps, accept ready world changes and local origin shifts
latch input for the step, validate actions, update bot decisions
compute wheel contacts, suspension and forces → one body integration step
check continuous motion and crossings → progress, finish, penalties
apply permitted recoveries as trajectory discontinuities
publish an immutable snapshot and events → next step
```

A pending recovery or fast travel request goes through separate preparation. The simulation never tries to drive to the destination in a single step. The rules specify the order for resolving multiple conflicts. A full restart request cancels the old attempt before the first step of the new one. For a recovery within a step, an already valid finish crossing takes precedence. Track motion continuity separately for each car.

A monotonic clock measures real time. The host accumulates fractional steps and limits catch-up work, for example to four consecutive steps, before yielding to other tasks. If it keeps falling behind, it sheds background work and records the overload. Never stretch the physics step or silently discard time from a ranked attempt. Clear the accumulated backlog after a pause. A test run executes a specified number of steps without sleeping. [Fix Your Timestep](https://new.gafferongames.com/post/fix_your_timestep/) describes the approach to interpolation and overload.

<a id="threads"></a>
## 3. Threads, memory ownership and queues

The game creates a bounded number of long-lived workers. Parallelism centers on independent data. Initially each physics region has a single writer. There is no global lock on the entire world.

| Worker | What it owns | What to avoid |
|---|---|---|
| Main-thread winit loop | Windows, platform events, input, GPU, latest frame and UI | Waiting for the network, decompression or the next simulation step |
| Simulation thread | Authority, Rapier, current bodies, rules, active colliders | Dependence on VSync frequency, blocking reads, UI calls |
| Loading coordinator | Priorities, byte reservations, deadlines, references and cancellation. Can share a thread with the I/O dispatcher | Changing physics or GPU resources on its own |
| File worker | Range reads, saves and installation commits | Queuing large downloads ahead of critical reads |
| Bounded CPU pool | Decompression, shape data preparation, pathfinding and, after profiling, visibility calculations | Spawning a thread per chunk, nested unbounded pools |
| Audio output | Prepared buffers and mixer parameters | Locks, allocations and file reads in the audio callback |
| Optional network worker | Downloads, catalog and later session transport | Calls into the mutable game world |

On Android, start with one file worker and two concurrent CPU tasks. Compare alternatives on a warmed-up device. Parallelize expensive world rebuilds on PC across independent nodes of the task graph while limiting total memory use. One option is a [dedicated Rayon pool](https://docs.rs/rayon/latest/rayon/struct.ThreadPoolBuilder.html). Tokio is suitable for an asynchronous service. Keep the long-lived physics loop out of [spawn_blocking](https://docs.rs/tokio/latest/tokio/task/fn.spawn_blocking.html).

### Data exchange policy

| Channel | Behavior when falling behind |
|---|---|
| Control axes | Keep the latest value for the target step with its sequence number and timestamp. Preserve button presses and releases in order |
| Discrete actions | Bounded queue with acknowledgement by ID. Explicitly reject overflow or retry with the same ID |
| Presentation snapshots | Ring with at least three slots. The reader holds an immutable pair. The writer skips publication if all slots are busy. Physics continues |
| Scoring and results | The host retains current progress and the attempt result until storage accepts them. Recover lost notifications from state. Show the player any write failure |
| Reads and decompression | Reserve bytes for the compressed block, output and scratch space before starting the task. On overflow, defer scenery and reserve bandwidth for physics |
| Background tasks | Tag each request with its version and generation. Check that it is still current on completion. Skip activation for stale results. Release the reservation after freeing the data |

Immutable data can be exchanged through shared references. When the last reference is dropped, free large blocks off the hot path. On shutdown, stop accepting tasks first, cancel requests, save progress, stop consumers and wait for resource owners without circular waits. Handle Android window loss separately from process shutdown.

<a id="world"></a>
## 4. World and spatial precision

When an artist fixes an exit ramp from an overpass, the player’s car, traffic and the test bot must all be able to take it correctly. A race routed over the ramp must either remain valid or go back for review. This requirement drives the project’s central design decision.

We maintain one consistent road description with three representations.

| Representation | Contents | Consumers |
|---|---|---|
| Road graph | Stable segment IDs, directions, lanes, permitted transitions, level, accessibility | Navigation, traffic, editor, agents, races |
| Surface | Centerline in meters, width, elevation, cross slope, joins, material and edges | Suspension, tires, collisions, vehicle recovery |
| Visuals | Asphalt, markings, curbs, barriers, signs, simplified distant geometry | Rendering and driver orientation |

A bridge segment and the street below may overlap on a flat map. In the graph, only a real ramp connects them. A checkpoint is tied to a segment, distance along it, direction and a three-dimensional gate. Passing underneath does not count. Check for crossings along the entire line segment the car travels during a step.

**Coordinates.** The playable plan uses local meters. For Akihabara the drawing stores east and north. The engine uses X east, Y up and −Z north. For reference work, keep the source coordinate system and vertical datum with each source. An authored connection can change length and direction between protected places. Compute distance, curvature, elevation and route costs from the approved game geometry.

**Future regional grids.** Define a shared junction point, tangent, elevation and velocity transform at every grid boundary. Use a high-precision game frame for long distances and `GridId + ChunkId + local offset` for addresses. Preserve any transformation from reference coordinates separately for each authored area. Half-open boundaries prevent double ownership. Round negative coordinates down when computing addresses.

**Interaction region.** Nearby bodies use local f32 coordinates in meters around `OriginId`. Physics uses a right-handed coordinate system. Start with one region. The acceptable wheel contact error sets the origin shift threshold. A shift between steps transforms static and dynamic objects, velocities, previous poses, queries and camera history. Check updates to the Rapier spatial index and contact data against a scene without an origin shift. Interpolate separate snapshots in a common basis. Changing the origin never creates movement through a gate.

**Widely separated participants.** The simulation owns the region. In future, several distant groups may have separate regions. Merge groups before they come close, allowing a braking margin, and transfer body ownership at a step boundary. One owner computes contact for each pair. While only one region is supported, check the maximum separation between participants using full physics before the start. The route length alone poses no such obstacle for a solo sprint. The camera, a ghost or an open map never determines the physics origin.

<a id="physics"></a>
## 5. Vehicle, traffic and feedback

The player’s car uses 120 fixed steps per second. At 60 fps that averages two steps per frame, and at 30 it averages four. The current client draws the latest state. The proposed renderer will interpolate between snapshots. At 250 km/h the car covers about 58 cm per step. We need continuous collision checks at high speeds and a test against a thin guardrail. Measure stick-to-display latency separately.

- **Body and wheels.** Body mass and moments of inertia, four independent suspension units, compression and rebound travel, damping, wheel rotation. Compare a ray test with a volume-based contact test on a curb.
- **Tires.** Couple longitudinal and lateral forces through a shared grip limit. Account for load and a progressive drop in force after grip breaks away. Applying heavy throttle in a turn leaves less lateral grip at the driven wheels.
- **Drivetrain.** Torque curve, gear ratios, differential, brakes and automatic shifting. A manual gearbox will use the same command interface later.
- **Controls and feedback.** Steering rate, speed dependence, gentle assistance when correcting a slide, tire sound, trigger response, vibration where supported, camera position and lag. Tune these separately from the tires. All engineering parameters belong in the development tools.

Evaluate the car with a fixed set of maneuvers. On a constant-radius turn, excess speed should cause the car to run wide. In a hairpin, lifting off the throttle helps load the front axle. On exit, the driver should be able to use the throttle to adjust the rear slip angle and catch a slide without a sudden snap in the opposite direction. Steering stays calm over a bridge joint. Record speed, steering angle, slip, acceleration and video for comparison. The driver has the final say on how enjoyable the car is to drive.

Distant city traffic follows lanes using a simplified model. More precise collisions and reactions phase in near the player. Rivals in a ranked race must obey comparable grip and power limits. A separate race rule can disable traffic.

### Vehicle model boundary

`VehicleSpec` stores a versioned set of mass, inertia tensor, geometry, tire, drivetrain and assist parameters. `VehicleState` includes body pose and velocities, wheel rotation speeds, suspension travel and previous compression, gear, engine speed and input filter state. Pose alone is insufficient for recording and future server corrections.

At each step, obtain the normal, contact point and surface velocity under the wheel. Compute the load, slip with a stable branch near zero speed, and the available combined limit on longitudinal and lateral forces. Apply the force at the contact point. Rapier integrates the body once. Never apply friction and vertical reaction twice for the same wheels in two solvers. Body collisions with guardrails remain separate. Compare the vehicle model with the baseline controller using the same recordings. If necessary, change the contact model while preserving the input and observation interface.

A level-of-detail change must never make nearby traffic appear in the player’s braking path. To transfer a vehicle between models, reserve a place in the lane, transfer pose and velocity and check for clearance. Defer the transition if the space is occupied. Before a race starts, clear the starting area and update permitted street connections. Traffic routing runs in the background. Near the player, the controller reads the latest valid plan and stops safely if none is available.

<a id="builder"></a>
## 6. World compilation and determinism

For a named place, use the [place review](docs/art/authoring/PLACE_REVIEW.md) to define the core, transition and reference views first. The following steps describe a future regional pipeline. The pilot uses the checked plans above.

1. Start with OpenStreetMap building outlines and approximate road axes. Use World Store for scoped comparison. Add terrain or building surveys only where needed. Record the date, terms, checksum and accuracy of each source.
2. Establish the local game frame and design the connections. Roads checks lane counts and selects [profiles](docs/proposals/kanto/roads/PROFILES.md) before geometry generation. Keep authored elevations and widths in the approved plan. On long journeys, shift the origin between steps consistently for physics, the camera and previous positions. Network messages and saves use a cell and offset.
3. Match road centerlines, surfaces, bridges, rivers, tunnels and buildings. Assign stable internal IDs. When sources change, track mappings between old and new segments and send ambiguous splits for review.
4. Solve elevations and joins for an entire junction with a margin around the boundaries. Fix reviewed deck and road elevations in place and fill gaps using gradients and nearby segments. Mark reconstructed areas. At multilevel interchanges, check clearances, ramp tangents, intersections with supports and sign visibility.
5. Give an agent a disputed interchange along with the source data, road-level views and a list of errors. The output is a local correction to the junction model. Automatically check all branches afterward. An individual building may use a custom model with an anchor point, simplified variants and a detail limit.
6. Generate buildings, vegetation and street furniture around the usable road space. The world key, object and purpose of each detail determine its variant. Use separate random sequences for shop windows, trees and other details. A new version of a single rule should leave unrelated houses unchanged.
7. Split into cells once the geometry is consistent. Boundary vertices belong to the shared boundary. Each object has a single owner. Assemble physics data, instances of repeated details, near-field models, combined distant blocks and mountain silhouettes.
8. Produce a list of versions and checksums. Rebuild changed objects and affected neighbors. Test repeat builds with identical inputs and different worker counts. After a local edit, check that the output matches a full build.

The project stores AI output as an ordinary accepted edit or asset. A rebuild reuses that output without asking the agent to generate it again. Even with a single generation key, we need stable processing order, pinned tool versions, consistent rounding and no incidental timestamps.

The builder’s unit of work is a node keyed by hashes of its inputs, parameters, algorithm version, target platform and schema. Joins also depend on neighboring data. Changing a street recomputes dependent intersections, collisions, visuals and indices. Changing a palette affects visual assets only. Publish a generation only after validating it in full. ASTC and other texture format profiles must leave the driving surface unchanged.

| Build check | Expected result |
|---|---|
| Identical inputs and environment with one worker and with several workers | Identical checksums for normalized artefacts and the release |
| Edit a corner house at a join | Incremental and clean rebuilds match, adjacent seam remains intact |
| New tree variant | Windows and signs stay the same. If the tree collider changes, the gameplay revision is updated |
| A source road splits or disappears | Report dependent races and author edits without automatically binding them to a neighboring street |

The key for choosing a detail combines the world key, stable object ID and purpose. Never include the hash of the entire release in this choice. Canonical sorting, a fixed random number algorithm and the rounding policy are part of the builder version. Store publication time and operational logs separately from reproducible content. The determinism requirement ends at world compilation.

<a id="packages"></a>
## 7. Packages, mods and safe version changes

A `Region` is what the player selects. A `Chunk` is a spatial unit for planning, initially 250 × 250 m. A `Block` is an independently readable part of a layer. A `Pack` combines blocks and a range index in one or more large files. A coarser routing graph makes it possible to plan a long journey without loading every house. Districts share one copy of each asset identified by its hash.

**Delivery format.** A human-readable manifest specifies the namespace, package type, schema version, required capabilities, dependencies with exact hashes, provenance and licenses. A race expresses its gameplay content dependency as a fingerprint of normalized gameplay data within the event’s three-dimensional area. The installer resolves that fingerprint to exact block hashes from a compatible release. A palette change never forces a download of the old district. Each block lists its key, offset, compressed and uncompressed lengths, codec, hash and estimated costs. The on-disk format specifies field sizes and byte order and requires finite coordinate values. Never rely on the in-memory layout of Rust structs. Compare codecs on a real dataset by peak memory and decompression speed. An unknown required capability causes a failure with diagnostics. Compatible extensions allow readers to skip optional fields.

| Package type | Permitted contents | Effect |
|---|---|---|
| Region and base library | Graph, shapes, buildings, scenery, materials, indices | World version and dependencies of the selected district |
| Visual add-on | Models and materials in known slots | Appearance only. Ranked modes may restrict the allowed set to preserve visibility |
| Road patch or car | Changes to surfaces, obstacles or vehicle parameters | New result compatibility requirements and explicit conflict resolution |
| Event | Rules, references, gates and permitted temporary objects | Limited to a specific race |
| Ghost | Time-indexed trajectory and metadata | Playback only |

**Installation.** Collect transitive dependencies, detect cycles and conflicting edits, and calculate free space accounting for the old version and temporary files. Download to temporary storage with support for resuming from verified blocks. Check sizes, bounds, permitted types, decompression limits, integrity and schema. For the official catalog, authenticate the signed release description. A hash alone cannot establish authorship. Apply the same structural checks to local imports. Mod data may never specify arbitrary write paths, executable plugins or custom shaders.

After validation, write the complete set, then switch the installed manifest pointer in a transaction. The previous set remains in place if the transfer breaks, validation fails or the disk fills up. On startup, recover the last complete manifest and remove orphaned temporary blocks. A session holds a reference to its immutable version until a safe transition. When removing a district, first prevent new sessions from opening it. Reclaim it only after all references are gone, including references from other regions. “Download all” uses the same algorithm.

**Saves.** Save the schema version, profile, selected car, stable road reference, last safe point, settings, favorites, local results and publication queue separately. A world update migrates road references using an explicit mapping table and offers an available safe start where the mapping is ambiguous. Preserve the old save until migration succeeds. After process termination, return the player to free roam. Never mark an interrupted ranked attempt as a finish.

<a id="streaming"></a>
## 8. Streaming in free roam

- Distant mountains, towers, water and the city skyline stay loaded longer than small details. On mountain switchbacks the driver can see kilometers of terrain while only nearby areas need physics.
- The available region is already on disk. A background queue reads, decompresses and transfers assets to the GPU with a per-frame work limit. The main thread never waits for loading. The car’s direction and forks in the road determine priority. Keep a reserve for U-turns and drop scenery first under load.
- Load the graph, surface and obstacles on all reachable branches first. Never allow movement into a void. In an emergency delay, safely pause the offline simulation and show loading progress. Races have an additional admission check in section 10.
- Three independent conditions affect access. Roadworks mark unfinished roads, with the continuation visible beyond them. A finished district that is missing from the installation offers a download at the exit or on the map. Temporary race closures disappear after the event. Navigation, traffic and the editor all see the relevant restrictions.
- Fast travel selects a safe point on a specific road. Verify the package, preload the minimum data at the destination, reset velocity, then move the car and camera. A brief transition is acceptable if memory is tight. Preserve a way back on failure. Fast travel during a ranked run ends the attempt.
- Install package changes as a consistent set between drives. A version switch must never leave the car on a dismantled bridge.

### Block lifecycle

```text
request → reserve bytes → read → verify → decompress
    ├─ graph and shapes → accepted by the physics owner between steps
    └─ visuals → prepare transfer → GPU queue → ready to draw
drop last reference → wait for last consumer → free
```

The cache key includes version, chunk, layer, level of detail and profile. Coalesce matching requests. Active physics, a start or restart, a visual frame and background prefetch can each hold a reference. Canceling one request leaves the others intact. Fast travel increments the scheduler generation. Never activate old completions at the new location. Errors, cancellations and surface changes invalidate activation of the corresponding result. The budget stays reserved until the CPU task finishes and the GPU makes its last access, or transfers to a new owner without double counting.

- **Movement first.** For each active car, compute the reachable space with margins for speed, cornering, braking, U-turns, lateral drift and collision. Include adjacent paths and joins. Pin geometry under moving bodies. Wheel physics is independent of visibility, graphics quality and camera range.
- **Visuals second.** For local cameras, retain a minimum set of road geometry, signs, barriers, outlines and landmarks. Increase detail in the field of view. On descents, preload views beyond crests. Set the unload threshold farther away than the load threshold to avoid reloading an object every second at a boundary.
- **Deadlines.** Time slack equals the minimum time to reach the block minus the measured p99 of its entire preparation path and a safety margin. Schedule mandatory blocks with the least slack first. Measure the full path, including queue time, as a whole. When slack falls, cancel distant scenery and defer updates. Check readiness before each step even if the prediction is wrong.
- **Fast travel.** If two full windows cannot fit in memory, save the return point, retain the source content on disk, discard expensive visuals and load the destination. Restore the original area if loading fails. On success, remove old traffic and reset camera and audio history. Keep active geometry alive for as long as physics accesses it.

<a id="race"></a>
## 9. Compiling and running a race

The author’s choices are independent. The route format is `Sprint` or `Circuit { laps > 0 }`. Two independent flags determine whether to block exits from the course and whether to require passage through gates marked by arches. Three combinations are allowed. `Closed` uses barriers only, `Gates` uses gates only and `Mixed` uses both. An unrestricted route remains part of free roam outside these competitions. The schema caps the number of laps. The event revision fixes the barriers, gate requirements and recovery rules.

```text
RaceSpec     author’s source, route and rules
    ↓ compile(spec, world_index)
RacePlan     road occurrences, cross sections, accessible area, temporary objects
    ↓ resolve(plan, installed_manifest, device_budget)
RaceLoadPlan required blocks, order of use, mode and cost
    ↓ prepare → commit
RaceInstance active world overlay and progress for each participant
```

### Compilation

1. Match the author’s line to directed segments and check connectivity, levels and permitted turns. Store `(edge_id, direction, from_m, to_m, occurrence)`. The last field distinguishes two passes along the same street. For a circuit, check the join between the last and first segments.
2. Build starting positions, three-dimensional checkpoint sections, the finish, recovery positions and safe runoff. Check clear width, height, slope and reachability for the largest permitted car. Highlight ambiguous locations in the editor.
3. **Barriers (Closed and Mixed).** Enumerate road exits using the graph and accessible surface, including parking lots, courtyards, sidewalks and paths around traffic islands. Create temporary restrictions, signs and physical barriers. The visible barrier matches the collision boundary. An auxiliary invisible collider may seal a seam inside a marked barrier. Check that barriers are continuous and leave the required lane clear. If another pass needs a blocked exit, compilation reports a conflict with coordinates. The author changes the route or chooses gates.
4. **Mandatory gates (Gates and Mixed).** Display the mandatory gates in order. Between them, allow drivers to choose any path within an explicitly defined area. Include side branches, legal shortcuts and multilevel passages. Define the area as the union of permitted segments and drivable surfaces with their levels. There must be no advantageous shortcut outside it. Leaving the area suspends scoring until a safe recovery. This is a separate event. Simply missing a gate inside the area never forces a relocation. The timer continues during recovery. Installing another district leaves the area unchanged.
5. **Combined check (Mixed).** Restrict the accessible area to the corridor enclosed by barriers. Once all barriers are in place, check reachability of every gate and its recovery positions on the approach. Both a barrier across a gate and a gate reachable only through a blocked exit are errors.
6. Produce an immutable plan and a gameplay signature for the conditions. Specify timing, traffic, recovery and penalty rules explicitly. Report problems with the segment ID, coordinates, cause and suggested fix. Never silently substitute one mode for another on conflict.

### Progress

Store `AttemptId, lap, next_section, last_safe, penalties, status` for each participant. Closed allows any line inside the corridor, including cutting corners. To prevent false laps on a figure eight, use transitions between branches and broad cross sections spanning the full permitted width at unavoidable points. Never add an invisible mandatory checkpoint at a corner apex. In Gates and Mixed, visible arches mark the mandatory intermediate gates. Starting before the line gives no free lap. Once all sections are complete, crossing the circuit finish starts the next lap or ends the final one. A sprint has a single finish.

Test the car’s reference point for crossing an oriented plane from the previous pose to the current one. Check the intersection point against width, height and permitted surface. Use direction and a tolerance to prevent jitter at the boundary. Process all crossings, including leaving the permitted area and finishing, in order of their fractional times within the step. An exit takes precedence on a tie. An exit before the finish blocks scoring until recovery, even if the car re-enters during the same step. Store finish time as a step and fraction, rounding only for display. Progress stays unchanged if the car crosses backward, merely touches the gate, crosses on the wrong level or has missed a previous gate. A missed gate stays active. If a participant bypasses it on a neighboring branch or reaches a later gate, show a warning, directions to the missed checkpoint and the current recovery button. Let the driver turn around. Missing a gate never triggers a timed automatic recovery. When the driver presses `Recover`, choose a validated position before the required gate on the correct level, using a fallback if the spot is occupied. Preserve progress and keep the clock running. If the car cannot be placed safely, wait for a spot to clear or use an earlier `last_safe`. Recovery, history restoration, fast travel and restarts never create motion segments that count toward progress.

Update the safe position only on a confirmed part of the route where the car can be placed clear of obstacles. If the spot is occupied, choose a fallback behind it. On rejoining a session, record the result exactly once using the attempt and participant as the key.

### Rewinding a solo session

`Recover` returns one car to the road. `Rewind` restores the past state of the entire local drive. In free roam and local races, players can preview, cancel or resume from a chosen moment until the finish is confirmed. Bind these actions through the input profile. In a shared online session, a player cannot rewind the world locally.

1. **Recording.** Save state in a bounded ring buffer at the end of each step. Start with one car on the figure eight and test a target of about 10 seconds of history. Memory usage depends on the combined size of saved states, retained blocks and the number of cars. Measure on Android before choosing history depth and sampling frequency. Store states ready for restoration without requiring bit-for-bit replay of commands.
2. **Completeness.** Include poses, velocities, wheels, suspension, drivetrain, assist state, contacts and solver state, participants, bot plans, traffic, random generators used for decisions, passed gates, laps, penalties, clocks, recovery points and coordinate basis. Keep the immutable map and race overlay by reference to their revision. Notify camera and audio of the discontinuity. Test restoration separately during a slide and during contact between car bodies.
3. **Preview.** Pause the local simulation. Show history in reverse without a negative physics step or repeated impact sounds. Only visuals may be interpolated between saved states. On exit, show the exact selected moment. Canceling resumes the original run.
4. **Resuming.** Check that the required chunks are present before restoring. At a step boundary, restore the entire session, truncate the future in both history and the run recording, change `Epoch` and clear stale commands, background responses and interpolation. Read the current controller axes again. `AttemptId` stays the same. The rewind-used flag survives subsequent rollbacks. Never roll back results that have already been published.

The proposed rule, pending testing, is to mark attempts with a confirmed rewind separately from clean times. Canceling a preview preserves the category. Fast travel, restarting and changing world version each start a new history.

### States and cancellation

```text
FreeDrive → Resolving → Preparing → Staged → Countdown → Racing → Results
    ↑            └──── cancel or fail ──────┘                  ↓
    └──────────────────── Returning ←──────────────────────────┘
                       Results → Preparing   (restart)
```

In `Resolving`, show missing districts and download size. In `Preparing`, pin the required versions and warm up the data. In `Staged`, assemble the temporary layer separately from the base map. At a step boundary, activate the graph, obstacles, signs, starting positions and rules atomically under one overlay ID. Readiness acknowledgements for the start profile in section 10 must all belong to the same generation. Wait for them before starting the countdown.

Cancellation is also possible during the countdown and the drive. Every intermediate stage shares a cleanup path. Stop the attempt, undo traffic and graph changes, remove temporary colliders and course graphics, restore original road access and release references after the last reader finishes. A restart may retain validated blocks and reuse the same overlay without reinserting it. It must assign a new attempt ID, clear the timer, set new positions and reset the gates.

<a id="preload"></a>
## 10. Loading a course before the start

**Every run gets a complete list of chunks in advance.** For courses that fit in memory, load and pin the entire working set. For longer drives, store the full set on the device and bring it into RAM in parts. Chunk size, visual quality and the streaming plan are independent of competition rules.

### Building the plan

1. Sweep a strip along the route using the actual road width plus a margin for shoulders. Add the start, runoff, recovery points, intersections, possible deviations and contact boundaries. For Gates and Mixed, include the entire permitted area with detours, accounting for active closures. Test chunk areas for intersections with geometry, including narrow diagonal slivers and neighboring seams. Route points alone are insufficient.
2. Add distant views, regional joins, adjacent layers, shared models, materials, sounds, temporary obstacles and dependencies. Separate mandatory physics, minimum visuals and quality enhancements. Traverse dependencies transitively. The compiler stores geometry references. The client verifies them and resolves them into blocks from its release.
3. Save a deduplicated block list and a separate index of usage intervals by distance along the route, including repeat occurrences. Reuse geometry on subsequent laps. Account for crossing the finish line on a circuit and an instant restart at the start of a sprint. In Gates and Mixed, also predict reachability along accessible side routes.
4. Check the integrity of the installed set and retain its version on disk until exit. Trust the index of previously verified blocks only if versions match and storage is in an approved state. Download missing parts before the start with the player’s permission. If the player declines, show the event as unavailable. During the run, the map requires no internet connection.
5. Compute a separate physics window for each active participant and a view for each local camera. Ghosts require no colliders. Allow for the possible gap between the leader and the last bot. Merge overlapping windows. If the selected number of opponents is unsupported, report this before the start. Never change the field of a ranked race automatically.
6. Retain each participant’s `last_safe` area, approach to the active gate and fallback point, even if a detour takes them far from the last gate. Keep physics shapes ready, along with minimum visuals for a car tracked by a local camera. Prepare new points before releasing previous ones. Account for separate windows and their brief overlap when computing the peak. Shapes can be kept outside the active physics region for quick attachment.
7. Include memory for history and the data needed to resume driving after a rewind. Give priority to retaining the driving surface along the recent path. If a required block is only on disk, load it before resuming and show preparation progress. When memory is scarce, shorten the available history first while keeping mandatory movement and recovery windows.

### Memory and timing admission checks

```text
peak = fixed game footprint
     + unique pinned CPU and GPU resources
     + maximum simultaneous old and new blocks beyond the pinned set
     + concurrent decompression, temporary copies and GPU transfer
     + safety margin
```

Count actual allocations. On unified memory, count one shared allocation once and two distinct copies twice. Check the overall peak and the separate limits for physics, graphics and temporary memory. The reserve from section 14 is already part of the overall budget. Use decompressed block metadata and factors measured on the specific device. Archive size cannot predict peak memory.

| Mode | In memory before the start | Changes on the course |
|---|---|---|
| `Full` | The entire selected working set for all chunks, graphics at the required quality, shapes and overlay | Visibility, selection of a ready LOD and the active subset of colliders. Normal driving requires no rereads of route blocks |
| `Windowed` | Full course index, lightweight shared data, start, pinned recovery windows and critical resource windows with a margin. All physics geometry if possible | Read the next window ahead, overlap it with the old one and retain data until the last consumer finishes |
| `Unavailable` | A reliable start cannot be guaranteed | Explain the reason and available actions. Keep the countdown disabled |

Try Full first at the selected quality. If it fails, evaluate Windowed and the load during the heaviest transition. If resources are insufficient, reduce resolution and visual detail within the profile. Reject the start if the critical minimum cannot be retained or the deadline for the next window cannot be met. The following readiness profiles apply to both modes.

- **Core, bot and server.** Validate rules, graph, physics shapes, starting positions and recovery points. Real-time operation requires positive time slack. An uncapped test run can wait for reads between steps without advancing the game clock. There are no graphics dependencies.
- **Game client.** Mandatory visible objects and graphics pipelines must also be ready. A local session waits for both sets of acknowledgements. In future, a network client will send a readiness marker for the agreed version and the server will schedule a common start according to session policy. The server itself creates no GPU resources.

In the absence of measurements, use a conservative profile and flag the unverified estimate for the developer.

Under sudden memory pressure, release distant scenery and, if necessary, switch from Full to Windowed if the admission checks still pass. The next fallback is a safe offline stop until critical data is restored. A system stop freezes the local clock and marks the run as interrupted for strict scoring. Ordinary recovery on the course keeps the clock running. In network play, prediction stops for the affected client and the server continues the session.

### Two reference calculations

For comparison, take a full 7 × 7 square window around each centerline chunk, 250 m per chunk, 0.75 MB on disk and an assumed expansion factor of 5. This is a load model for comparing strategies. In practice, layers have different ranges and there are shared resources, starting positions, side branches and temporary copies.

| Route | Unique chunks including margins | Disk | After decompression |
|---|---:|---:|---:|
| Square 4 km circuit, 1 km sides, corners at chunk centers | 16 on the centerline, union of windows 11 × 11 = 121 | 90.75 MB | 453.75 MB |
| Straight 100 km sprint from cell boundary to cell boundary, 400 centerline segments | (400 + 6) × 7 = 2,842 | 2,131.5 MB | 10,657.5 MB |

The tenth lap of the circuit still uses the same 121 unique chunks. The circuit is a candidate for Full once other costs are included. For the sprint, the estimated decompressed size alone exceeds the budget several times over. Preparing before the start reduces the risk of stalls. Only measurements on hardware can confirm the quality of the result.

<a id="authoring"></a>
## 11. Authoring tools and daily races

A person traces a route on the map or saves a drive. An agent receives a request such as “From Akihabara to Asakusa, about three minutes, a wide start, two interesting braking zones and no expressway.” Both have the same operations for finding roads, routing, placing gates and validation. A JSON description with fixed fields and a schema of permitted values is enough to start.

| Event contents | Example purpose |
|---|---|
| Author, version, name and type | Sprint or circuit with a lap count |
| References to road segments and the driving layout version | Unambiguous level selection at an interchange |
| Starting positions, direction, gates and finish | Prevent accidental crossings from a neighboring street |
| Permitted barriers and signs | Placed only within the event, with checks on drivable width |
| Car class, traffic, time of day, rules | Comparable runs and results |
| Dependencies and report | Required districts, which bot performed validation and which physics it used |

One compiler resolves references, adds standard barriers and produces a small data package. Built-in objects suffice without downloadable executable code. Limit sizes, object counts and permitted resources. The client also validates locally imported packages. A new course should take up far less space than the city.

### A recording-based opponent with physical contact

Keep the three uses of data distinct. A ghost plays back a trajectory without a physical body. Rewind stores a short history of the local session. A rival uses the recording as a driving reference and remains a normal physical race participant.

- **Reference.** For a compatible race revision, save the path along directed segments, recording the pass number, lateral offset, speed and pedal positions by distance. Cut out discontinuities from recoveries and sections discarded during rewind. If only ghost poses are available, we can estimate the line and pace. Such a recording cannot tell us the exact brake input.
- **Control.** The bot targets the nearest valid segment of the current branch, considering the level and expected gate. It selects a point ahead and adjusts speed and steering from the current state. Throttle, brake and steering move the car through the same physics as the player’s car. The recording never forces a position or velocity.
- **Contact.** If the line is occupied, the bot goes around or yields. After an impact it stabilizes the car, reverses and turns around if necessary. It finds an accessible path to the next mandatory point without skipping gates. Once back on the line, it resumes from the distance reached, even if the original recording is far ahead.
- **Fallback.** When the reference lacks a usable section, switch to ordinary road-following control. If trapped, use the same safe recovery conditions and penalties as the player. For validation, compare braking points on a clean lap and test the ability to finish after an impact.

### Daily selection

1. The agent defines the character of the race. The search algorithm proposes options based on length, curvature, slopes, width, number of straights and recent repeats. The agent selects and edits the options.
2. Graph validation rules out gaps, closed segments, incorrect levels, impossible U-turns, open-ended circuits and starting grids inside walls. Geometry checks look for floating gates, narrow spots and shortcuts.
3. The bot plans a line and speed profile based on curvature, braking distance and grip, then drives with the shared physics and no graphics. Try cautious and fast driving styles, different starting positions and small errors on corner entry. Test recovery after leaving the road.
4. Compare duration, fraction of time at full throttle, repetitive corners, collisions, missed gates and spread of times. A successful bot run establishes passability only for the conditions tested. Assess appeal using voluntary player ratings, restarts and repeat runs, accounting for difficulty.
5. Publish one to ten validated races if there are enough good options. The player sees available events separately from those that require a region installation. A downloaded selection works offline. Pin a specific event version to give everyone the same daily challenge.

As an example of test cost, 30 candidates × 3 styles × 2 cars × 3 minutes = 9 hours of simulation. If a headless run achieves a speedup of 5 on each of four parallel processes, the lower bound is about 27 minutes plus preparation. Measure the actual speedup. Consider training a neural network if a conventional controller falls short.

The agent and editor share one library of operations. They can find segments by criteria, build alternatives, match a recording to a road, define rules, compile, estimate loading cost, validate and export locally. `racectl` accepts files and also returns a structured report with the world version, errors by coordinate, times and metrics. Keep automatic publication as a separate authorized catalog operation. The daily selection run key includes the day, region and challenge revision so retrying after failure cannot duplicate events. The game runs without an agent.

<a id="android"></a>
## 12. Graphics, input and the Android lifecycle

### Frame

1. The main thread handles platform events, sends input and receives a pair of snapshots. Interpolate only within a single continuous trajectory. Update the camera separately and reset it on recovery or a generation change. Never feed an interpolated pose back into physics.
2. Transform visible chunks into the camera basis, cull outside the view and choose the level of detail by screen size with separate thresholds for switching in each direction. Combine distant buildings into city blocks. Group repeated windows, vending machines, trees and streetlights by model and material. The builder generates static bounds. Moving cars and the event overlay update separately.
3. Accept prepared resources within the byte and time budgets. Prioritize the road surface, signs, gates and barriers, then details. Use shared atlases and material sets. Create new graphics pipeline variants required for the course before the start. Unloading a model must preserve the validity of frames already submitted to the GPU.
4. The baseline uses direct lighting with a limited number of lights, baked local shadows, separate sky and fog, and emissive signs. Draw opaque surfaces before glass and effects, then draw the UI. Improve shadows near the car and reflections only after measuring. On the mobile profile, monitor overdraw and intermediate buffer sizes.
5. After submitting commands, retain references until the last work using them completes. In [wgpu Queue](https://docs.rs/wgpu/latest/wgpu/struct.Queue.html#method.on_submitted_work_done), the completion signal only marks resources as ready for reuse. Drive processing through submit or a non-blocking poll. On device loss, stop handing out old resources, recreate mandatory objects from the cache and only then resume presentation.

### Platform

| Event | Client behavior |
|---|---|
| First launch or resume | Create a surface after Resumed once its size is nonzero, check the format, restore critical resources and re-establish the real-time baseline |
| Suspended | Release all Android surfaces before returning from the handler, neutralize input and pause the local drive and audio. Repeated notifications are safe |
| Foldable display, rotation, zero size | Update only size-dependent buffers and UI layout. Skip drawing at zero size and keep the world contents intact |
| Second display disappears | Return navigation and actions to the main display without restarting the session |
| Low memory or heat | Assess headroom, cancel scenery, reduce expensive effects and map update frequency, lower resolution or switch to 30 fps. Preserve physics |
| Process loss | Load the last completed save and verify versions. Never rely on a final shutdown callback |

The platform adapters follow the [winit lifecycle](https://docs.rs/winit/latest/winit/application/trait.ApplicationHandler.html#tymethod.suspended), [Android Presentation](https://developer.android.com/reference/android/app/Presentation) and [Android memory monitoring](https://developer.android.com/games/optimize/memory-monitoring) guidance. Detect a second display as a device capability. Verify actual access on Thor. Prefer a lightweight flat map that updates infrequently without rendering the city again.

Normalize controllers, keyboard and touchscreen to a common set of axes. Check independent analog triggers, dead zones and focus loss on real devices following the [Android recommendations](https://developer.android.com/games/sdk/game-controller/testing_controller). Preserve timestamps until command acceptance. Engine and tire audio read parameters from snapshots. Trigger one-off impacts and vibration by event ID to prevent a correction from repeating the effect.

<a id="online"></a>
## 13. Compatibility, ghosts and future networking

### What must survive updates

| Identifier | Purpose |
|---|---|
| `EventId` and immutable revision | Subscribe to a race and replay the exact release selected |
| `PackHash` and `WorldRevision` | Check bytes and the compatibility of the installed set of blocks |
| `CompetitionKey` | Separate leaderboards by competition conditions |
| `AttemptId + PlayerId` | Record a result once and retry submission when the connection returns |
| Format versions | Migrate saves, events, ghosts and later the network protocol independently |

Compute `CompetitionKey` from canonical values for the route, gates, accessible area and all permitted shortcuts, surface and grip, obstacles and overlay, physics and assists, vehicle eligibility rules and gameplay characteristics, traffic, conditions, time step, contact with opponents, and policies for rewind, recovery and penalties. If a class shares a set of cars, pin the revision of the list and the class parameters. For strict comparisons, disable random traffic or give it a separate category. Keep conditions that cannot be compared fairly on separate leaderboards.

Repackaging, palette changes and a new street outside the race area preserve the key. Moving an invisible collider inside the area changes it. When a ramp changes, use a reverse index to find dependent events, recompile them and validate them. Show unavailable revisions in history without silently substituting a new course.

### Three independent layers

**Catalog.** Provides the list and versions of events, dependencies and small packages. The client can import them locally. Installation, recording a run and free roam all work without the service. Network failures leave local records intact.

**Results and ghosts.** Record time, position with chunk address, orientation, trajectory discontinuities and the conditions key. In the header, store the source grid parameters, including spacing, global reference and transform version. After repartitioning the map, restore positions through global coordinates. At 20 samples/s and an assumed 32 bytes per sample, 180 seconds takes 115,200 bytes excluding the header. Interpolate by time and jump at discontinuities. Ghosts have no mass, never activate triggers and create no physics window. An incompatible version remains available as a historical recording without counting on the current leaderboard. Distinguish local results, submitted times and server-confirmed results. A submitted trajectory alone cannot establish fair play. For debugging, record input and reference states separately.

**Real-time shared driving, a longer-term goal.** The client and server agree on the protocol, session area, available gameplay packages and vehicle parameters. The server holds the graph and physics shapes, accepts only permitted actions and confirms progress. For free roam, check region availability before entry. The first network test may be limited to a group on a single course with contact between participants disabled. Network transport, a server fleet and matchmaking remain future work.

- Include a sequence number and target step with input. Check ownership and reasonable ranges. Handle late and duplicate commands explicitly. Deliver session changes, race starts and finishes with acknowledgement. Stale snapshots can be discarded.
- The local driver immediately sees a prediction for their car. The server returns the step, acknowledged command number and full state for correction. The client restores the baseline and replays a short sequence of unacknowledged commands if the necessary geometry is present. Smooth out visual errors while preserving actual physics and scoring. Request a full snapshot if the divergence is large. See [client-side prediction and server reconciliation](https://www.gabrielgambetta.com/client-side-prediction-server-reconciliation.html).
- Display other participants using a small snapshot buffer. For distant groups, transmit only significant changes and nearby objects. If mandatory data is missing, stop local prediction and synchronize. The server continues without waiting for one player’s window to recover.
- After a disconnect, resume with full synchronization. The last throttle input cannot remain active indefinitely. When control is lost, the server activates safe behavior. Define specific timeouts and network scoring rules before implementing networking.

**Network physics does not require determinism.** A shared step size makes tuning and comparison easier, but the game never relies on exchanging input alone to produce bit-for-bit agreement between machines. Confirmed state corrects discrepancies. In physics tests, compare measurable quantities within agreed tolerances.

<a id="budgets"></a>
## 14. Budgets and measurements

All figures below are hypotheses to test. The full Tokyo and Honshu rows illustrate the cost of the original 1:1 concept. Size the authored region from the cells it actually needs. MB and GB are decimal units. Source map archives and game packages differ in size. Assume a 250 × 250 m cell, giving 16 cells per km². The figures include packaged local data for roads, buildings, surroundings and simplified representations. Account separately for shared models, audio, textures, UI, temporary update space and the game itself.

To see how the middle estimate per km² is derived, assume 1,000 buildings × 4 KB of local shapes and façade descriptions, 20,000 repeated objects × 32 bytes, 4 MB for roads with collision data and 3.36 MB for everything else. This totals 12 MB. The breakdown is illustrative and serves to test the idea. If each house contains 50 KB of unique geometry, buildings alone will take 50 MB. This is why shared façade modules and measurements matter.

| Area | 0.25 MB/cell | 0.75 MB/cell | 2 MB/cell |
|---|---:|---:|---:|
| 1 km² | 4 MB | 12 MB | 32 MB |
| Three sites of 500 × 500 m each | 3 MB | 9 MB | 24 MB |
| 10 km² | 40 MB | 120 MB | 320 MB |
| [Tokyo’s 23 wards, about 628 km²](https://www.english.metro.tokyo.lg.jp/w/000-101-007591) | 2.51 GB | 7.54 GB | 20.10 GB |
| [Honshu, about 228,000 km²](https://www.gsi.go.jp/KOKUJYOHO/MENCHO/backnumber/GSI-menseki20260101.pdf#page=95) at uniform density | 0.91 TB | 2.74 TB | 7.30 TB |

Consider an illustrative calculation for Honshu with varying density. Suppose 85% of the area needs 0.25 MB/km² for terrain and sparse scenery, 12% needs 2 MB/km² and the remaining 3% needs 12 MB/km². This hypothetical distribution tests sensitivity without estimating the actual urban share. It gives about 185 GB. Doubling the data density everywhere brings the total to 370 GB. The unit of installation is a district, metropolitan area or connecting route of interest to the player.

### Requirements at speed

250 km/h ≈ 69.4 m/s. The car travels 250 m in 3.6 s. With a 7 × 7 square of cells around it, moving along the grid adds a strip of seven cells in that time. On a diagonal, average throughput rises by a factor of about 1.41. The middle scenario requires about 1.46 MB/s along the grid, and the heavy scenario about 5.5 MB/s on a diagonal. At 300 km/h, a 500 m margin gives six seconds.

In the middle scenario, a 49-cell window takes 36.75 MB on disk. Assuming an expansion factor of 5, this already takes 184 MB before extra copies. Measure peak decompression and GPU transfer loads when several cells change at once. The test setup needs a tunnel exit into a dense city block, a sharp U-turn and fast travel. Average read speed alone is insufficient.

### Handheld budget

The assumed primary device is the [AYN Thor Max, Snapdragon 8 Gen 2, 16 GB](https://www.ayntec.com/products/ayn-thor). Compare it with Galaxy S23 Ultra and Z Fold7. Start with a target of 60 fps at an internal resolution of 1280 × 720, drawing the UI at display resolution. This is 44% of the pixel count of 1920 × 1080. The 30 fps profile keeps the same physics. If Android grants access to a second display, use it for a flat map and events with infrequent updates. The game is fully functional with one display.

- At 60 fps, each frame has 16.67 ms. Preliminary independent limits for overlapping work are 10 ms on the CPU critical path and 14 ms on the GPU. Within the CPU allowance, try to fit two steps for the player’s car and nearby physics into 3 ms. Measure synchronization delays too.
- Test a game memory limit of 2.5 GB, including shared CPU/GPU resources without double counting. The initial allowances in MB are 700 for materials and textures, 500 for geometry, 300 for simulation and the map, 250 for frame buffers, 250 for audio, UI and miscellaneous costs, and 500 for loading and reserve. Revise these based on actual usage.
- Compare runs of the same drive recording after 30 minutes of play. Record p50/p95/p99 frame times, long stalls, heat, battery drain and peak memory. Test pause, surface loss, display changes and recovery. See [Android power recommendations](https://developer.android.com/games/optimize/power).

The main unknowns for refining the estimates are bytes per km² after building three different streets, peak memory while crossing cell boundaries, frame time after warm-up and the driver’s subjective assessment of the car in one difficult corner.

### Diagnostics

For each frame and step, record duration and accumulated backlog. For each request, record queue time, read, decode, physics activation, GPU readiness, predicted deadline and byte count. For each attempt, record preparation time, mode, peak simultaneous holds, critical misses, recovery and reasons for rejection. Correlate records by generation, attempt ID and block key. Keep a bounded ring log in the standard build. Support local report export. Leave external telemetry transmission disabled by default.

For each recording under comparison, specify the device, OS version, graphics profile, world and vehicle versions, and whether the cache was cold or warm. Compare time until the player can first drive, input latency, p99 frame time and number of stops. Require zero steps without a supporting surface, zero false scoring events and no accumulation of retained references. Assess performance separately from functional correctness.

<a id="tests"></a>
## 15. Validating the design before expanding the world

**The smallest in-house world for the repository** is a figure eight with a bridge over another street, a shared segment, a side exit through a parking lot, a chunk boundary on a bend, a slope and a temporary district boundary. Tests also include a long synthetic corridor that reuses several types of blocks. The checks require no downloads of Japanese maps.

| Test | Acceptance criterion |
|---|---|
| Dependencies | Headless execution uses no graphics, audio engine or Android. The client build excludes the GIS importer |
| Generation | Varying task order, clean builds and incremental builds produce identical artefacts for identical inputs |
| Two cars in one process | Independent commands, progress and recovery for both cars. Switching cameras leaves collisions and results unchanged |
| Step and input | At 30, 60 and 120 fps, the same stream of commands by step produces comparable motion within tolerance. A single button press is preserved |
| Physics | Test a hairpin, curb, thin barrier, braking on a seam and shifting the local origin inside a gate. No tunneling, pose jumps or false laps |
| Six race combinations | Sprint and circuit with each restriction mode. Test reversing, two gates in one step, a missed gate, passing underneath, leaving the boundary and crossing the finish in one step in both orders, and recovery |
| Missed gate | The warning leaves the car in place. Both turning around and pressing the recovery button let the driver pass the same gate without extra credit. In Mixed, test a blocked approach to a gate |
| Cutting a corner | The same line is valid in Closed and requires returning to a gate in Mixed. An invisible check must allow a legal shortcut |
| Rewind | Rewind across a gate, an impact, a chunk boundary and a lap change. Speed and participant state are preserved. The discarded future disappears. Canceling leaves the attempt outcome unchanged |
| Rival with physical contact | Push the bot off its line, block its path and spin it 180°. The bot recovers without snapping to the recorded pose or skipping gates |
| Closure error | Detect a conflict on a repeated segment and a loophole through a parking lot before publication |
| Full and Windowed | Identical rules and key. Retain a supporting surface during a long detour between gates with recovery to the last safe point and when a bot pulls away. Laps and restarts cause no memory growth |
| Load control | Slow reads, a stalled decoder, a full queue and low memory lead to graceful degradation or an explicit stop before an unsafe step |
| Cancellation and fast travel | Cancel at each stage, then start another race. Old data never reappears. No barriers are duplicated and no references leak |
| Delivery failures | Interrupted transfer, corrupt block, unknown schema, mod conflict, restart during installation. The previous version remains available |
| Compatibility | Changing an advert preserves scoring. A ghost follows the same line after chunk repartitioning. A grip change on a detour creates a new key. Duplicate finishes produce one record |
| Android | Rotation, controller loss, backgrounding, repeated resume and loss of the second display. No stale throttle input or oversized time step |
| Future network port | A local test proxy delays, duplicates and reorders messages. Stale states never overwrite a newer result |

Automate checks for formats, builds, the graph, simulation, invalid data and queue contracts. Run a separate performance profile on devices. Handling and district recognisability require a live comparison with a player. A successful bot run cannot settle those questions.

<a id="decisions"></a>
## 16. Decisions to validate

| Decision | When to revisit |
|---|---|
| One process, local host, common session contract | When adding shared driving, move the authority to a server application and keep the command model |
| One physics region and one writer | If participants move beyond the radius of acceptable precision or measurements show the step budget is exceeded |
| 250 m, 7 × 7 window as the baseline experiment | Compare 125, 250 and 500 m on the same recording by peak memory, read count and activation delays |
| Custom renderer using wgpu | Justify further complexity by profiling a specific frame |
| Mod data without executable code | If a schema extension cannot express real editor use cases, design isolation separately |
| Separate services later | The offline client tests the complete gameplay loop using local files. Add the catalog first, then results and only then a shared session |

### Test sequence after approval

The [development plan](PLAN.md) describes the sequence of playable builds and the conditions for moving forward. The first opportunity to drive comes before implementing races and building real districts.

1. Prepare contributor guidelines, Git and the Rust workspace. Demonstrate the same scene on PC and Android with working controls and correct recovery after a pause.
2. On our own test section, check one car, a local host, independent control for two participants and a headless bot run. Compare cornering feel with the agreed criteria.
3. On the same section, implement the six race combinations, closure validation, the loading plan, failure scenarios and ghost recording. This tests the boundaries before costly city preparation.
4. On three different sites in Japan, measure data density, generation quality, throughput and heat. Record actual budgets, then expand the districts and catalog.

The open repository should contain source code, schemas, checks and a tiny in-house test section with an exit ramp, bridge and intersection. Manage full extracts, derived map databases and district releases separately and list licenses by source. To contribute, it is enough to check a small section and rebuild its neighbors. The code is published on GitHub under GPL-3.0-only. We choose distribution terms for models and geodata separately.

Decisions about the network transport provider, final penalty values and acceptable physics discrepancies can wait until we have a concrete, measurable task for each. They do not block validation of the core code structure.
