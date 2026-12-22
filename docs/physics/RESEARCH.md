# Vehicle handling research

[Current handling model](../HANDLING.md) · [Comparison method](../HANDLING.md#how-to-compare-versions) · [Five-car driving session](DRIVES.md)

These notes reflect the driver’s impressions in Forza Horizon 6 and Japan Horizon. Vehicle names and classes are recorded as reported. The selected references guide testing. Estimates from the driver and measurements from the simulator are distinguished below.

## Implementation status

**Current driving priorities.** Preserve the handling of the Supercar, SUV and Rally. On B600 and Drift, compare rolling throttle response, rear grip and the balance between holding a slide and catching it with opposite steering. The [handling guide](../HANDLING.md#engine-response) describes the current engine model. Recheck Drift transitions and fast handbrake entries independently of first-gear power slides.

**Earlier Thor drive.** Keep B600 corner entry on asphalt, short handbrake response and recovery as regression cases. The driver now likes these more than the gravel behavior described in R-002. On gravel, compare B600 and Rally on the same linked bends at matched speeds. Measure heading and direction of travel separately. In a level gravel test at 90 km/h with CURVE, half right stick and full throttle for one second, B600 turned its body 13.1° and changed course 4.5°. Rally turned its body 5.8° and changed course 4.6°. These results describe a single input on uniform ground. Check the second turn and the corrections needed to stay on the road before changing steering lock.

For Drift, compare the time to reverse sideslip and the time to upshift under wheelspin separately. Replay the same movement with different chase camera settings to isolate the visible response from the physics. Preserve the SUV's stability and Supercar's acceleration, braking and steering during these comparisons.

All five profiles have been compared against recorded commands in the [lab](../../tools/physics-lab/README.md). Check straight-line acceleration and braking first, then direction of travel, rotation, slide recovery and loose surfaces. Reserve separate passes for regression checks. Review starts in a slide, elevation changes and impacts separately. The lab initializes a straight, rolling car on a plane with optional constant grade. Standard drive logs omit physical stick position, steering rack angle, road geometry and initial suspension state. [Paired recordings](../../tools/physics-lab/README.md#compare-two-clocks) add the controller axes and flag timing gaps. During steering reversals, compare zero crossings and peak timing as well as direction of travel. An earlier peak in rotation can coexist with a slower change in course. The model’s signed launch load transfer is one possible explanation for pull under power.

Separate gamepad response from vehicle dynamics. First compare the raw horizontal axis with the recorded steering command using both modes of the [pad lab](../../tools/physics-lab/README.md). Use the same time alignment for both modes. Then replay the recorded commands directly to isolate steering lock, lateral grip and recovery. When comparing a reversal on asphalt, record the time to reverse yaw and the distance to recover lateral grip. Check responses under power and on gravel separately. A good command match alone does not establish that a slide feels natural.

The [local scenarios](../../crates/simulation/src/profiles.rs) use synthetic commands. The Supercar takes 1.33 s from 300 to 120 km/h on level asphalt, or 1.86 s without downforce. Rally responds more quickly on asphalt, the SUV stays planted on gravel and Drift can hold a slide or catch it by reducing throttle. The B600 leaves the driver to catch handbrake slides on asphalt and assists small steering corrections at speed on gravel. Long linked slides and recovery after a fast handbrake entry still need driving feedback.

For a fresh comparison, repeat short and long handbrake pulls with the same entry speed and three pedal states. Measure the rear wheel return, body slip and rotation at release, then after 300 ms and one second. Keep the new runs separate from the calibration set. Check high-speed braking and fast steering reversals on a physical controller before accepting the handling.

## Interpreting braking and drift

Match entry speed, gear and surface before comparing maneuvers. Use recorded wheel speeds where available, body sideslip and yaw rate to locate the first divergence. The [contact diagnostics](../../tools/physics-lab/README.md#contact-diagnostics) help explain the local response. Reference brake pressure, ABS intervention and tire forces remain unknown.

- Compare straight braking with braking in a turn. Follow the brake command, front wheel speeds and yaw rate, then inspect local load transfer and lateral force.
- On a short handbrake pull, time the command, rear wheel slowdown and recovery separately. Compare simulated pressure with rear slip to tell whether rotation persists after the tires start rolling again.
- During a drift reversal, compare throttle, RPM and rear wheel speeds through the steering change. Check when the local rack crosses center, when rear lateral force changes sign and when the car reverses its rotation.

## Feedback after the first calibration

The driver still finds turn-in less responsive across the fleet, especially on asphalt in Rally AWD. The Supercar remains the favorite. Preserve its confidence at speed. The SUV and Drift feel similar to their earlier versions. The B600 is easier to slide but the driver still struggles to control the exit and suspects excessive rotation under the handbrake.

Compare early course change, body rotation and rear grip separately. In a synthetic one-second turn at 90 km/h on asphalt with 25% throttle, half steering changes the course by 16.9° on Rally AWD and 17.3° on the B600. Full steering gives 24.9° and 20.9° respectively. Repeat on a physical controller to assess how readily each car changes direction.

## Selected handling references

| Role | Forza Horizon 6 reference | Class | What to preserve |
| --- | --- | --- | --- |
| Default | Toyota Sprinter Trueno AWD | B 600 | Easy to catch and rewarding to slide |
| Supercar | 2018 Ferrari FXX-K Evo Welcome Pack | X 999 | Braking and control through fast bends |
| Rally | 2001 Ford #4 Focus RS | A 639 | Precise gravel handling |
| Off-road | 1995 Mitsubishi Pajero / Montero Exceed 2800 TD | B 600 | Weight, traction and usable acceleration |
| Drift | 2009 Formula Drift #99 Mazda RX-8 | S1 737 | Early first-gear breakaway and controllable sustained slides |

## R-001

**Supercar · 19 December 2026 · Driver feedback recorded**

The reference is the gray 2018 Ferrari FXX-K Evo Welcome Pack, class X 999. How can we get its braking response and high-speed control while keeping what already works?

**Keep.** The Supercar currently feels best of all the cars in Japan Horizon. It accelerates hard, turns well and rarely breaks loose on asphalt. Its severe loss of traction off-road feels right. Preserve that contrast.

**Close the gap.** Braking makes the biggest impression. The Ferrari seems to slow from 300 to 120 km/h in roughly 1.5 seconds. Verify both elapsed time and distance before setting a target. At about 300 km/h the driver can still place the car confidently through some gentle bends. This observation does not extend to tight corners. Acceleration may feel stronger, but the driver is unsure whether it actually differs.

**Hypothesis and next comparison.** Braking response and steering confidence may matter more than extra power. Compare straight-line braking and a broad, constant-radius bend separately on dry asphalt. Record entry speed, brake input, speed over time, distance and steering corrections. Compare acceleration separately. Repeat the off-road transition to check that the Supercar still struggles there.

## R-002

**Default B600 AWD · 19 December 2026 · Driver feedback recorded**

The reference is the driver’s Toyota Sprinter Trueno B600 with the previously selected downloaded AWD tune. What makes this car easy to drive yet rewarding to slide?

**Target feel.** This is the preferred starting car. Acceleration suits the class, grip is predictable and the driver can initiate, hold and recover a moderate slide without fighting the car. Asphalt is the clearest example. Keep the more aggressive breakaway for a separate drift car.

**Keep.** In Japan Horizon the B600 already feels closer to the reference on gravel than on asphalt. The driver finds the Forza gravel experience about 30–40% more enjoyable. This is a subjective preference, not a percentage change to grip.

**Hypothesis and next comparison.** The main gap may be how much control the driver has over recovery. Repeat the same corner entry with a short handbrake pulse. Compare holding the stick steady, centering it and deliberately countersteering. Record heading, sideslip, steering angle and time to regain grip. Repeat on gravel to protect the current balance.

## R-003

**Gravel rally car · 19 December 2026 · Driver feedback recorded**

The driver chose the 2001 Ford #4 Ford Focus RS, class A 639 in Forza Horizon 6, as the reference for both handling and exterior design.

**Target feel.** The Focus feels precise and easy to place on gravel. It holds a line through turns with very little unwanted sliding. Its moderate speed suits gravel races. The driver wants an approachable, all-around rally car.

**Hypothesis and next comparison.** Predictable grip may be what makes the Focus so easy to drive consistently. Try the same gravel bends in the Focus and the B600 at matched entry speeds. Note how often each needs steering corrections and how confidently the driver can apply throttle on exit.

**Selection.** Add a dedicated AWD rally profile alongside the off-road vehicle. The Focus is the gravel racing reference. The SUV has a separate exploration role.

## R-004

**Off-road exploration · 19 December 2026 · B600 reference selected**

The driver compared three setups for the 1995 Mitsubishi Pajero. The matching D 190 entry in the [Forza Horizon 6 catalog](https://forza.net/en-GB/fh6cars) is the Mitsubishi Montero Exceed 2800 TD. The generation was not confirmed.

| Setup as reported | Driving impression |
| --- | --- |
| Stock D 190 | Very slow to reach 100 km/h, similar to the current SUV. Predictable, stable and capable off-road. Suitable for slow exploration. |
| S1 800 | The tune showed lower mass and much more power. Strong traction across a field, but excessive sliding and implausible acceleration for this role. |
| **B 600** | **Preferred.** Reaches about 150 km/h comfortably. Still feels heavy, with enough power to respond promptly and very little unwanted sliding off-road. |

**Next comparison.** Keep the chosen B600 tune for later measurements. Compare acceleration, steering corrections and traction over the same field and gravel route. The reported speed is an observation, not a speed cap. Exact tune settings are pending.

**Body ideas.** Favor an original design inspired by the previous-generation Mitsubishi L200 Triton. Pajero Sport and Pajero are alternatives. Three distinct bodies could share one handling profile. The later [Kanto chassis pass](CHASSIS.md) selects the five-door Pajero IV for the body and retains the earlier tuned mass. The driver could not find a Suzuki Jimny in the game and prefers a Japanese vehicle over the GMC Jimmy.

**World idea to test.** Allow exits beyond the road where appropriate. Try gravel shoulders and rougher terrain where an off-road vehicle has a clear advantage. Barrier placement and terrain behavior remain open.

## R-005

**First drift comparison · 19 December 2026 · Superseded by R-006**

The driver liked the 2007 Formula Drift car, reported as S1 768 and probably rear-wheel drive. The likely match is the [Formula Drift #117 599 GTB Fiorano](https://forza.net/en-GB/fh6cars), listed at S1 767. Confirm the exact setup and drivetrain before using its numbers.

The car can hold a line, but full throttle demands much more correction than in the Trueno. Sustained slides feel rewarding and controllable. It also felt surprisingly comfortable off pavement. The electric 2022 Lotus Forza Edition in S2 felt too wild to control. A 1974 Mazda was mentioned without a driving assessment.

## R-006

**Dedicated drift car · 19 December 2026 · Mazda RX-8 selected after repeat drives**

The driver compared showroom Formula Drift cars in Forza Horizon 6. The Mazda won the final back-to-back drive against the 2020 Supra. Red Bull identifies the paint scheme only. The Trueno remains the more forgiving everyday car.

| Car | Driver observations |
| --- | --- |
| 2020 Toyota GR Supra, S1 779 | Strong from launch. Full throttle swings the rear out hard but remains more manageable than the electric Lotus. On a repeat start it shifted cleanly into second before sliding. A close second overall. |
| 1997 Nissan #777 240SX | Quick shift to second and easy to hold a slower drift. Sometimes felt too eager. |
| 2009 Mazda #99 RX-8 | More responsive than the Nissan with less excessive rear swing. Suits faster slides. Breaks traction sooner in first than the GR Supra while remaining just as controllable. Entry at 150–170 km/h was difficult with limited practice. |
| 1995 Toyota Supra MkIV | Slides from a standstill. Harder to control than the Mazda, possibly due to throttle technique or familiarity. A favorite visual reference, especially in orange. |

**Repeatable scenario.** The Mazda felt especially good holding a slide through a curved tunnel, exiting into a long, gentle bend of about 60 degrees and negotiating a triangular intersection with turns estimated at 120 and 90 degrees. Use this sequence to judge entry, sustained angle, transitions and recovery. The angles describe the road. A classic Supra-inspired body remains an option independent of the handling choice.

## Ideas for later investigation

- **Comparison runs.** Use a clear straight or a repeatable [EventLab](https://forza.net/news/forza-horizon-6-sandbox) course. Compare asphalt and gravel separately. Record controls and motion with [drive-log](../../tools/drive-log/README.md) using `--trajectory` for positions or `--dynamics` for wheel data without coordinates. Replay matched windows in the [headless physics lab](../../tools/physics-lab/README.md). Compare speed, wheel speeds, yaw rate and recovery time before comparing paths. Check both directions and vary throttle for launches. Recorded positions describe the driven path. Surface, banking, assists and starting state still require independent checks.
- **Setup data.** Evaluate the proposed SQLite tool and whether setup data can be exported with permission. Use verified values as starting estimates. Calibrate against observed motion because the physics models differ.
- **Rewind and traffic.** The driver perceived a player-only rewind. During rewind, vehicles crossing the player’s path appeared translucent and could pass through the car. On confirmation, restore the player’s motion including velocity and rotation. Keep traffic posing an immediate collision risk ghosted until clear. Distant traffic should remain solid. Test overlap and closing speed before restoring contact. This is a proposed behavior based on play, not a verified description of the game internals.

## Questions shared across the current Japan Horizon cars

The driver reports both effects across all Japan Horizon cars. Check each profile before drawing conclusions about the underlying model.

- **Partial throttle.** At half trigger travel, RPM and speed seem to keep climbing. The driver feels more control over RPM in Forza. Compare steady 25%, 50% and full inputs from the same speed on level ground. Log trigger position, gear, RPM and speed. Separate gear changes from the response in a single gear. Do not assume a fixed pedal position should command a specific RPM.
- **Handbrake recovery.** In Japan Horizon a pulse seems to produce a set rotation followed by automatic straightening. In Forza the driver feels responsible for catching the slide with opposite steering. Use the R-002 comparison to see how much the outcome changes with driver input. The impression alone does not establish that the game forces a particular angle.
