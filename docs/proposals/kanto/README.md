# Kanto pilot · The first two drives

**Playable on desktop and AYN Thor.** These drives put the [world design](../../../CONCEPT.md) into practice. Akihabara preserves the relationship between a station exit, its shops and the roads around the tracks. Haruna tests how the sequence of bends feels in both directions. The scenes are separate. Tokyo Bay remains the default world.

**What to keep after the Thor drive.** Preserve Akihabara’s street layout, building placement, widths and quieter return. Use B2 Wide for open country roads and keep B2 for narrow-road comparisons. The [next checks](../../../PLAN.md#next-driving-checks) focus on junction edges, sidewalk transitions, street detail, sound and railway clearance. The [wider proposal](../HONSHU_WORLD_PROPOSAL.md) leaves the size of the island open.

## Drive the five scenes

Run one command from the checkout root. Without a pilot argument the game starts in Tokyo Bay as usual. Each pilot opens in its own scene with the B600, the standard driving model and the same controls as the base game.

```sh
cargo run --locked -p client --bin japan-horizon -- --pilot akihabara
cargo run --locked -p client --bin japan-horizon -- --pilot haruna-a
cargo run --locked -p client --bin japan-horizon -- --pilot haruna-b
cargo run --locked -p client --bin japan-horizon -- --pilot haruna-b2
cargo run --locked -p client --bin japan-horizon -- --pilot haruna-b2-wide
```

- **R or T** returns to the start. **Y** steps through places along the drive. In town the third stop is the Radio Kaikan approach at 439 m. On Haruna press Y three times from the start to approach the second hairpin. This puts the car at 2,550 m on A and B, or 2,082 m on either B2. B and both B2 variants leave 298 m to the center of the second hairpin. The fifth stop on either B2 is the lookout at 3,452 m.
- **M or Select** opens the map. Move with the arrows or the stick and zoom with − and + or LB and RB. **Enter or A** sets a route. **X** moves the car to a nearby drivable point. **Backspace or Y** clears the route. Close the map with **Esc or B**. The current route replaces the suggested line.
- **C** cycles through camera views. Keep the same camera and car across the mountain variants. To drive uphill, use the map to jump to the very end. The car faces back along the road.

### Play on AYN Thor

Open **Kanto Pilot**. Select a drive with the D-pad and A, or tap the name. Press **Start** and select **Change route** to return to the selector. **Return to start** restarts the current drive. **Exit game** requires a second press to confirm. **B** cancels confirmation. The Android system Back gesture while driving also returns to the selector. In the pause menu or atlas, Back first closes the panel. Select opens the map. A sets the route and X jumps to the cursor. Y advances to the next checkpoint while driving. The lower screen follows the active scene and switches to settings on pause.

For local developers the optional ARM64 APK has a separate application ID, `org.japanhorizon.kanto`. It can coexist with the regular local game and its saved settings. Use the same SDK and toolchain as for the standard Android build. Run `adb devices -l` and set `THOR_SERIAL` to the Thor connection shown in the first column. Use that serial even if only one device is listed.

```sh
JH_KANTO=1 ./scripts/android.sh &&
test "$(adb -s "${THOR_SERIAL:?Select the Thor connection first}" shell getprop ro.product.model | tr -d '\r')" = "AYN Thor" &&
    adb -s "$THOR_SERIAL" install --no-incremental -r dist/japan-horizon-0.1.13-arm64-kanto.apk
```

For wireless ADB select the paired connection listed for **AYN Thor**. The normal Kanto player APK requests no network permission. For a live automated test follow the [device ownership protocol](../../DEBUG.md). Only a local debug build allows a direct test launch into DriveActivity with a `pilot` string extra. The regular release script retains the four-ABI game and rejects the Kanto switch for numbered releases.

### What to look for

![The B600 at Radio Kaikan](../../kanto/akihabara.png)

**Akihabara.** Start at Manseibashi, follow the mint guide north and take three lefts. At 460 m the yellow Radio Kaikan sign comes into view. Turn right to follow the original line. On the second run continue straight onto the pavers. Pull into the 15 × 3 m loading bay beside the display windows. Continue past Sofmap, then head south between namco and the occupied railway bays. Look across the zebra crossing for New Akihabara Center.

**Chuo-dori.** On another pass keep going north beyond the railway. Compare the narrow two-lane station approach with the four lanes of the shopping avenue. Continue to the wide junction at north 552 m, turn west and return south on the quieter parallel street. The longer route is available independently of the short mint guide.

**Yodobashi.** Head east on the return street under the station. Turn north, pass under Sobu and turn east at the four-way intersection. Look for the T under the Showa expressway. The JR doors, the indoor market and the walk on the south side of Yodobashi stay closed to cars. See the [street plan](streets/README.md), [store study](streets/yodobashi.md) and [reusable shop parts](../../../crates/presentation/src/mesh/kanto/shops/README.md). Look between the store and JR for the boarding island. Follow the loop around it. The long side of the store runs north to south and the road by the river changes direction gradually.

![Haruna B2 Wide seen from the valley, with the village below and the hairpins on the far ridge](../../kanto/haruna-route.png)

*Follow the climb from the houses at lower left. The road disappears behind the folds in the slope. [See the three hairpins up close](../../kanto/haruna-hairpins.png).*

**Haruna.** At the top, descend toward the wooded section. The three main turns in A have similar radii. In B a wider first turn feeds a much tighter second one. Look for the first braking cue before the bend. Can a driver decide how much to slow down with the map hidden from view? A and B share the same grade and a 406.6 m drop. [B2](pass/B2.md) shortens the approach, shifts the second bend about 61 m east and varies the paved shoulders from 0.4 to 1.5 m per side. It descends 410.4 m. Compare B and B2 in the same car, then repeat with a steady push against the outside rail. There is no through connection to Tokyo or to a separate valley road yet.

**B2 Wide.** Follow the [road comparison](roads/PROFILES.md) with the same car and camera. Keep the first hairpin vista in view at 1,868 m. Each lane widens from 3.50 to 4.40 m between stripe centers. The variable shoulders stay the same. On Wide the outer rail wraps around the Takane pullout. Enter from either direction, stop completely clear of traffic and rejoin. B2 keeps the original rail for comparison.

**Sound.** Listen to the same car accelerating, coasting and sliding, then park in both districts. The [audio guide](../../physics/AUDIO.md) describes five voices, tire contact and three original instrumental pieces per district. A new stream starts a new playback history.

### Reproduce the driving checks

```sh
python3 -B docs/proposals/kanto/streets/export.py
python3 -B docs/proposals/kanto/pass/study.py
python3 -B docs/proposals/kanto/pass/b2.py
cargo test --locked -p simulation --test kanto --test akiba_north --test haruna_wide -- --nocapture
```

The [test driver](../../../crates/simulation/tests/kanto.rs) follows ordinary steering, throttle and brake inputs from rest to a stop. It looks ahead at curvature to plan a safe speed. It never changes the car pose while driving. The following numbers describe one macOS ARM64 run with the B600.

| Drive | Horizontal length | Time | Maximum offset from guide | Speeds at the three hairpin centers |
|---|---:|---:|---:|---|
| Akihabara | 666.85 m | 71.5 s | 0.32 m | — |
| Haruna A | 6,732 m | 312.1 s | 0.48 m | 51.2, 51.3, 51.2 km/h |
| Haruna B | 6,732 m | 312.0 s | 0.83 m | 60.2, 41.9, 49.7 km/h |
| Haruna B2 | 6,204 m | 288.3 s | 1.00 m | 60.2, 42.1, 50.6 km/h |
| Haruna B2 Wide | 6,204 m | 288.3 s | 1.00 m | 60.2, 42.1, 50.6 km/h |

All five runs finished with zero recorded impacts. The city test checks all four wheel positions against street strips and junction aprons. Three additional drives cover the bay, the namco lane and the eastern junctions. See the [chassis notes](../../physics/CHASSIS.md) for the B600 used here. This test cannot measure enjoyment, sign reading time, traffic clearance or a car's limit of grip. The HUD and collision tests also check map projection, continuity at switchbacks, end stops and a short uphill departure.

The [city exporter](streets/export.py) reads the checked street drawing and writes static Rust data only with `--write`. Check the resulting diff when editing the layout. The four mountain drives read the checked [A and B table](pass/centerline.csv) and [B2 table](pass/b2.csv) embedded at compile time. The normal mobile package still opens Tokyo Bay.

## Review the six sheets

From the checkout root, run the following with Python 3.9 or later. Open `output/kanto-review.html` locally. The result is self-contained. Use the tabs, zoom buttons and drag gestures. The source drawings also open separately.

```sh
python3 docs/proposals/kanto/pass/study.py
python3 -B docs/proposals/kanto/pass/b2.py
python3 docs/proposals/kanto/streets/plan.py
python3 docs/proposals/kanto/review.py
python3 docs/proposals/kanto/blockout/build.py
```

| Sheet | What to look for | What is still a guess |
|---|---|---|
| [01 · Kanto](region/notes.md) | Toggle the roads, rail and labels. Compare Inland with Shore from Akihabara to Hamano. | The 15 × 15 km window includes water. Its grid is a trial. A district marker stands for a place, not a finished district. |
| [02 · Akihabara](station/README.md) | Follow the blue road from Manseibashi, the red return and the separate walking route. | Footprints and turns are schematic. A loop around the block could delay the reveal too long. |
| [03 · Exit view](exit.svg) | Start without lettering. Try grayscale. Point to the entrance, then restore color and lettering. | A composition sketch with invented signs and artwork. It makes no claim to measured dimensions, signage rights or game rendering quality. |
| [04 · Haruna](pass/README.md) | Move the slider. The markers compare A and B at equal distance, including the matched elevation profile. | Contours are illustrative. The straight sections of the hairpins may still feel too regular. |
| [05 · Streets](streets/README.md) | Follow **Akihabara streets** from the regional plan. Hide side streets, then restore them to see how to return to the bridge. | The 667 m drive tests the geometry of one approach. The B600 clears the guide. Passing traffic and wheel contact with curbs remain untested. |
| [06 · Tokyo Station](tokyo_station/README.md) | Compare the open forecourt and brick facade at Marunouchi with the roof and curbside activity at Yaesu. | The regional diagram reserves a place for both approaches. The approaches still need scale and sightline tests in 3D. |

The red lines on the regional plan show selected connections between neighborhoods. In Akihabara we expand one line into an avenue, cross streets and shared service access. The station sheet explains the places. Use the street study for dimensions. Keep the ordinary narrow plots and a continuous shop front as the big signs fall away from the station. Vary the widths, setbacks and roof levels in the next pass. Repeating this grid across Tokyo would erase the differences between districts.

## Check the same street in 3D

Compare **Beside namco** with **Toward JR**. A paved lane leads south between the arcade and the shops below the railway. Hide the rail layer in sheets 02 and 05 to see the occupied strip beside the open lane. Check the [ground uses and crossings](streets/README.md#check-both-levels) before adding a shortcut.

Open `output/akiba-blockout.html`. The [3D study](blockout/) uses the same street coordinates as sheet 05. Switch off **Shop lettering**. Compare **JR South** with **Approach**, **Turning** and **After**. The yellow fascia is already visible on approach at 439 m. It gets wider during the turn at 460 m and leaves the frame by 473 m. Compare the side windows, the corner display and the neighbouring frontages in the game. Keep the square pedestrian and the route fixed for that comparison. This camera follows a sampled line and cannot test braking or steering.

## Protect the memory before compressing the map

Use the [place review](../../art/authoring/PLACE_REVIEW.md#akihabara-example) for the station core and the transition to the longer shopping street. Keep the plan and ground-level access checks together.

The first important camera belongs to a person leaving the station. The second belongs to a driver. They have different jobs. Do not put a through road across the forecourt just to show the first view from inside a car.

**At the exit.** Start at JR Electric Town South and look slightly to the right. Frame the tall screen at the arcade, the glass diagonal at Sofmap, the yellow Radio Kaikan entrance and the smaller shop fronts continuing toward Chuo-dori. The [walk from the gates](https://www.c-labo.jp/shop/kaitoricenter/access/), [Sofmap frontage](https://www.gdm.or.jp/crew/2022/0430/437662) and [arcade](https://en.japantravel.com/tokyo/bandai-namco-arcade-akihabara/69652) inform the order. Original shapes and abstract art stand in for advertising. Keep a route back toward the dark electronics stalls under the railway. Try a tiny card shop beside a narrow lane. Protect the contrast with the large [Yodobashi Akiba](https://www.yodobashi.com/ec/store/floor/0018/) volume across the tracks.

**At the wheel.** Drive the 667 m station loop from the bridge past the viaduct and the yellow fascia. Check the turn from both directions. Continue past Radio Center to the colorful avenue, then look for small workshops, cables, piers and service entrances on the quieter return. Keep the first quiet stretch free of another major attraction. The target is a driver who can find the entrance without guidance and come back another way. Record where they slowed down or missed it. If the view appears only after the turn, move the corner or open a sightline before adding signs.

**In the mountains.** The separate northeast descent toward Ikaho sits beyond the regional square. Hold the profile and endpoints fixed. Compare an even sequence with a broad opening left, tighter right and intermediate left. Then drive uphill. A strong downhill sequence can be dull on the climb. Only a driven comparison can settle the choice.

## How to judge scale

Start with the order of places and the time between choices. Keep the car, doorways, lanes and clearances at usable scale. Remove repetitive intersections before shrinking a neighborhood. Protect the approach, view and departure of each selected landmark. Count quiet seconds and opportunities to return by a different road. Do not use a guessed area from a commercial game as a measurement.

The first draft makes the coastal route both shorter and potentially faster. This risks making the neighborhood route irrelevant. Compare the routes at the same speed first, then drive freely. Before adding more coastline, test whether the rivers, ordinary streets and shortcuts make the inland return worth taking. Consider the larger window only after a timed drive shows a transition needs space.

## Next playable checks

1. Repeat the [continuous drive](../../art/authoring/PLACE_REVIEW.md#drive-across-the-boundary) with the same car and camera. Check shop detail with lettering hidden. Compare the Yodobashi loop, the angled sidewalk and the avenue taper on the plan, both maps and the road.
2. Check the structures below Sobu and the route under JR from both sides. Confirm both entrances before adding a vehicle connection beside Yodobashi. Keep the Tokyo Station approaches in a separate study.
3. Compare B2 Wide and B2 on the second hairpin in both directions. Keep banking and shoulder widths fixed in a lane test. Confirm that a car can pull completely off the road at Takane on Wide.
4. Replay the same inputs on Thor and PC with the same tune. Review differences in trajectory, contact and braking. Reduce decorative detail before sacrificing a route cue or changing gameplay.
5. Run the separate streaming trial before joining districts. Mark unsupported rewind or travel scenarios pending. Record device timings and thermal behavior on a sustained drive.

No source map tiles, private records, commercial game assets or imported coordinates are included. See the individual sheets for geography references. The maintainer judges recognition and enjoyment.
