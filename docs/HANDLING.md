# Vehicle model

[Parameters and limits](../crates/simulation/src/setup.rs) · [Vehicle dynamics](../crates/simulation/src/vehicle.rs) · [Test scenarios](DEBUG.md)

All five playable profiles and the development coupe share one 120 Hz integrator. A [factory profile](../crates/simulation/src/presets.rs) combines the display identity and schema version with a `VehicleSpec`. Only the physical specification reaches the car. Switching the display identity alone leaves every wheel and the trajectory unchanged. A regression checks this on asphalt, gravel and mixed surfaces.

`Setup::stock()` keeps the original rear-drive coupe. Its gravel cornering and rear stiffness multipliers are one. The additional gravel steering and brake damping, wheelspin shift allowance, high-speed steering correction and powered rear grip loss are all zero.

To author a car, start from the shared defaults or a similar profile and edit its specification. `Simulation::with_setup` validates the values and keeps a copy for future budget and upgrade checks. This example changes the chassis first and then applies a player tune.

```rust
use simulation::{Drive, Setup, Simulation};

fn example() -> Result<Simulation, &'static str> {
    let mut chassis = Setup::stock();
    chassis.spec.mass_kg = 1240.;
    chassis.spec.wheelbase_m = 2.60;
    chassis.spec.yaw_inertia_kg_m2 = 1650.;
    let mut sim = Simulation::with_setup(chassis)?;
    let mut tune = *sim.setup();
    tune.spec.drive = Drive::Awd;
    tune.spec.front_share = 0.38;
    tune.spec.rear_spring = 38000.;
    tune.spec.rear_damping = 3300.;
    sim.apply_tune(tune)?;
    Ok(sim)
}
```

## Factory profiles

Each profile sets its own chassis and transmission. Front torque is the initial share before the center coupling responds to wheelspin. The wheelbase is the distance between axles and the track width is the distance between the left and right wheel centers. Track pairs list front then rear. See [chassis geometry and mass evidence](physics/CHASSIS.md) for sources, assumptions and test coverage.

| Car | Mass | Yaw inertia, kg·m² | Wheelbase | Track width | Front torque | Forward gears | Upshift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B600 AWD | 1073 kg | 1249 | 2.40 m | 1.355 / 1.345 m | 33% | 8 | 8260 RPM |
| Supercar | 1050 kg | 1797 | 2.665 m | 1.665 / 1.632 m | 34.5% | 4 | 9520 RPM |
| SUV | 2050 kg | 3996 | 2.78 m | 1.57 m | 30.5% | 5 | 4975 RPM |
| Rally AWD | 1270 kg | 1750 | 2.615 m | 1.55 m | 48% | 6 | 6600 RPM |
| Drift RWD | 1080 kg | 1653 | 2.70 m | 1.50 / 1.505 m | 0% | 5 | 9900 RPM |

These are effective values for the simulation. Torque and power are separate ceilings on the engine curve. The steering columns are the unitless `steering_response`, `high_speed_steering` and `countersteer_gain` settings.

| Car | Torque, N·m | Power, kW | Launch RPM | Rack response | High-speed range | Countersteer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B600 AWD | 533 | 440 | 5100 | 1.66 | 2.60 | 0.76 |
| Supercar | 1500 | 1500 | 5600 | 1.65 | 2.50 | 0.55 |
| SUV | 740 | 325 | 1100 | 0.95 | 1.44 | 0.60 |
| Rally AWD | 412 | 221 | 3600 | 1.55 | 1.70 | 0.72 |
| Drift RWD | 500 | 520 | 6700 | 1.45 | 2.20 | 1.13 |

The SUV uses ratios of 3.00, 1.92, 1.35, 1.00 and 0.738 with a final drive of 3.37 × 0.3876 / 0.31 ≈ 4.214.

The service brake column gives total torque. The handbrake column gives torque per rear wheel. The last three columns show the fraction of grip retained at rear lock with the lever fully applied, the gravel braking multiplier and the asphalt lateral force multiplier.

| Car | Service brake, N·m | Handbrake, N·m | Locked grip | Gravel braking | Cornering grip |
| --- | ---: | ---: | ---: | ---: | ---: |
| B600 AWD | 5227 | 2060 | 1.00 | 1.18 | 1.21 |
| Supercar | 13600 | 4600 | 1.00 | 1.00 | 1.50 |
| SUV | 19000 | 3650 | 0.90 | 1.00 | 1.22 |
| Rally AWD | 7100 | 3400 | 0.53 | 1.28 | 1.29 |
| Drift RWD | 8600 | 2850 | 1.00 | 1.00 | 1.04 |

### Braking, handbrake and wheelspin

These six unitless gains belong to the factory specification. Zero disables each effect. As gravel coverage increases, the steering and throttle adjustments fade with average coverage across the car. Lateral force adjustments fade at each wheel. [Gravel settings](#road-surface-and-terrain) control brake damping on loose ground.

| Parameter | Range | B600 AWD | Supercar | SUV | Rally AWD | Drift RWD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `brake_steering_damping` | 0–0.85 | 0.69 | 0 | 0 | 0 | 0 |
| `brake_rear_loss` | 0–0.30 | 0.14 | 0.10 | 0 | 0 | 0 |
| `lever_front_loss` | 0–0.50 | 0.40 | 0.06 | 0 | 0.12 | 0 |
| `lever_rear_loss` | 0–0.40 | 0.09 | 0.16 | 0.18 | 0.12 | 0 |
| `spin_throttle` | 0–0.35 | 0 | 0 | 0 | 0 | 0.33 |
| `spin_steering_damping` | 0–0.85 | 0 | 0 | 0 | 0 | 0.65 |

## How the parameters affect driving

| Parameters | How they work |
| --- | --- |
| Mass, wheelbase, track width, center of mass height and weight distribution | These determine static loads, load transfer under acceleration and cornering, and distances from the center of mass to the wheels. The moment of inertia about the vertical axis is set separately and also affects contact with barriers. |
| Drivetrain and differentials | FWD drives the front axle and RWD drives the rear. In AWD, `front_share` is the fraction of torque sent to the front. Differential locking on each driven axle independently limits the difference in wheel speeds by applying opposing torques. The AWD center coupling transfers torque to the slower pair. It weakens on loose ground. `coast_lock` sets the fraction retained on lift. |
| Torque, power and RPM | The shape of the curve determines available torque. The power limit caps torque at high RPM. The engine specification includes idle speed, launch RPM and redline. `pedal_curve` blends linear and quadratic throttle. `driveline_efficiency` scales delivered torque. |
| Transmission | Supply three to nine decreasing ratios with `GearRatios::new`. Spacing checks reserve 200 RPM against an immediate downshift, including the maximum wheelspin allowance for each gear. Hard braking requests a lower gear when it can accept road speed without over-revving. |
| Springs, dampers and anti-roll bar | Stiffness in N/m and damping in N·s/m are specified per wheel for each axle. The difference between left and right compression loads the anti-roll bar. Suspension reaction determines the mechanical load on each tire and the tilt of the body. |
| Aerodynamics | Downforce on each axle equals its coefficient in N/(m/s)² times forward speed squared. Each tire receives half the axle’s downforce after the suspension calculation, including on a rolling start. Suspension travel limits only the mechanical load. |
| Steering and wheel alignment | Total horizontal speed limits the available steering angle. Toe sets opposite angles on the left and right. Camber changes lateral force and grip. Caster changes effective front wheel camber when turning. Profile angles are in degrees. |
| Braking | Brake bias distributes force between the axles. The handbrake acts on the rear wheels. Lifting off the throttle leaves rolling resistance, aerodynamic drag and engine braking on the driven axles as separate effects. |

### Tire forces and drivetrain

Each wheel takes four angular substeps per chassis step. Tire load, tread speed and local motion determine how much grip remains for turning under power or braking. `spin_loss` reduces longitudinal grip at large positive slip. `front_falloff` and `rear_falloff` set the loss of lateral force at large slip angles on asphalt. A locked tire drags along its direction of travel. Each step applies tire impulses in the previous body frame and rotates velocity through the actual change in heading. A pure rotation preserves speed.

Under heavy throttle, a driven rear tire can slide along the direction of tread slip even after clutch take-up. The factory setting `spin_scrub` controls this blend from zero to one. Only the Drift RWD enables it, at 0.75. It builds from 75% throttle to full throttle. Both rear tires must spin faster than the car. Above 4 m/s, the blend builds as the slower tread accelerates from 1.75 to 2.5 times the car's total speed. Below 4 m/s the same calculation uses a denominator of 4 m/s to avoid a spike at rest. As lateral speed reaches 70–87% of total speed, the ordinary lateral sliding forces take over. This response fades on loose ground and is disabled with traction control or front-wheel drive. It leaves the clutch, gear and launch state alone.

The B600’s eight gears give approximately 66.64, 48.06, 39.38, 34.93, 32.31, 30.49, 29.23 and 28.03 RPM per km/h when rolling. `shaft_front` gives the front wheels a weight of 0.302 in the estimate of shaft speed. The commanded front torque fraction remains 0.33. These are effective parameters of the local model. Launch RPM sets the stall target during clutch take-up. Once coupled, engine speed follows shaft speed. The automatic gearbox selects its own gears during replay.

The B600 uses a driveline efficiency of 0.89. Its differential settings are `front_diff` at 0.35, `rear_diff` at 0.17 and `center_coupling` at 4.0. Its `coast_lock` retains 78% of the locking torque on lift. The Drift RWD uses `rear_diff` of 0.50. The front and rear falloff values are 0.15 and 0.14 on the B600 and 0.25 and 0.18 on the Drift RWD.

### Engine response

The throttle command `g` includes any [wheelspin adjustment](#controlling-wheelspin). The engine requests a fraction `g × (1 − pedal_curve × (1 − g))` of available torque. The B600 uses `pedal_curve` of 0.38 and the Drift RWD uses 0.385. At half throttle with the tires rolling normally, both request about 40% before boost, clutch and driveline effects.

| Factory setting | Range | B600 AWD | Drift RWD | Other profiles and stock coupe |
| --- | ---: | ---: | ---: | ---: |
| `engine_inertia_kg_m2` | 0–0.4 kg·m² | 0.13 | 0.085 | 0 |
| `boost_share` | 0–0.75 | 0 | 0.65 | 0 |
| `boost_time_s` | 0–0.8 s | 0 | 0.46 | 0 |

Each wheel has 1.65 kg·m² of inertia. At full throttle with the clutch engaged, each driven wheel also carries `engine_inertia_kg_m2 × (gear ratio × final drive)² × axle torque fraction / 2`. This slows wheelspin buildup most in low gears. The extra inertia builds over 30–95% of the normalized throttle command before wheelspin adjustment. Brake input, lever pressure and launch slip each reduce it in proportion to their value. A shift removes it and restores it with clutch engagement over 0.12 s on both cars.

Drive torque fades over the last 450 RPM before redline. With positive engine inertia, the limiter uses the higher of engine RPM and shaft RPM in the selected gear. This cuts drive as soon as a spinning axle brings the shaft to redline. The wheels can still turn faster under road forces. The gearbox checks road speed separately before shifting.

With positive `boost_share`, the boost request rises smoothly from zero to one as `g` increases from 10% to 60%. Each step closes `dt / (τ + dt)` of the gap between current boost and the request. The time constant `τ` is `boost_time_s` on buildup and 0.12 s on release. Boost scales drive torque by `1 − boost_share × (1 − boost) × (1 − stall_fraction)`. With the clutch engaged, the Drift RWD has 35% of its torque available at zero boost. At the start of [clutch take-up](#standing-starts), a stall fraction of one bypasses this reduction. Releasing the pedal cuts drive immediately even while boost decays.

### Controlling wheelspin

The Drift RWD responds more strongly to partial throttle when both rear wheels spin at high RPM. With traction control off, `spin_throttle` adds up to `gain × pedal × (1 − pedal)` before the pedal curve. At half throttle this can raise the torque request from about 40% to 49%. The effect builds over 5–11 m/s of forward speed, 70–90% of redline and 0.38–0.90 for the lower of the two rear longitudinal slip ratios. It fades between 53% and 70% pedal travel, leaving full throttle unchanged.

The Drift RWD also has three unitless factory settings for higher-speed driving. Each defaults to zero on the other profiles.

| Field | Range | Drift RWD | Effect |
| --- | ---: | ---: | --- |
| `spin_shift_margin` | 0–0.25 | 0.17 | Raises the road-speed multiplier for an upshift from second gear or higher from 1.10 to at most 1.27. Both rear tires must spin under power. Sideslip and yaw rate reduce the allowance. |
| `spin_catch` | 0–0.60 | 0.28 | Eases countersteering by up to 28% as the body stops rotating against the correction. The effect builds over 24–29 m/s of forward speed and can start before yaw rate crosses zero. |
| `power_rear_loss` | 0–0.25 | 0.12 | Reduces each rear tire’s lateral force by up to 12%. It builds over 24–29 m/s of ground speed, 50–90% throttle and 0.06–0.26 rad of absolute tire slip angle. Gravel under that wheel reduces the effect. |

The gearbox checks both shaft RPM and the RPM calculated from road speed times the multiplier. Both must exceed the upshift threshold. In the [straight-line test](../crates/simulation/src/profiles.rs), start at 30 m/s (108 km/h) in second gear on level asphalt. Hold full throttle with centered steering. The Drift RWD selects third at about 124 km/h and stays in third for at least the next half second. With the extra margin disabled, the shift occurs more than 12 km/h later. Switching a design to front-wheel drive bypasses the extra allowance and the wheelspin throttle boost.

At moderate speeds, `spin_steering_damping` eases the requested angle once rotation follows the correction. The rack uses the stronger of this reduction and `spin_catch`. Both require steering in the direction of lateral slip with both rear tires spinning. They fade on gravel and in broadside slides. Neither steers with the stick centered.

### Recovery after a slide

Each wheel stores its recent lateral saturation as a fraction from zero to one. The sign of the current slip determines the force direction. The stored fraction reduces cornering stiffness as the tire regains grip, so reversing the steering cannot carry over a force from the old turn.

| Car | `coast_scrub` | `front_recovery_loss` | `rear_recovery_loss` | `recovery_length_m` |
| --- | ---: | ---: | ---: | ---: |
| B600 AWD | 0.80 | 0.30 | 0.55 | 5 |
| Supercar | 0.10 | 0.05 | 0.05 | 3 |
| SUV | 0.25 | 0.30 | 0.65 | 10 |
| Rally AWD | 0.68 | 0.08 | 0.65 | 10 |
| Drift RWD | 0.10 | 0.00 | 0.10 | 2 |
| Allowed range | 0–0.9 | 0–0.8 | 0–0.8 | 0.1–20 |

On a rolling tire, saturation builds as the absolute slip angle rises from 0.07 to 0.26 rad. Each tick moves the stored value toward the target by a fraction `d / (d + L)`, where `d` is the absolute distance traveled along the wheel in meters. The rise uses `L = 1 m`. Recovery uses `recovery_length_m`. With the wheel rolling straight, roughly 63% of the remaining loss clears over one recovery length. The two axle loss settings bound the fractional reduction in stiffness.

The effect blends in from 6 to 15 m/s along the wheel and fades as the previous tick’s absolute longitudinal slip rises from 0.05 to 0.26. Full wheel lock, large longitudinal slip or full gravel coverage bypass the reduction while the stored value decays. Zero load or a speed below 0.1 m/s along the wheel clears it immediately.

`coast_scrub` limits how much steering travel the rack can remove when the driver lifts off and steers farther into an existing slide. The reduction builds from 8 to 16 m/s of forward speed and fades from 5% to 50% throttle. It eases off during countersteering, on loose ground and while the handbrake or its recovery aid is active.

### Gamepad and steering

The [gamepad mapping](../crates/model/src/lib.rs) converts raw travel to normalized commands. Right is positive. Both modes use 10–90% of horizontal stick travel from center in each direction. RT uses 15–90% and LT uses 15–95%, both linear. Half travel gives a 46.7% throttle command on RT or a 43.75% brake command on LT before the [engine](#engine-response) and [brake](#service-brake) curves. The handbrake button sends zero or one.

The client starts in **CURVE**. Press the left stick (L3) or G while driving to switch to **LINEAR**. The HUD shows the selection beside STEER A/B. The client keeps your choice when you change cars or resume the app. Keyboard, touch, bots and MCP bypass the gamepad mapping.

| Raw stick travel | CURVE command | LINEAR command |
| ---: | ---: | ---: |
| 10% | 0% | 0% |
| 25% | 1% | 18.75% |
| 50% | 20% | 50% |
| 75% | 68% | 81.25% |
| 90% | 100% | 100% |

`StickResponse::Progressive.gamepad` interpolates between the full set of points in the model. Corrections just above 10% travel produce a small nonzero command. `Input::from_gamepad` and the [raw gamepad tools](../tools/physics-lab/README.md#replay-gamepad-axes) keep the linear default for earlier comparisons. Pass `--progressive` to those tools to reproduce CURVE.

Unless labeled as raw travel, percentages in the tests below refer to normalized commands. Each profile shapes the steering command `u` as `u × (1 + (1 − steering_curve) × (1 − |u|))`. On the B600, half stick travel gives 24.8% in CURVE and 57.5% in LINEAR at this stage. The rack then applies speed and slip limits, steering aids and a response rate before the front wheels reach their target angle.

| Field | B600 | Range | Effect |
| --- | ---: | ---: | --- |
| `steering` | 1.17 | 0.65–1.5 | Scales the base wheel angle and the full-lock limit. |
| `steering_curve` | 0.70 | 0.6–1.4 | Values below one amplify partial commands. Zero and both endpoints stay fixed. |
| `steering_response` | 1.66 | 0.7–1.8 | Multiplies the rates at which steering angle builds and returns. The effect increases with speed and weakens as the handbrake is applied. |
| `high_speed_steering` | 2.6 | 0.7–3 | Changes the available angle relative to the base angle for the current speed. Phases in smoothly from 17 to 37 m/s. Sliding and the handbrake reduce the extra angle. |
| `countersteer_gain` | 0.76 | 0–2 | Extra angle is available while moving forward with the stick deflected in the direction of lateral slip. |
| `cornering_grip` | 1.21 | 0.8–1.5 | Scales lateral force on asphalt. The multiplier blends toward `gravel_cornering` on gravel. The B600 upgrade ceiling is 1.35. |

After a handbrake pull, `slide_assist` can steer the front wheels as rear grip returns. Its gain is 0.10 on the Supercar and SUV and zero elsewhere. With the stick centered on asphalt, the B600 and Drift RWD unwind the rack without adding a steering correction after release. Tire forces can still straighten the car.

Only the B600 uses `gravel_assist`. Its gain of 0.65 scales with average gravel coverage and builds from 28 to 31 m/s of ground speed (101–112 km/h). The correction fades over 0.16–0.37 rad of absolute sideslip and 10–90% of the shaped steering command. This leaves room for the driver to link slides.

Both gains range from zero to one and default to zero. The stronger request acts through the front wheels within the rack limits. It anticipates sideslip 0.32 s ahead using the current yaw rate. The common response builds over 16–21 m/s of ground speed, 6–15 m/s of forward speed and about 4–10° of absolute sideslip.

### Handbrake

At speed, the lever takes about 35 ms to build full pressure on lift and 100 ms at full throttle. It progressively disconnects the rear axle and applies up to `handbrake_nm` per rear wheel. As a rear wheel locks, `locked_grip` sets the fraction of grip retained under full lever pressure. Engine speed can coast while the rear wheels lock. Release removes lever pressure immediately. At speed, the front axle of an all-wheel-drive car retains its share of drive torque. Once you release the handbrake, grip returns as the wheels spin up.

The two lever gains phase in from 15 to 23 m/s of forward speed. `lever_front_loss` reduces front lateral force as the average rear tread speed deficit grows from 5% to 80%. This softens the initial rotation most on the B600. As lever pressure falls, `lever_rear_loss` temporarily reduces rear lateral force so the rear can keep sliding after release. Both effects decay faster as the car straightens. The SUV keeps full front lateral support and has the largest rear reduction. Rally AWD retains 53% of grip at full rear lock. In the [flat asphalt test](../crates/simulation/src/profiles.rs), it turns through more than 150° during a 1.5 s pull with full throttle and steering.

At low speed the handbrake takes priority over the throttle. Up to 8.5 m/s, applying it fully cuts all drive torque. The restriction fades out smoothly by 14 m/s. Full drive torque returns over 0.35 s after release. This keeps repeated taps from relaunching the car. As contact patch speed falls from 12 to 4 m/s, a locked wheel gradually regains resistance to lateral motion. The button never sets the body angle directly.

### Service brake

`brake_torque_nm` specifies the total service torque before axle distribution. The B600 uses approximately 5227 N·m with 65.5% going to the front axle. For an input `b` from 0 to 1, pressure is `b × (1 + brake_curve × (1 − b))`. The B600 uses −0.15 for finer modulation and the other profiles use 0.55. All reach full pressure at full travel. On level asphalt the B600 stops from 100 km/h in 66.6 m at 35% input, 42.8 m at 60% and 36.9 m under full braking.

Under braking the B600 reduces outward rack speed by up to 69% on asphalt and 83% on gravel. The reduction follows pedal travel and builds over 8–17 m/s of forward speed. Unwinding and full handbrake bypass the reduction. Countersteering above 0.04 rad of sideslip bypasses only the asphalt contribution. As cornering builds, `brake_rear_loss` lets the rear rotate under heavy braking on the B600 and Supercar. It reduces rear lateral force as pressure rises from 68% to 100%, speed along the tire from 6 to 13 m/s and absolute tire slip angle from 0.02 to 0.10 rad.

`braking_grip` changes the limit on longitudinal force opposing wheel motion on asphalt. The design range is 0.8–1.85 and the standard upgrade ceiling is 1.35. The B600 uses 1.15 and the original coupe uses 1.0. As the driver presses the pedal, the multiplier changes from one to the configured value in proportion to normalized pedal travel. With the pedal released, the multiplier is one even if the handbrake is on. In a corner, braking uses some of the available grip. ABS limits net braking torque under overlapping throttle and brake inputs. It releases pressure as wheels slow relative to the road. Under hard straight-line braking at speed, `abs_slip_margin` allows up to 0.20 extra tread speed deficit on the B600. Cornering, low speed and gravel reduce that margin. The model omits hydraulic pressure pulses.

The Supercar’s front and rear downforce coefficients are 0.95 and 1.20 N/(m/s)². Under full braking on level asphalt, the Supercar slows from 300 to 120 km/h in 1.33 s. With both coefficients set to zero and the same drag, it takes 1.86 s.

### Road surface and terrain

At each step the [district map](../crates/simulation/src/district.rs) determines the fraction of gravel under each wheel. The transition at the road edge spans one meter. Asphalt takes priority where surfaces overlap. If only the right wheels reach gravel, traction and rolling resistance change on that side alone.

Each tire blends its own asphalt and gravel forces. `gravel_retention` sets the fraction of rolling grip retained on gravel. Lower `gravel_bite` values cause a greater loss of stiffness and traction during wheelspin. At full loose coverage, `gravel_braking` replaces the asphalt brake multiplier and `gravel_cornering` replaces `cornering_grip`. Rolling resistance increases by up to 3.5% of the wheel load.

| Unitless field | Range | B600 AWD | Rally AWD | Other profiles |
| --- | ---: | ---: | ---: | ---: |
| `gravel_cornering` | 0.75–1.4 | 1.12 | 1.10 | 1 |
| `gravel_rear_stiffness` | 0.7–1.3 | 0.86 | 1.12 | 1 |
| `gravel_steering` | 0–0.4 | 0.15 | 0.20 | 0 |
| `gravel_brake_damping` | 0–0.85 | 0.83 | 0 | 0 |

`gravel_cornering` scales lateral force at all four wheels. `gravel_rear_stiffness` changes how quickly the rear tires build that force at small slip angles. The B600 lets the rear move more readily while Rally AWD holds a tighter line. Their steering gains use average gravel coverage. The extra range builds over 3–10 m/s of forward speed and 15–65% of the shaped steering command, within the same full-lock limit. Brake damping uses the same coverage average.

To isolate these four settings, start at 90 km/h and hold 76% steering and 17% throttle for 0.8 s in either direction. Compare each car with a copy using the values in the last column. Both cars follow the same path as their respective copies on asphalt. With 50% gravel coverage at every wheel, each changes its direction of travel by over 0.5° more than its copy. On full gravel this gain increases by over 0.4°.

The [profile tests](../crates/simulation/src/profiles.rs) compare factory setups on level ground with ABS on and both TCS and stability control off. Launches use full throttle except for the Drift RWD, which uses 70% to limit wheelspin. All cars brake at full pedal travel. The last column shows the body sideslip angle two seconds into a separate maneuver on gravel. Start at 17 m/s with 40% right steering. Use 10% throttle for the first half second, then full throttle.

| Car | `gravel_retention` | `gravel_bite` | 0–100 km/h on gravel | 100–0 on asphalt | 100–0 on gravel | Sideslip angle |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B600 AWD | 0.84 | 0.67 | 4.43 s | 36.9 m | 42.3 m | 23.4° |
| Supercar | 0.34 | 0.05 | 7.83 s | 14.6 m | 64.5 m | 11.0° |
| SUV | 0.92 | 0.95 | 4.69 s | 20.3 m | 35.6 m | 1.9° |
| Rally AWD | 0.91 | 0.98 | 4.32 s | 27.0 m | 30.7 m | 1.4° |
| Drift RWD | 0.53 | 0.25 | 12.08 s | 22.4 m | 61.2 m | 40.2° |

The SUV keeps substantial traction on gravel. The Supercar spins its tires and needs the longest stopping distance. Drift RWD shows the largest slide angle. All five recover in this test when the driver lifts, countersteers at 45% for half a second and centers the stick for 2.5 s. Each finishes with lateral speed below 0.5 m/s and yaw rate below 0.1 rad/s in magnitude.

In the city, on gravel and on the winding mountain road, the [elevation profile](../crates/simulation/src/district/terrain.rs) defines a common tangent plane beneath the car. The direction of the slope relative to the car determines the longitudinal and lateral components of gravity. Turning around on the same slope reverses their signs. The measured mile has zero gradient, making it suitable for repeatable asphalt measurements. The model doesn’t yet account for rut depth or ground deformation.

## Tuning limits

`apply_tune` compares a proposed setup with the original car. Of the 88 fields in `VehicleSpec`, 52 are fixed and 36 allow changes within the limits below. The forward ratios count as one editable field. Gear count stays fixed. Success starts a new run and resets the diagnostic multipliers. An error leaves the current motion and settings intact. A normal restart keeps the selected profile.

- The original car fixes the schema version, base model, geometry, mass, moment of inertia, engine characteristics including [inertia and boost](#engine-response), gear count, shaft speed weighting, driveline efficiency, launch reaction, tire falloff, wheelspin loss, tread slip blend, launch mode, brake curve, slide assistance, handbrake torque, locked tire grip, ABS slip margin and aerodynamic downforce. All [gravel parameters](#road-surface-and-terrain), [slide recovery settings](#recovery-after-a-slide), [brake and lever gains](#braking-handbrake-and-wheelspin) and [wheelspin controls](#controlling-wheelspin) are also fixed. These fields are available when designing a car. A player tune that changes one fails validation even with points to spare.
- Engine power, torque, tire grip, brake torque and drag use the higher of the standard tuning ceiling and the value in the original specification. For example, the SUV allows 19,000 N·m of brake torque and the B600 allows 8000 N·m. Authored cars share global safety limits, including 460 km/h theoretical top speed in the highest gear. Actual speed depends on drag and power.
- The simulation checks allowed ranges and parameter compatibility before the start. The provisional upgrade budget is 100 points. Switching to all-wheel drive costs 20 points. Each one per cent increase in power, engine torque, grip on one axle, `braking_grip` or `cornering_grip` costs 2 points. The same percentage increase in `brake_torque_nm` or reduction in aerodynamic drag, rolling resistance or shift time costs 1 point. The total is rounded to a whole number. Downgrading other characteristics earns no extra points.
- Range limits apply to changes in suspension balance, torque split and gear ratios. Points limit combinations of upgrades. They don’t yet predict lap times or determine a competition class.
- The `Tune` diagnostic multipliers for controlled experiments and the driving assists are separate from these upgrades. When tune sharing becomes available, the recipient must select a trusted original specification locally and call `apply_tune`. The game client doesn’t load external profiles.

## How to test the B600

The client starts with `Setup::b600()`, a 1073 kg car with up to 440 kW of power, up to 533 N·m of torque and a 9000 RPM redline. The initial torque split of 33% front and 67% rear is a working approximation chosen for how the car responds. The gear ratios match engine RPM to road speed using the model’s wheel radius. Tests use synthetic inputs.

Start 12 m before the skidpad marker at 17 m/s. Apply 40% steering and 10% throttle for half a second. Hold the steering steady and apply full throttle for a second and a half. The B600 reaches 16.7° of sideslip. Release everything for one second and check that the car regains grip and avoids contact.

To test countersteering on level asphalt or gravel, start at 24 m/s. Hold 72% steering and 30% throttle for 40 steps. Keep the steering command steady, lift and apply the handbrake for 30 steps. Release the handbrake and hold 75% throttle for one second. With the stick centered, the rack returns to center and sideslip exceeds 20° at the end of that second. With 50% countersteering, the final angle is less than half as large.

For a full-braking test, start at 225 km/h on level asphalt. Hold full brake with centered steering. Between the 180 and 60 km/h crossings the B600 covers 102.7 m in 3.11 s. On release it can accelerate in first gear. Holding the brake after a stop engages reverse. A separate test, `b600_can_leave_a_curved_rail_after_a_broadside_hit`, checks that steering away from the barrier after a side impact on a bend opens a gap of more than 0.5 m. At high speed and full throttle there may be too little grip to pull away from the outside of the bend.

The suspension remains approximate. All wheels rest on one plane. The simulation omits jumps, full suspension linkage kinematics, tire deformation and a separate snow model. Collision bounds account for the outermost points of the wheels and a minimum rectangle for the body. When building the scene, the game uses each profile’s weight distribution to position the wheel arches.

## Standing starts

Clutch take-up normally fades between 3 and 8 m/s of ground speed. Cars with positive `engine_inertia_kg_m2` use this range when pulling away in first gear from below 0.3 m/s. Lifting, hard braking, leaving first gear or reaching 8 m/s ends the pull-away state. On a rolling throttle application, take-up instead fades between 0.5 and 1.2 times the road speed at idle in the current gear. The calculation caps that idle speed at 5 m/s before applying the factors. This keeps the revs from jumping toward launch RPM when the driver reapplies throttle while rolling.

The greater of take-up and high-stall launch slip sets `stall_fraction`. The clutch target is `idle_rpm + curved throttle × stall_fraction × (launch_rpm − idle_rpm)`. The engine follows the higher of this target and shaft RPM.

With `launch_wheelspin` enabled and traction control off, rear-drive and all-wheel-drive cars can spin the driven wheels on launch. The setting is independent of the configured launch RPM. In first gear below 0.3 m/s with heavy throttle, the engine first builds revs. On AWD the effect fades between 5% and 40% normalized steering, before the profile applies `steering_curve`. Half stick travel therefore reduces the effect in CURVE and disables it in LINEAR.

The clutch engages as engine speed approaches launch RPM. In AWD, when the axles turn at different speeds, some torque transfers to the slower pair of wheels. Shifting, braking or applying the handbrake disables this mode. Lifting off reduces the effect until it switches off. The SUV and Rally use ordinary starts. On the Drift RWD, the front wheels roll freely and the rear wheels can spin even when you apply throttle gradually. Steering alone won’t disable launch mode on this car.

The B600 and Drift RWD apply a signed roll reaction under launch torque. It changes left and right wheel loads by opposite amounts. While the tires spin, unequal tractive forces can pull the car to one side. This is a deterministic modeling assumption. Setting `launch_roll` to zero restores symmetry on uniform ground. Negating it mirrors the pull. Light throttle and traction control prevent the high-stall effect. The Supercar uses zero launch roll. Its standing mile test checks that it crosses the line in fourth gear at 380–400 km/h without steering or touching a barrier.

## Comparing steering modes and maneuvering

Use the [raw gamepad suite](../tools/physics-lab/README.md#replay-gamepad-axes) to separate stick travel, normalized commands, front wheel angle, yaw rate and direction of travel. Match speed, yaw rate, sideslip and the approach to the turn. The tires can have different stiffness at the same speed and slip angle if one approach included a slide. Compare the time to reverse rotation, peak yaw rate and its timing, then the course at 300 and 600 ms. A car can rotate quickly while its velocity still points along the previous arc.

The turn-in test measures the change in direction of travel after one second on level asphalt. Start at each speed, then hold a normalized throttle command of 0.25 and steering of 0.5 or 1.0 in STEER A. Each pair gives the results for these steering commands in order. The test adds signed sideslip to the body’s change in heading to measure how much the path turns.

| Car | 60 km/h | 90 km/h | 130 km/h |
| --- | ---: | ---: | ---: |
| B600 AWD | 21.7° / 28.9° | 17.3° / 20.6° | 13.5° / 14.9° |
| Supercar | 21.5° / 36.6° | 22.6° / 34.0° | 21.2° / 30.1° |
| SUV | 18.7° / 31.5° | 13.8° / 21.5° | 10.2° / 14.9° |
| Rally AWD | 21.3° / 34.3° | 16.7° / 24.6° | 13.0° / 17.6° |
| Drift RWD | 21.1° / 31.4° | 16.8° / 21.9° | 13.2° / 15.5° |

- Press LB or V to toggle STEER A/B independently of CURVE/LINEAR. Changing cars restores A. B slows travel away from center by up to 36% per step while preserving the return rate and full lock. The two modes converge when countersteering in an established slide. In the B600 at 17 m/s and 45% throttle, after 12 steps at full steering the front wheel angle is 6.01° in A and 4.41° in B.
- A rail exerts normal and sliding friction impulses. For side contact above 10 m/s the game filters the measured normal impulse over 90 ms. Extra rubbing resistance builds up to 13 m/s and stops once the car clears the rail by 8 cm. This uses the magnitude of forward speed in both directions. The extra loss is capped at 21 m/s². Check that a brush costs little, while using the rail through the second bend on [Haruna B and B2](proposals/kanto/pass/B2.md#can-a-driver-save-time-by-leaning-on-the-rail) costs time.
- Each body has separate front and rear distances from the center of mass and its own width. The contact box extends as far as the tire radius and section width if needed. Mirrors and wings are cosmetic. The overlay uses the same box. Changing these clearances leaves the suspension, wheel centers and tire forces untouched.
- When the driver steers away from a barrier the car is pressing against, sustained rubbing against the wall further reduces longitudinal speed. This driving assist never sets the car’s heading or shifts it sideways.
- In the city you can drive between buildings. Walls stop the car body. A bollard bends on light contact and falls if the contact point speed exceeds 1.5 m/s or penetration exceeds 25 cm. Starting a new run restores the bollards.
- After the car stops with at least 60% brake input, reverse engages after 15 steps (125 ms). With lighter braking the delay can reach 550 ms. At 20% or less, reverse never engages. Sideways movement, appreciable rotation, throttle or handbrake input interrupts the wait.

## How to compare versions

Choose one maneuver and keep the same camera. Repeat it twice. Say which version feels better, the previous one or the current one. If you can’t tell the difference, record that. Then suggest one adjustment and the direction it should go. You can skip any remaining items.

| Maneuver | How it feels | What to check in the simulation |
| --- | --- | --- |
| B600, level mile, braking from 100 km/h | Brakes bite late / on time / too sharply | Stopping distance at 35%, 60% and 100% brake input |
| Supercar and SUV, gravel, same corner and throttle | Holds the line / slides controllably / spins out | Sideslip angle, wheelspin and fraction of gravel under each wheel |
| B600, full throttle from rest | Power comes in late / on time / early | RPM, speed and wheel rotation after 0.2, 1.2 and 2 s |
| Supercar, straight under the bridge, 100 km/h | Feels slow / just right / too fast | Distance in meters from coordinates, elapsed time, field of view and frame rate |
| B600, first bend at 85 km/h | Need more steering / can hold steady / need to unwind | Change in direction of travel and body yaw rate after 0.3 s |
| B600, skidpad (X), 60 km/h, no throttle, hold 45% steering and A for half a second, release everything | Straightens too early / on time / too late | Sideslip angle and yaw rate 0.3 and 1 s after releasing A |
| Drift RWD, same entry, then half throttle and countersteer | Too little power / can hold the angle / spins out | Repeat at 30% and 50% throttle and compare the angle after 1 s |

In the B600 test from 60 km/h, the handbrake locks both rear wheels. With no throttle, the sideslip angle is 15.81° at 0.3 s after releasing the handbrake and falls to 11.77° after one second. Applying half throttle immediately on release gives 14.89° after 0.3 s and 12.78° after one second. To repeat via MCP, start at `skidpad_distance` at 60 / 3.6 m/s. Run 60 steps with steering at 0.45 and handbrake at 1, then 36 and 84 steps with straight steering and the chosen throttle. The angle is the absolute value of `atan2(side_speed, speed)` in degrees.

From there, change one factor per pair of runs. Replay the same inputs when comparing cameras and keep the same view when comparing physics. If two attempts disagree, repeat them in reverse order. The better variant becomes the baseline. When judging speed, check the speedometer only after making your estimate. Keep responses and telemetry locally outside Git. Leave unknown ratings blank.

## How to test handling

`cargo test -p simulation profiles -- --nocapture` compares five variants on the same track. For the Drift RWD, enter the powered corner on the skidpad as in the B600 test. The car reaches 20.9° of sideslip. Hold 45% countersteering for one second. Half throttle sustains the slide at 21.8° and 30% throttle brings it down to 3.5°. A separate test, `low_speed_handbrake_stops_even_with_throttle_and_repeated_taps`, checks both directions, abrupt and gradual steering, and sequences of 50, 100 and 200 ms taps. See the [physics lab](../tools/physics-lab/README.md) for repeatable input traces on level ground.

### References for future comparisons

[Forza Support on steering in FH5](https://support.forza.net/hc/en-us/articles/4409761195923-FH5-Wheel-Setup-and-Tuning) describes several levels of assistance in normal steering, including effects on body yaw inertia when changing steering direction. In this build, assistance changes the available front wheel angle. For comparison, record body yaw rate and change in direction of travel separately. This makes it possible to distinguish rapid body rotation from a change in trajectory.

The [PhysX Vehicles documentation](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/Vehicles.html) explains why slip calculations near a standstill require a separate stability check. We chose our transition thresholds for the figure eight. With the next change, measure stopping distance and how long it takes to regain traction after a brief tap.
