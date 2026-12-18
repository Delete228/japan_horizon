# Vehicle model in 0.1.11

[Parameters and limits](../crates/simulation/src/setup.rs) · [Vehicle dynamics](../crates/simulation/src/vehicle.rs) · [Test scenarios](DEBUG.md)

In 0.1.11 all four cars use the same physics as in 0.1.10. To define another car, create a `Setup` and choose the drivetrain, geometry, tyres and engine characteristics. On loading, `Simulation::with_setup` validates the physical ranges and stores the original specification. You can also build your own variant from any stock profile.

```rust
use simulation::{Drive, Setup, Simulation};

fn example() -> Result<Simulation, &'static str> {
    let chassis = Setup {
        mass_kg: 1240.,
        wheelbase_m: 2.60,
        yaw_inertia_kg_m2: 1650.,
        ..Setup::stock()
    };
    let mut sim = Simulation::with_setup(chassis)?;
    let tune = Setup {
        drive: Drive::Awd,
        front_share: 0.38,
        rear_spring: 38000.,
        rear_damping: 3300.,
        ..*sim.setup()
    };
    sim.apply_tune(tune)?;
    Ok(sim)
}
```

## How the parameters affect driving

| Parameters | How they work |
| --- | --- |
| Mass, wheelbase, track width, centre of mass height and weight distribution | These determine static loads, load transfer under acceleration and cornering, and distances from the centre of mass to the wheels. The moment of inertia about the vertical axis is set separately and also affects contact with barriers. |
| Drivetrain and differentials | FWD drives the front axle and RWD drives the rear. In AWD, `front_share` is the fraction of torque sent to the front. Differential locking on each driven axle independently limits the difference in wheel speeds by applying opposing torques. |
| Torque, power and RPM | The shape of the curve determines available torque. The power limit caps torque at high RPM. The engine specification includes idle speed, launch RPM and redline. |
| Transmission | Five gear ratios, final drive ratio, upshift and downshift thresholds and shift duration. Checking the spacing between ratios leaves a margin to prevent an immediate shift back. |
| Springs, dampers and anti-roll bar | Stiffness in N/m and damping in N·s/m are specified per wheel for each axle. The difference between left and right compression loads the anti-roll bar. Suspension reaction determines the current tyre load and body tilt. |
| Steering and wheel alignment | Speed limits the available steering angle. Toe sets opposite angles on the left and right. Camber changes lateral force and grip. Caster changes effective front wheel camber when turning. Profile angles are in degrees. |
| Braking | Brake bias distributes force between the axles. The handbrake acts on the rear wheels. Lifting off the throttle leaves rolling resistance, aerodynamic drag and engine braking on the driven axles as separate effects. |

### Steering and handbrake

The [gamepad adapter](../apps/client/src/controls.rs) maps stick and trigger travel linearly. Steering uses 6–88% of travel from the centre in either direction, throttle (RT) uses 15–90% and brake (LT) uses 4–86%. Input is zero below the active range and reaches its maximum at the top of the range. Percentages in tests and MCP commands refer to the normalised axes.

The B600 profile converts steering input to a target angle for the front wheels. The values come from test drives and remain working approximations.

| Field | B600 | Range | Effect |
| --- | ---: | ---: | --- |
| `steering` | 1.17 | 0.65–1.5 | Scales the base wheel angle and the full-lock limit. |
| `steering_curve` | 0.70 | 0.6–1.4 | A 50% input requests 57.5% steering. Zero and both endpoints stay fixed. |
| `steering_response` | 1.8 | 0.7–1.8 | Multiplies the rates at which steering angle builds and returns. The effect increases with speed and weakens as the handbrake is applied. |
| `high_speed_steering` | 2.6 | 0.7–3 | Changes the available angle relative to the base angle for the current speed. Phases in smoothly from 17 to 37 m/s. Sliding and the handbrake reduce the extra angle. |
| `countersteer_gain` | 0.87 | 0–2 | Extra angle is available while moving forwards with the stick deflected in the direction of lateral slip. A centred stick produces no automatic steering. |
| `cornering_grip` | 1.21 | 0.8–1.35 | Scales lateral force on asphalt. The multiplier returns smoothly to one on gravel. |

Applying the handbrake reduces drive torque and increases braking torque at the rear axle. At speed, the front axle of an all-wheel-drive car retains its share of drive torque. Once you release the handbrake, grip returns as the wheels spin up.

At low speed the handbrake takes priority over the throttle. Up to 8.5 m/s, applying it fully cuts all drive torque. The restriction fades out smoothly by 14 m/s. Full drive torque returns over 0.35 s after release. This keeps repeated taps from relaunching the car. As contact patch speed falls from 12 to 4 m/s, a locked wheel gradually regains resistance to lateral motion. The button never sets the body angle directly.

### Service brake

`brake_torque_nm` specifies total torque at full pedal travel before distribution between the axles. The range is 2500–8000 N·m. The B600 uses 6600 N·m with 65.5% going to the front axle. For a brake input `b` from 0 to 1, the model calculates the pressure fraction as `b × (1 + 0.55 × (1 − b))`. At just 35% brake input, pressure reaches 47.5% of maximum. On level asphalt the B600 stops from 100 km/h in 41.5 m at 35% input, 34.9 m at 60% and 32.6 m under full braking.

`braking_grip` changes the limit on longitudinal force opposing wheel motion on asphalt. Its range is 0.8–1.35. The B600 uses 1.35 and the original coupé uses 1.0. As the driver presses the pedal, the multiplier changes from one to the configured value in proportion to pressure. With the pedal released, the multiplier is one even if the handbrake is on. In a corner, braking uses some of the available grip. ABS continuously limits torque according to wheel load. The model omits hydraulic pressure pulses.

### Road surface and terrain

At each step the [district map](../crates/simulation/src/district.rs) determines the fraction of gravel under each wheel. The transition at the road edge spans one metre. Asphalt takes priority where surfaces overlap. If only the right wheels reach gravel, traction and rolling resistance change on that side alone.

The base car’s tread parameters are fixed in `GravelTyre`. On pure gravel, the `retention` multiplier determines how much of the base grip remains. Lower `bite` values cause a greater loss of tyre stiffness and traction during wheelspin. When the tyre is entirely on gravel, the `braking_grip` and `cornering_grip` multipliers return to one. Rolling resistance increases by up to 3.5% of the wheel load.

The [profile tests](../crates/simulation/src/profiles.rs) compare stock setups on level ground with ABS on and both TCS and stability control off. Each acceleration and braking measurement uses full input. The last column shows the body sideslip angle two seconds into a manoeuvre on gravel. Start at 17 m/s with 40% right steering. Use 10% throttle for the first half second, then full throttle.

| Car | `retention` | `bite` | 0–100 km/h on gravel | 100–0 on asphalt | 100–0 on gravel | Sideslip angle |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B600 AWD | 0.78 | 0.65 | 4.80 s | 32.6 m | 52.5 m | 24.0° |
| Supercar | 0.34 | 0.05 | 8.34 s | 21.7 m | 74.3 m | 36.9° |
| SUV | 0.92 | 0.95 | 6.42 s | 38.6 m | 44.7 m | 1.2° |
| Drift RWD | 0.53 | 0.25 | 12.38 s | 32.6 m | 63.7 m | 41.4° |

In the city, on gravel and on the winding mountain road, the [elevation profile](../crates/simulation/src/district/terrain.rs) defines a common tangent plane beneath the car. The direction of the slope relative to the car determines the longitudinal and lateral components of gravity. Turning around on the same slope reverses their signs. The measured mile has zero gradient, making it suitable for repeatable asphalt measurements. The model doesn’t yet account for rut depth or ground deformation.

## Tuning limits

`apply_tune` compares a proposed setup with the original car. Success starts a new run and resets the diagnostic multipliers. An error leaves the current motion and settings intact. A normal restart keeps the selected profile.

- The original car fixes the schema version, base model, geometry, mass, moment of inertia, engine characteristics and RPM limit. You can change them when designing a new car.
- The simulation checks allowed ranges and parameter compatibility before the start. The provisional upgrade budget is 100 points. Switching to all-wheel drive costs 20 points. Each one per cent increase in power, engine torque, grip on one axle, `braking_grip` or `cornering_grip` costs 2 points. The same percentage increase in `brake_torque_nm` or reduction in aerodynamic drag, rolling resistance or shift time costs 1 point. The total is rounded to a whole number. Downgrading other characteristics earns no extra points.
- Range limits apply to changes in suspension balance, torque split and gear ratios. Points limit combinations of upgrades. They don’t yet predict lap times or determine a competition class.
- The `Tune` diagnostic multipliers for controlled experiments and the driving assists are separate from these upgrades. When tune sharing becomes available, the recipient must select a trusted original specification locally and call `apply_tune`. The game client doesn’t load external profiles.

## How to test the B600

`Setup::stock()` retains the original rear-wheel-drive coupé. The client uses `Setup::b600()` with a mass of 1073 kg, up to 440 kW of power, up to 533 N·m of torque and a 9000 RPM redline. The initial torque split of 33% front and 67% rear is a working approximation chosen for how the car responds. The gear ratios match engine RPM to road speed using the model’s wheel radius. Tests use synthetic inputs. Personal recordings stay out of the repository.

On the skidpad at 17 m/s, apply 40% steering and 10% throttle for half a second. Hold the steering steady and apply full throttle for a second and a half, then release everything for one second. Check that the car breaks traction, regains grip and avoids contact. A second test compares how the car straightens up after using the handbrake, with and without countersteering at the same throttle setting.

For a separate full-braking test, start at the 656 m mark on the straight at 240 km/h with zero steering. Hold the brake pedal all the way down. After 414 steps at 120 Hz, the car should be travelling at about 84 km/h. It stops on step 651 after covering 177.2 m. Keeping the brake pressed will engage reverse. A separate test, `b600_can_leave_a_curved_rail_after_a_broadside_hit`, checks that steering away from the barrier after a side impact on a bend opens a gap of more than 0.5 m. At high speed and full throttle there may be too little grip to pull away from the outside of the bend.

The suspension remains approximate. All wheels rest on one plane. The simulation omits jumps, full suspension linkage kinematics, tyre deformation and a separate snow model. All four body styles share a wheelbase and track width. Collision bounds account for the outermost points of the wheels and a minimum rectangle for the body. When building the scene, the game uses each profile’s weight distribution to position the wheel arches.

## Standing starts

For all-wheel-drive and rear-wheel-drive cars with TCS off, the launch effect increases smoothly as the configured launch speed rises from 4500 to 5000 RPM. In first gear below 0.3 m/s with heavy throttle, the engine first builds revs. AWD also requires nearly straight steering. The clutch engages as engine speed approaches launch RPM. In AWD, when the axles turn at different speeds, some torque transfers to the slower pair of wheels. Shifting, braking or applying the handbrake disables this mode. Lifting off reduces the effect until it switches off. Steering has the same effect on AWD cars. The SUV starts normally. On the Drift RWD, the front wheels roll freely and the rear wheels can spin even when you apply throttle gradually. Steering alone won’t disable launch mode on this car.

## Comparing steering modes and manoeuvring

- In A, wheel angle approaches the target through the original filter. B slows part of the travel away from centre while preserving the return rate and full lock. The two modes converge when countersteering in an established slide. In the B600 at 17 m/s and 45% throttle, after 12 steps at full stick deflection the front wheel angle is 6.12° in A and 4.51° in B.
- When the driver steers away from a barrier the car is pressing against, sustained rubbing against the wall further reduces longitudinal speed. This driving assist never sets the car’s heading or shifts it sideways.
- In the city you can drive between buildings. Walls stop the car body. A bollard bends on light contact and falls if the contact point speed exceeds 1.5 m/s or penetration exceeds 25 cm. Starting a new run restores the bollards.
- After the car stops with at least 60% brake input, reverse engages after 15 steps (125 ms). With lighter braking the delay can reach 550 ms. At 20% or less, reverse never engages. Sideways movement, appreciable rotation, throttle or handbrake input interrupts the wait.

## How to compare versions

Choose one manoeuvre and keep the same camera. Repeat it twice. Say which version feels better, the previous one or the current one. If you can’t tell the difference, record that. Then suggest one adjustment and the direction it should go. You can skip any remaining items.

| Manoeuvre | How it feels | What to check in the simulation |
| --- | --- | --- |
| B600, level mile, braking from 100 km/h | Brakes bite late / on time / too sharply | Stopping distance at 35%, 60% and 100% brake input |
| Supercar and SUV, gravel, same corner and throttle | Holds the line / slides controllably / spins out | Sideslip angle, wheelspin and fraction of gravel under each wheel |
| B600, full throttle from rest | Power comes in late / on time / early | RPM, speed and wheel rotation after 0.2, 1.2 and 2 s |
| Supercar, straight under the bridge, 100 km/h | Feels slow / just right / too fast | Distance in metres from coordinates, elapsed time, field of view and frame rate |
| B600, first bend at 85 km/h | Need more steering / can hold steady / need to unwind | Change in direction of travel and body yaw rate after 0.3 s |
| B600, skidpad (X), 60 km/h, no throttle, hold 45% steering and A for half a second, release everything | Straightens too early / on time / too late | Sideslip angle and yaw rate 0.3 and 1 s after releasing A |
| Drift RWD, same entry, then half throttle and countersteer | Too little power / can hold the angle / spins out | Repeat at 30% and 50% throttle and compare the angle after 1 s |

In the B600 test from 60 km/h, the handbrake locks both rear wheels. With no throttle, the sideslip angle is 15.03° at 0.3 s after releasing the handbrake and falls to 7.44° after one second. Applying half throttle immediately on release gives 13.95° after 0.3 s and 17.44° after one second. To repeat via MCP, start at `skidpad_distance` at 60 / 3.6 m/s. Run 60 steps with steering at 0.45 and handbrake at 1, then 36 and 84 steps with straight steering and the chosen throttle. The angle is the absolute value of `atan2(side_speed, speed)` in degrees.

From there, change one factor per pair of runs. Replay the same inputs when comparing cameras and keep the same view when comparing physics. If two attempts disagree, repeat them in reverse order. The better variant becomes the baseline. When judging speed, check the speedometer only after making your estimate. Keep responses and telemetry locally outside Git. Leave unknown ratings blank.

## How to test handling

`cargo test -p simulation profiles -- --nocapture` compares four variants on the same track. For the Drift RWD, compare two exits after the same slide entry and one second of countersteering at 45%. Half throttle sustains the slide and 30% lets the car straighten up. A separate test, `low_speed_handbrake_stops_even_with_throttle_and_repeated_taps`, checks both directions, abrupt and gradual steering, and sequences of 50, 100 and 200 ms taps.

### References for future comparisons

[Forza Support on steering in FH5](https://support.forza.net/hc/en-us/articles/4409761195923-FH5-Wheel-Setup-and-Tuning) describes several levels of assistance in normal steering, including effects on body yaw inertia when changing steering direction. In this build, assistance changes the available front wheel angle. For comparison, record body yaw rate and change in direction of travel separately. This makes it possible to distinguish rapid body rotation from a change in trajectory.

The [PhysX Vehicles documentation](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/Vehicles.html) explains why slip calculations near a standstill require a separate stability check. We chose our transition thresholds for the figure eight. With the next change, measure stopping distance and how long it takes to regain traction after a brief tap.
