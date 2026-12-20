# Offline handling comparisons

Replay a private drive on an unbounded plane with Japan Horizon’s four-wheel vehicle model. The Rust tools run without a renderer, a connected game, a controller or a debug session. The optional HTML reports use Python 3.9+ with the standard library and open offline.

## First comparison

Build from the repository root. Record with [jh-drive-log](../drive-log/README.md) using `--trajectory` for positions, car identity and four wheel speeds. The default 15-column and `--dynamics` 30-column logs also work. Keep source data, manifests and results in a private directory such as `.tools/drives` outside version control. The receiver writes to its working directory.

```sh
cargo build --locked -p jh-drive-log -p jh-physics-lab
mkdir -p .tools/drives
target/debug/jh-physics-lab inspect .tools/drives/run.csv
```

Replace the example file and times with one uninterrupted window shown by `inspect`. Times are milliseconds on the file’s `t_ms` clock. The printed pedal intervals indicate more than 5% input for at least 500 ms, or 50 ms for the handbrake.

```sh
target/debug/jh-physics-lab replay .tools/drives/run.csv --car b600 \
  --segment 1 --start-ms 3000 --end-ms 10500 --out .tools/drives/launch
python3 -B tools/physics-lab/plot.py .tools/drives/launch
```

Open `comparison.html`. On charts comparing two runs, solid teal shows the local car and dashed orange shows the reference. Use the legends to distinguish commands, responses and individual wheels. The start is the origin, right is positive and forward points up. Position and heading changes are relative to the starting body direction. A car can regain grip and keep moving away from the original straight after the yaw rate returns to zero.

- Choose a playable profile with `--car`. Options are `b600` (default), `supercar`, `suv`, `rally` and `drift`. The lab also accepts `stock` for the development reference. Use `--car rally --gravel` to test Rally AWD on loose ground. The recorded model ID and performance index help check identity. They cannot identify every upgrade or select a local car.
- Use a new output directory with an existing parent. Runs never overwrite an earlier result. Discard incomplete output if a command fails.
- Choose one continuous window of 9–900,000 ms. Omitted times extend to the segment limits. Use `--segment N` (counting from 1) when times are ambiguous.
- The default is asphalt. Use `--gravel` for all four tires or `--loose-left 0.1` and/or `--loose-right 0.1` for a diagnostic experiment. Each value sets the loose fraction under that side’s tires from 0 to 1 and stays constant as the car moves. This affects grip and rolling resistance. A 0.1 fraction does not mean 10% less grip.
- Use `--smooth` for smooth steering or `--tcs` for traction control. `--power`, `--grip` and `--steer-gain` accept diagnostic multipliers of 0.5–1.5. The summary records local settings. Check the reference assists separately.
- Both replay tools accept `--grade 0.008` for a 0.8% climb or `--grade -0.008` for the reverse direction. The default is level. Grade is rise per horizontal meter along the initial forward direction, from −0.3 to 0.3. Gravity stays downhill when the car turns. A suite case can include a numeric `"grade":0.008` field.

## Contact diagnostics

In `trace.csv`, `ref_` values come from recorded observations and `sim_` values come from the local model. Each row pairs the state at that instant with the command for the next tick. After the initial row, tire forces describe the last completed step. The report compares wheel speeds in rad/s only for axles with recorded samples. Gaps indicate missing observations.

- **Handbrake application** overlays the recorded `handbrake` command and simulated rear handbrake pressure (`sim_handbrake_pressure`, 0–1). Check rear wheel speeds to establish when the wheels lock and recover.
- **Local rack angle** shows `sim_steering_rad` before toe adjustment. Positive angles turn right. The report converts radians to degrees.
- **Acceleration** is available in the CSV only. `sim_ax_mps2` and `sim_ay_mps2` are positive forward and right in the body frame. They include tire forces, aerodynamic drag and rolling resistance, and exclude gravity on a grade.

Five more charts each show all four tires. In `sim_{wheel}_{field}`, the wheel is `fl`, `fr`, `rl` or `rr` for front left, front right, rear left or rear right.

| Field | Local quantity |
| --- | --- |
| `load_n` | Normal load including downforce, in newtons |
| `slip` | Signed longitudinal slip ratio. In forward travel above 4 m/s, −1 indicates lock and positive values indicate wheelspin. |
| `slip_rad` | Lateral slip angle in the wheel frame, in radians. The chart shows degrees. |
| `forward_n` | Force on the car along the body, positive forward, in newtons |
| `right_n` | Force on the car across the body, positive right, in newtons |

Both slip calculations use at least 4 m/s for the magnitude of the wheel’s forward speed in the denominator. Interpret slip near a stop with care.

Earlier traces without `sim_handbrake_pressure` still render the original charts. When that field is present, the plotter also requires the rack angle and all 20 contact fields. Replay the source log into a new directory to add the diagnostics to an older comparison.

## Keep a repeatable set

Save a JSON list beside the logs, for example in `.tools/drives/cases.json`. Paths are relative to the list. Names must be unique, start with a letter or digit and use ASCII letters, digits, underscores and hyphens. Optional `ordinal` and `pi` must match the source. Omit those checks for formats that lack the fields.

```json
[
  {"name":"launch", "file":"run.csv", "car":"b600", "segment":1, "start_ms":3000, "end_ms":10500, "pi":600},
  {"name":"lift", "file":"run.csv", "car":"b600", "start_ms":11000, "end_ms":15000}
]
```

```sh
python3 -B tools/physics-lab/suite.py .tools/drives/cases.json --out .tools/drives/baseline
```

Open `baseline/index.html` to compare cases and follow links to the individual plots. The suite uses default tuning. Each case can specify `"surface":"asphalt"` (default) or `"surface":"gravel"` for all four tires. The surface in the index describes the simulation. Choose it from the driver’s notes and keep mixed transitions separate. Rebuild after a physics change, repeat with a fresh output directory and check reserved runs as well as the ones used for tuning. Pass `--bin PATH` to select a different lab executable.

## Replay gamepad axes

`jh-pad-lab` uses the client’s [gamepad mapping](../../crates/model/src/lib.rs) and vehicle integrator at 120 Hz. **Use `--progressive` to match the game’s default CURVE setting.** For compatibility with earlier comparisons, `jh-pad-lab`, `pad_suite.py` and `pair.py` all use LINEAR when you omit this flag. Half stick travel gives a `steer` command of 0.20 in CURVE and 0.50 in LINEAR. Triggers and the handbrake work identically. The car’s own steering response follows this mapping.

Each CSV row specifies elapsed microseconds, horizontal stick (−1 left to +1 right), right trigger and left trigger (0 to 1), and the handbrake button (0 or 1). Include a final row to set duration. Keep time nondecreasing and at most 900,000,000 µs. Each tick uses the last sample at or before that instant. Equal timestamps use the last row. Before the first sample all controls are neutral.

```csv
t_us,x,rt,lt,a
0,0,0,0,0
500000,0.5,0,0,0
1000000,-0.5,0,0,0
1500000,0,0,0,0
2000000,0,0,0,0
```

Save this as `.tools/drives/pad.csv`. The first two commands compare the same input in CURVE and LINEAR. The third generates its own inputs for five cars and eleven maneuvers starting at 25 m/s. It checks mirror symmetry and measures turns, reversals, ramps, throttle and handbrake release at 300, 600 and 1000 ms.

```sh
target/debug/jh-pad-lab b600 .tools/drives/pad.csv .tools/drives/curve.csv --speed-mps 25 --progressive
target/debug/jh-pad-lab b600 .tools/drives/pad.csv .tools/drives/linear.csv --speed-mps 25
python3 -B tools/physics-lab/pad_suite.py --out .tools/drives/pad-suite --progressive
```

The trace pairs the command at time *t* with the state just before its application. Compare `x`, `steer`, `rack_rad`, `yaw_rate_rad_s` and `heading_rad + beta_rad` in that order. Right is positive. At low speeds the direction of travel is unreliable. Wheel fields cover angular speed, longitudinal slip, slip angle, load, compression and longitudinal and lateral forces. Acceleration channels follow the vehicle's tire and drag diagnostics and exclude gravity. Files must be new.

## Compare two clocks

For paired capture, log gamepad and [trajectory](../drive-log/README.md) samples at one receiver. Add `win_us` (monotonic controller source microseconds) to the gamepad columns above. In this recording **only**, `t_us` is arrival time from the same origin as telemetry `received_ms`. The reference clock is `t_ms`. Separate recordings with unrelated arrival origins cannot be paired. Keep one uninterrupted take per file.

```sh
python3 -B tools/physics-lab/pair.py .tools/drives/controller.csv .tools/drives/trajectory.csv \
  --car b600 --out .tools/drives/paired --start-ms 2000 --end-ms 6000 --progressive
```

Bounds are on the estimated common receiver timeline. Omit both for the whole overlap. Optional `--ordinal` and `--pi` check the vehicle. Use `--gravel` or `--grade` for the entire run. Begin straight or at rest. Only initial speed carries over. The local gearbox, tire state and steering evolve independently.

The tool orders timestamps, keeps the final duplicate and estimates each clock offset from the second percentile of arrival minus source time. It never adjusts offsets to match steering. Different transport delays can bias that estimate. Check the clock drift, spread, gaps and warnings before interpreting timing. Gaps over 100 ms on the pad or 250 ms in the game invalidate the selected interval. Split paused or discontinuous recordings first.

- `input.csv` contains the cropped source-timed controller samples. `local.csv` contains all simulation ticks.
- `paired.csv` matches each reference frame with the preceding or simultaneous simulation tick. Course is relative to the starting body heading and blank below 2 m/s.
- `summary.json` records the local `stick_response` (`progressive` or `linear`), timing diagnostics and command errors over frames where either signal exceeds 1%. A missing active error means there was no usable activity. Check that both signals respond before inferring anything about the input mapping.
- In `pulses`, each channel arms at or below 25% and triggers at or above 50%. Steering uses separate left and right channels. The tool pairs only unambiguous crossings within 250 ms. The bounds bracket reference crossing time minus local command crossing time using the neighboring samples. They exclude clock offset uncertainty. End-to-end controller latency requires an independent clock reference.

## Measure steering onset

For `--trajectory` recordings run `python3 -B tools/physics-lab/turns.py run.csv > turns.csv`. The output identifies the segment and game time of each candidate. It requires at least 250 ms of straight approach with low rotation and slip. The first command over 5% starts the clock at 36 km/h or above. The driver must reach at least 25% within 250 ms and hold that level for at least 100 ms. A reversal during the next second removes the candidate. Analyze slaloms separately by replaying the whole sequence.

The CSV reports signed yaw rate (degrees per second), sideslip (degrees) and change in the direction of travel (degrees) at 300, 600 and 1000 ms. Right is positive. Course change combines the unwrapped change in heading with the change in sideslip. `held_ms` measures the first uninterrupted interval at or above 25% within the first second. `mean_steer` and `mean_gas` are time-weighted magnitudes. The brake peak and handbrake flag help separate ordinary steering from braking. Check the trace before treating two attempts as matched.

## What to drive

Use the [five-car driving session](../../docs/physics/DRIVES.md) for the common passes and profile-specific exercises.

Use a dry, clear straight. Keep the same car, tune and assists. Note weather, surface and the input device next to the log. Include two seconds at rest or a settled straight approach. Record at least one repeat.

1. Accelerate from rest past 100 km/h with centered steering. Repeat in the opposite direction on the same strip and at partial throttle. Compare yaw, lateral offset and wheel speeds before the first correction. A reversal relative to the driver can indicate a road effect.
2. Release the throttle at a steady speed, then try a separate straight braking pass. Compare speed loss before reverse engages.
3. From a straight approach, hold a shallow turn, apply power, release and recover. Repeat with a short handbrake pull. Compare turn onset and recovery before interpreting larger path differences.

## Reading the results

The lab sorts late packets within 250 ms, keeping the last sample per timestamp. It separates changes in known vehicle fields, larger clock reversals, receiver pauses over 500 ms, game gaps over 100 ms and implausible changes in position. These checks cannot detect every rewind, impact or road transition. Review the warnings and the actual plots.

The local car starts with the measured scalar speed, straight wheels, its own initial gear, RPM and suspension state. A moving start can therefore have a transient. The solver runs at 120 Hz. Each row in `trace.csv` shows the state and command at that instant. The latest available steering and pedal values drive the next tick. Sensor readings interpolate between observations. The last row is the last complete tick in the requested window. The simulation receives no later corrections.

`jh-physics-lab replay` divides signed steering by 127 and throttle, brake and handbrake by 255. These commands bypass stick response and gamepad dead zones, so `--progressive` applies only to the raw gamepad tools. The recorded steering value cannot establish raw stick travel or road wheel angle. The local automatic transmission chooses its own gears. A steering correction that worked on the recorded path can increase the error once the paths diverge.

The 57-column log uses recorded world positions and body heading. Older paths integrate local velocity and yaw rate, accumulating drift. The simulation omits banking, grade changes, obstacles and track boundaries. The height change in the report is a clue about the reference. It cannot reconstruct the road.

`summary.json` includes speed, yaw rate and horizontal path root mean square errors, plus mean absolute errors for RPM, body sideslip and individual wheel speeds. Sideslip uses the local lateral and forward velocities above a planar speed of 2 m/s. Missing measurements are blank in CSV or null in JSON. Distances integrate scalar speed. Position errors compare the two cars at the same elapsed time.

For a single standing start, the launch clock begins on a tick with more than 5% gas at or below 0.5 m/s. The first upward crossing of 100 km/h is interpolated separately for each car. Signed offset and heading at that speed use the window’s starting frame. Choose a window with one launch and no initial maneuver for this comparison.
