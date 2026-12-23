# Japan Horizon · Development plan

[Concept](CONCEPT.md) · [Architecture](ARCHITECTURE.md)

## Current milestone

**Make the two Kanto drives worth repeating before connecting them.** The [playable pilot](docs/proposals/kanto/README.md) puts the station district and the mountain road in separate scenes. Tokyo Bay remains the default world and the figure eight remains available for handling tests. See the [launch commands](README.md#start-a-drive).

Keep the Akihabara layout, the turn past Radio Kaikan, the Yodobashi forecourt, the longer avenue and the quieter return. On Haruna keep the views from above and below, the long climb and the accessible Takane turnout. B2 Wide sets the open-country reference at **4.40 m per lane**. B2 is the narrower comparison.

## Next driving checks

| Work | What to try | What should change |
| --- | --- | --- |
| Junctions and sidewalks | Drive the Yodobashi loop, a T junction, the angled southern street and the 14–18 m change on Chuo-dori | Join the curbs smoothly. Remove protruding circular patches and stepped sidewalk edges. Preserve accepted widths and routes on the road and both maps |
| Street detail | [Drive continuously](docs/art/authoring/PLACE_REVIEW.md#drive-across-the-boundary) from Radio Kaikan past Radio Center onto Chuo-dori and back along the side street | Carry the quality of the station frontage into the avenue. Vary shop colors, signs, window depth and entrances by tenant. Let offices repeat a consistent window style. Keep the return quiet |
| Sound | Compare the same piece while parked, accelerating and sliding on Thor at fixed volume | Make music audible, check the length of silent gaps and keep each engine distinct. Separate the effect of the mix from the choice of music |
| Railway and ground | Review the Sobu supports, occupied bays, the underpass and the low row beside Yodobashi from both ends | Check clearance and actual ground access before opening a route. Keep the district broadly flat with local changes in grade |
| Mountain road | Drive both directions on the same bends with the same car and camera | Preserve the view at the crest. Try widening only the second hairpin to [4.70 m per lane](docs/proposals/kanto/roads/PROFILES.md#check-against-japanese-roads) and easing back to 4.40 m. Compare corrections and contact before adopting it |

Keep handling comparisons separate from scenery changes. Revisit downhill rolling in the B600 and slide recovery in the Drift RWD. Test the same inputs in Tokyo Bay too, since the five chassis and contact rules are shared.

**Before joining districts**, test streaming across a boundary on Thor, including a turn back, a restart and a map jump. Measure frame times, heat, memory and input latency over a sustained drive. Compare wheel contact, braking and reachable roads on desktop and Android. The [Honshu proposal](docs/proposals/HONSHU_WORLD_PROPOSAL.md) leaves the final extent open.

## Original milestone outline

These numbers describe the original sequence of experiments. Work on world design advanced in parallel with driving. Rewind, races, bots and regional streaming remain future work. Use the [README](README.md) for playable features.

| Build | What you can try | What to check before moving on |
|---|---|---|
| 0.0 · Launch | Open one simple scene on a computer and natively on Android. Move the sticks and triggers, put the game in the background and return | Builds are reproducible, axes work independently and the throttle doesn’t stick after a pause. Frame time and input latency are visible |
| 0.1 · First lap | One rear-wheel-drive coupé, automatic transmission, chase camera, speedometer, barriers, a figure eight and quick restart | The car crosses the bridge and drives underneath without catching on seams. You can accelerate, brake, lose grip and regain it. Give the driver a build at this stage |
| 0.2 · Retry a corner | Rewind a few seconds in practice, then cancel or resume. Choose between two development setups for the same car | Resuming preserves speed, gear and slip. History has a memory limit. Compare the setups with identical inputs and choose how the car should feel |
| 0.3 · Race yourself | Sprint and circuit on the same test grounds. Barriers, gates or both. Timer, recovery at a missed checkpoint and ghost recording | Check all six combinations. Drivers can cut corners within the barriers but must pass through every mandatory gate. Rewinding across the finish line must never count a lap twice |
| 0.4 · Opponent | Start with a conventional bot, then try one based on a player’s recorded lap. Both can make contact | The bot can finish a race without guidance from the recording. After a collision it rejoins the race on its own. Rewinding restores both participants and race progress |
| 0.5 · A world larger than memory | A long synthetic route, chunk transitions, leaving the route freely, fast travel, full and staged track loading | After half an hour on the handheld, measure frame times, heat, memory use and latency. The road stays under the car when restarting, turning around or rewinding across a chunk boundary |
| 0.6 · Three streets | Drive the same car through Akihabara’s shopping district, Asakusa’s quiet streets and a suburb in Chiba | Measure data size and build time. Can you recognize the district without a label? Did the custom building survive a rebuild? |
| 0.7 · First drive through Japan | Link the completed sections of Akihabara and Asakusa with a driving route. Explore freely and save the route as a race | The whole route works offline with no gap at the district boundary. Driving under a bridge cannot trigger a finish on top. You can share the course with another player as a standalone file |

## Earlier milestones and technical notes

**0.1.4.** The all-wheel-drive B600 profile works in the client. The [vehicle model](docs/HANDLING.md) covers its internal parameters and limits. On Thor with a gamepad, check throttle modulation, response to partial stick deflection and how the car straightens up after using the handbrake. Follow up with an independent drive on a dry road. The in-game editor and tune sharing are on hold. Rewind remains a goal for 0.2.

**0.1.5.** On the straight, check speed one, three and five seconds after braking begins. After side contact on a bend, measure how long it takes to open a half-meter gap between the body and the barrier. We still need to assess brake modulation on corner entry and pulling away from the outside barrier at partial throttle on a gamepad.

**0.1.6.** Compare B600 response at half and full stick travel at 60, 90 and 130 km/h. In a corner, check how much the car’s path changes in the first 0.3 s and measure body rotation separately. On Thor, assess entry into both bends at partial throttle and recovery from a slide after a brief tap of the handbrake.

**0.1.7.** Four cars, the handbrake at low speed and Thor’s lower screen. In manual tests, compare repeated handbrake taps at 19 km/h and sustained slides on the skidpad at different throttle settings. On a dual-screen device, check switching with the D-pad, pausing, resuming and keeping focus on the upper screen.

**0.1.8.** Check the B600’s quick launch, the Supercar’s acceleration and braking, and how much power the Drift RWD has in reserve. On the same figure eight, assess whether the camera and reflectors help the driver judge speed. See the [comparison scenarios](docs/HANDLING.md#how-to-compare-versions).

**0.1.9.** The skidpad now connects the figure eight to the district. Use Y to reach the straight with a marked mile, shopping streets, Old Town, a rural bend and the gravel road. Use LB to compare steering response in the same car. Record the Drift’s power delivery, recovery from barrier contact, the shift into reverse and the rise in tire noise separately. Next, drive around the district for an extended period on a mobile device and judge the sense of speed on different streets.

**0.1.10–0.1.11.** City streets and country roads now have elevation changes. You can take a detour through courtyards around a block or head into the mountains at the rural fork. Gravel changes grip at each wheel according to tire type. In 0.1.11 we increased building density, added shop windows to side walls and introduced several layers of distant mountains. On the next drive, compare the B600 and Supercar on gravel and check how easy it is to modulate the brakes before a downhill corner.

**Target flow through the code once the session is a separate module**

```text
Stick and triggers
    ↓
apps/client     reads the device and passes on driver commands
    ↓
session         defines the input, snapshot and event formats
    ↓
host            accepts participant input and schedules steps by the clock
    ↓
simulation      computes suspension, tire and engine behavior and body motion
    │    ↕
    │  world    supplies track geometry, surface material and obstacles
    ↓
step result     host publishes position, speed and events
    ↓
presentation    draws the car and road and updates the camera and audio
```

This shows the order of operations. [Architecture § 1](ARCHITECTURE.md#modules) lists library dependencies. Desktop and Android run the same core with different input and window adapters. For automated checks, the same host takes a scripted sequence of inputs without opening a window. Rendering can run at a variable frame rate. We’re testing 120 physics steps per second and targeting 60 fps on the handheld.

**How this helps during development.** Suppose the car turns in too sharply at a hairpin. First replay a single input recording without graphics and inspect the steering angle and tire slip. If the angle already jumps on input, check stick processing. If steering is smooth but grip disappears instantly, inspect the tire model. If the path is smooth and the jerk is visible only on screen, check the camera. This lets us address the cause and keep good physics intact when the camera is at fault.

**The first test track.** Two loops of different radii, a braking straight, a gradual climb onto a bridge and a crossing underneath. A curb and the seam between two chunks help expose suspension errors. A wide exit will let us compare cutting a corner with passing through a mandatory gate. Landmarks before the bend help drivers repeat a braking point without a UI prompt.

**From the start**, include participant and vehicle IDs, independent input, a fixed time step, restorable game state and snapshots for display. Each new player or bot gets a separate input stream. A local session is enough for the first build. Catalog systems, the server, city import and the editor can follow as needed.

**0.1.12.** [Art Workshop](ART_GUIDE.md), a shared surface library, styles for three districts, a vending machine model and initial car body shapes. In the next design experiment, compare the same street at two speeds and check for repetitive façades, window shimmer and road edge visibility on Thor.

**0.1.13.** Pause support, the menu on the lower screen and a choice of filtering settings during play. To test on Thor, open the menu while driving in Electric, compare façade edges and road texture, then resume at the same speed. Separately compare heat and frame time on a long drive with and without 4× MSAA.

**Tokyo Bay preview.** Compare an authored fictional region with the separate map production work. Drive from the station to the temple, cross the bay, leave the pavement and return via the summit. Check whether the driver can recognize the junctions and follow a route after a wrong turn. Review the angular shoreline, distant facades and performance over a sustained drive on Thor before expanding the region.

**Authored Kanto pilot.** The [street drawing](docs/proposals/kanto/streets/README.md) and [Haruna profiles](docs/proposals/kanto/pass/B2.md) now feed playable scenes. Keep their reproducible tests alongside the plan. Use the [current milestone](#current-milestone) for the next comparisons.

## How we’ll tune the car

1. Drive several laps with one setup. Record entry speed, braking point and stick position. Note where the car behaves differently from what you expect.
2. Pick one symptom. The rear may break away abruptly, the car may take too long to straighten up or the camera may lag. Rule out input latency.
3. Repeat the approach from a fixed start or replay a recorded input sequence in a test. Compare two variants that differ by one change. Once rewind is available, repeat from the same instant before the corner.
4. Keep the better variant and test it again on another corner at a different pace. Choose a baseline profile after a hands-on drive. If it still doesn’t feel right, keep working on this step.

## What can run in parallel

Use a shared plan for each road, its ground-level openings and the buildings beside it. Review the drive before extending the same rules to another district. Changes to shared formats require compatibility checks across all consumers.

- **World.** Refine Kanto first. Use [district rules](ART_DIRECTION.md#author-a-district) to select the stretches that need close reconstruction, design shorter connections and check both approaches.
- **Events.** Route editor, headless bot validation, importing another player’s race, a catalog and daily picks. Ghost sharing and leaderboards follow.
- **Driving together.** Start with two participants in one process and input latency checks. Later, add a dedicated server that confirms vehicle states and synchronizes clients. Test networked contact separately from local races with a bot.

## Open questions

- Choose the level of slide assistance on the figure eight. Decide on rewind and recovery button assignments with the controller in hand.
- About ten seconds of history is a starting point for measuring memory use and ease of practice.
- Rewind is allowed in personal practice. Once leaderboards arrive, consider a separate category for runs that use rewind.
