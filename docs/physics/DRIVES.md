# Five-car driving session

[Handling goals](RESEARCH.md) · [Recorder](../../tools/drive-log/README.md) · [Replay](../../tools/physics-lab/README.md)

Allow about four to six minutes per car. One pass of the strip per exercise is enough for a first look. Repeat a promising maneuver later for a check on unseen data. Use the same controller, assists and tuning throughout. Choose a wide, dry, mostly level road in the game. Start on asphalt. Mark changes of surface, tune or weather in separate session notes. Skip an attempt if traffic interferes.

## Repeat a maneuver in Japan Horizon

Press Y until TEST appears after MOUNTAINS. Use the [asphalt pad](screens/proving-ground.png) for a rolling pull or a handbrake turn, then repeat the maneuver on gravel. Record entry speed, gear and stick response. Keep the [camera and frame settings](screens/driving-settings.png) the same for both runs. These screenshots show an automated test on AYN Thor. The yellow badge appears while the test client has control.

## Common passes

| Pass | Driver action | What to measure |
|---|---|---|
| Turn-in | Enter at 80–100 km/h. Lift, hold straight for a second, move the stick a little and hold for a second. Center and settle. Repeat the other way, then with a bigger input. | Steering command, direction of travel, body rotation and slip at 300, 600 and 1000 ms. Separate partial and saturated commands. |
| Straight | Wait two seconds at rest. Accelerate through 100 km/h, lift for two seconds, then brake fully to a stop. The end speed depends on available space. | Launch timing, wheelspin, lateral pull, shifts, coast and stopping distance. Keep the turn after braking outside the straight window. |
| Return | Accelerate back, then squeeze the brake gradually with straight wheels. A rolling start is fine. | Speed loss versus brake input, engine speed and wheel recovery. Compare directions to check grade. |
| Handbrake | At a comfortable 60–100 km/h, repeat a similar turn on lift. First use no lever, then a short tap, then hold for roughly half a second. Keep the service brake released. | Difference between turn-in and rotation caused by the lever. Measure actual durations and rear wheel motion. |
| Recovery | Repeat an entry, then catch it with throttle and opposite steering. Try a second time with less intervention. | Rotation and slip on release and after 300 ms and one second. Note the first countersteer and return of rear wheel speed. |
| Free drive | Drive normally for 30–60 seconds. Include linked turns or a drift that feels good. | Reserve this for validation. Keep excursions onto other surfaces separate. |

## Car-specific passes

| Reference | Local profile | Extra pass |
|---|---|---|
| Toyota Sprinter Trueno B600 AWD | B600 | Slalom on lift from 100 km/h, then repeat with power. Compare how long the slide continues after countersteering. |
| Ford #4 Focus RS A639 | Rally | On asphalt at 60 and 90 km/h, use a small steady input first, then a larger one. Compare light and full throttle. Repeat on gravel. |
| Ferrari FXX-K Evo Welcome Pack X999 | Supercar | Broad bends at 130 and 200 km/h, then a separate 300–120 km/h stop if the straight is long enough. |
| Mitsubishi Montero Exceed 2800 TD B600 | SUV | Compare acceleration, a stop from 80 km/h and a 60 km/h slalom on asphalt and gravel. |
| Formula Drift #99 Mazda RX-8 S1 737 | Drift | Power oversteer from rest, circles in both directions, figure eight and a transition between two fast slides. |

## Recording and interpretation

The game sends sampled commands and motion. The replay advances at 120 Hz using the latest known command. This cannot recover physical stick travel, sub-packet button timing or a synchronized voice track. A driver can narrate the car, order of exercises, road surface and moments worth repeating. Match the transcript to distinctive events such as a stop, a long lever hold or a reversal. Retain the game clock and receiver clock separately.

Verify the model, performance index and drivetrain. Keep data with a different tune separate. A model ID and class do not uniquely identify a tune. Label saturated steering by measured command. A half-stick impression can coincide with a full reported command. Where possible, reserve a fresh repeat that was never used while fitting parameters. Do not fit a flat single-surface model across a collision, menu, reset, terrain transition or a large elevation change.

Check the direction of motion separately from the orientation of the body. A car can rotate quickly and still travel almost straight. Compare the first second from settled motion before attributing a late trajectory difference to steering. Check the initial gear, wheel speeds and yaw before using a rolling start to assess the drivetrain.
