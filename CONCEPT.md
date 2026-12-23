# Driving through Japan

[Play the game](README.md) · [Development plan](PLAN.md) · [Architecture](ARCHITECTURE.md)

**Make a place you can navigate from memory and a road you want to drive again.** Japan Horizon is an offline, open-world driving sandbox. You might recognize the turn by a yellow shop entrance, take the wrong street on purpose and find a quieter way back. A mountain road should give you a reason to turn around at the bottom and drive it uphill.

We design first for a handheld and gamepad, with native Android support. On a computer you can both play and build the world. Contributors can work on one stretch of road, a building style, a car or a race. Players can pick a car and start driving without unlocking it through a career.

**Playable today.** The standard game starts in Tokyo Bay. The [Kanto pilot](docs/proposals/kanto/README.md) offers Akihabara and four versions of a Haruna descent as independent drives. Both worlds use the same five cars. You can explore, drift, navigate and jump to a road.

**Longer term.** Imagine saving a familiar drive from Akihabara to Asakusa as a sprint, then trying to catch a friend’s ghost. Traffic, races, rewind, downloadable districts and online play below are design goals. The [roadmap](PLAN.md) separates them from the current work.

## 1. Local scale and shorter journeys

The original goal was to reproduce real distances across Honshu at 1:1 scale. We now choose where to spend distance. Kanto is the first region we are building this way. The [island proposal](docs/proposals/HONSHU_WORLD_PROPOSAL.md) explores how far this could extend. Its boundaries, route lengths and settlement counts are open.

- **Protect a familiar place.** Start from the views people remember, then check the plan. Preserve street angles, the order of turns, building orientation, open spaces, levels and the sightlines that make the next turn legible. At Akihabara this includes the station exits, Radio Kaikan, the shops under the tracks and the boarding loop beside Yodobashi.
- **Design the transition.** Keep enough ordinary streets for a second route home. Let shop fronts give way to offices and service entrances gradually. Drive from the detailed core into the next blocks and back at the same speed. A quieter street still deserves the same care.
- **Shorten the journey selectively.** Remove repeated blocks or design a new connection where it improves the drive. Keep a long approach when it sets up a view or a braking decision. Set lane widths and clearances in meters. Check grades and sightlines with the car and camera in motion. Each place has its own constraints, so there is no global shrink factor.

Tools suggest layouts, assemble reusable parts and check geometry. Authors and agents choose what stays, place buildings, shape road profiles and check the result from a moving car. Keep reviewed decisions stable across rebuilds. See [district design](ART_DIRECTION.md#author-a-district) and the [place review](docs/art/authoring/PLACE_REVIEW.md).

**Future regional installation.** The aim is to connect finished areas without loading screens. We intend to package districts and connecting roads separately so players can keep the places they want offline. Shared materials and models can serve many districts. Measure installed size and streaming on a representative drive before choosing the extent of the map. The [capacity estimates](ARCHITECTURE.md#budgets) include the old full-island scenario for comparison.

## 2. Handheld play and native Android

On long drives with a gamepad, the car should respond immediately to the stick and triggers. The expected primary device is the AYN Thor Max with 16 GB of memory. Keep the road, car and speedometer on the upper screen. If Android provides access to the lower screen, use it for the map, navigation, events, fast travel and eventually music. Every feature must also work on a single screen. Additional test devices are the Galaxy S23 Ultra and Galaxy Z Fold7. The car should behave the same on desktop.

Target a steady 60 fps after half an hour of play and a power-saving 30 fps mode with the same physics. Our initial assumptions are 720p for the 3D scene, 120 Hz for physics and up to 2.5 GB of game memory. At 250 km/h, crossing a chunk 250 m wide takes 3.6 seconds. Consistent performance at district boundaries matters more than peak frame rates on an empty street.

## 3. A purpose-built engine

We’re writing the core in Rust, with our own simulation loop, world loading, vehicle model and rendering tailored to driving. Our working set of libraries includes wgpu and WGSL for graphics, winit for windowing, glam for maths and Rapier for contacts and rigid body dynamics. Android uses native integration through the NDK. We can adopt individual Bevy components where they offer a concrete benefit. We judge success by smoothness, input latency and energy use on the device, along with how easy the code is to extend.

## 4. The game, world preparation and tools

You can drive the same section yourself, have a bot test it or open it in the editor. The world builder turns source data and author edits into ready-to-use packages. The game client handles visuals, sound and input. Vehicle simulation and race rules run without a display or services. Tools for authors and agents use the same validation rules. A future server will be able to run the same simulation.

## 5. Roads, rivers, bridges and interchanges

Preserve the approach, the view through each turn and the way out. Choose a [road profile](docs/proposals/kanto/roads/PROFILES.md) for the street’s use. Measure lanes, shoulders and sidewalks separately. Ease changes in grade and width through a turn. One road profile should determine the surface beneath the wheels, the edge of the asphalt, road markings and curb placement. The key test is crossing a junction and a bridge joint at speed without bouncing or jolting the camera.

Each road needs linked descriptions of traffic flow, physical surface and appearance. That way the driver, traffic and a bot can all use the same exit ramp. Reconstruct unknown terrain with smooth transitions to known elevations. Preserve river locations, transitions between levels and the sequence of bends. Artistic adjustments must be local and verifiable.

For a complex interchange, give an agent the geodata, viewpoints, boundaries and a list of problems. The agent checks gradients, supports and barriers, drives every branch and submits a reproducible correction. The work survives updates to the neighboring block.

### Checked sources and limitations

For a close reconstruction, begin with OpenStreetMap building outlines and approximate street axes. Use World Store to compare the relevant area. Roads checks lane counts and widths independently before generation. Keep simple footprints. Simplify complex outlines only after checking the silhouette, entrances, collision and sightlines. Supplement the comparison where a specific question calls for it.

| Source | How to use it | What to check |
|---|---|---|
| [OpenStreetMap, Kanto extract](https://download.geofabrik.de/asia/japan/kanto.html) | Building outlines, approximate street axes, connections, bridges and tunnels | Permitted turns, gaps, private access roads and crossings at different levels |
| [Project PLATEAU, Chiyoda, 2025](https://search.ckan.jp/datasets/www.geospatial.jp__ckan__dataset:plateau-13101-chiyoda-ku-2025) | Building volumes, road surfaces, terrain, bridges and, in places, vegetation and street furniture | Coverage of each layer and alignment with OSM. The dataset’s release year doesn’t guarantee that all features were surveyed at the same time |
| PLATEAU for [Taito](https://search.ckan.jp/datasets/www.geospatial.jp__ckan__dataset:plateau-13106-taito-ku-2025) and [Chiba City](https://search.ckan.jp/datasets/www.geospatial.jp__ckan__dataset:plateau-12100-chiba-shi-2024) | Reference material for comparison with Akihabara | Choose sections and check precisely what is available there |
| [GSI elevation models](https://service.gsi.go.jp/kiban/app/help/) | Base terrain, including rural areas. Grids with 1, 5 and 10 m spacing are available with varying coverage | Ground elevation under a bridge differs from the height of the roadway |
| [PLATEAU VIEW](https://plateauview.mlit.go.jp/) | Visually survey blocks before import | Which shapes give the skyline its identity and what we’ll need to add |

The [Chiyoda coverage map, pp. 1–2](https://assets.cms.plateau.reearth.io/assets/06/bd0804-692f-417a-8286-f6803353ef65/13101_indexmap_op.pdf) suggests starting with cells **53394631** and **53394641**. Around Akihabara, green on the first page marks sections with detailed street furniture and vegetation. On the second page, green marks detailed roads. The lines overlap only in part. That gives us a reason to drive both parallel streets and compare the results with different levels of source coverage. We haven’t checked the contents of individual CityGML features yet.

PLATEAU levels of detail describe what the source data contains. We choose separately how much to simplify models for phones. Pay particular attention to [PLATEAU’s note on zero road elevation up to and including LOD2](https://www.mlit.go.jp/plateau/learning/plateau-development-chart/). A bridge needs its own longitudinal profile with smooth approaches. Simply draping the road over the terrain could send it down toward the water.

During world preparation, record the source, version and terms of use of each layer. Before publication, check attribution and the terms for distributing derivative databases against the [OSM Foundation guidelines](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) and check the license for the specific PLATEAU release.

## 6. Low-poly Japanese streets

Akihabara is the first playable example. Asakusa and Chiba are candidates for comparison. When comparing districts, use the same car, camera, palette and time of day.

| Place | What should come through without the district name | Main risk |
|---|---|---|
| Akihabara | Shops on multiple floors, signs large and small, the shadow of an overpass, narrow spaces behind shops | A turn gets lost in a jumble of colors |
| Asakusa | Small shops mixed with homes, awnings, tight streets, access to the water | Turning the whole district into a historical stage set |
| A suburb in Chiba | Low buildings, signs above parking lots, a second-hand shop with an unusual café or shop opposite | A featureless highway lined with identical boxes |

We still need to identify the exact location for the HARD OFF / BOOKOFF / OFF HOUSE scene. For now this describes the scene we want. Chiba Prefecture extends well beyond the city of the same name.

Compare two treatments of the same geometry. The first uses broad areas of color and nearly flat façades. The second keeps the same forms but adds recessed doors, projecting awnings, balconies, contact shadows, a few materials and highlights. Compare a still frame, a slow drive past and braking at speed. It’s a good sign if the place remains recognizable with the lettering on signs switched off.

Use common building types across the country. An electronics shopping street, low-rise housing, roadside retail, offices, a neighborhood around a station, an industrial zone and a mountain village can sit side by side. Vary proportions, roofs, materials, colors and planting by region. Unique buildings such as Tokyo Tower, Tokyo Skytree and Nintendo’s office in Kyoto can be made separately. They should also serve as landmarks from a distance.

### Anatomy of a building

**The district sets the character, the street sets the rhythm and each façade responds to its surroundings.** Consider a corner building with an electronics shop and small businesses renting space upstairs.

| Side | What the driver sees | What determines the design |
|---|---|---|
| Main street | A shop window in several sections, a recessed entrance, a vertical sign and tenant plaques by the stairs | Façade width, street type, number of floors and use of the premises |
| Alley | Roller shutters, a service door, air conditioning units and a couple of crates | Loading area and clear passage width |
| Wall facing a neighbor | An almost blank wall | Distance to the next building |
| Roof | A parapet and the silhouette of equipment | Visibility from the road or an elevated roadway |

First decide **who occupies the premises**. If there’s a music shop on the third floor, repeat its color on the small plaque by the entrance and the third-floor sign. When the shop closes, its window goes dark but the light above the stairs stays on. Details like these make sense and help drivers remember a turn. Create original brands and graphics and use a vetted vocabulary for Japanese lettering.

Vary the mix of buildings and tenants in neighboring blocks. There are more small shops near the station. Office blocks have longer stretches of glazing and wider entrances. Residential streets have balconies, low fences, pots beside doors and small parking lots. Make the transition gradual, with occasional exceptions.

Match trees to their setting. Use a consistent tree species and spacing along an avenue, with gaps for driveways and junctions. In a tight alley, greenery clusters around entrances. In a park, groups of tree crowns and the spaces between them matter more. Poles, trees and vending machines share sidewalk space and leave room to walk.

**Three levels of control.** Use citywide rules, parameters for each block and individual edits. Tie variant choices to stable identifiers for buildings and individual details. Changing trees must leave signs untouched. Store author edits separately and warn if a map update removes the building they refer to. An agent can work from one landmark, the site boundaries and several views from the road. Review the work after rebuilding the district to check that it survived.

### A drive by Manseibashi

It’s evening and there’s still light in the sky. Coming from Kanda, you reach the red-brick viaduct, cross the river on Manseibashi Bridge and enter Chuo-dori. Storefronts line the road ahead and a train passes overhead. Turn a corner and you see the same buildings’ outdoor staircases, bicycles and delivery entrances. You can still hear traffic from the main street. A couple of turns later, you recognize the viaduct again.

This is a target scene. The [playable approach](docs/proposals/kanto/streets/README.md) already includes a short station loop and a longer return west of Chuo-dori. The routes follow the game’s street plan. Artists can use [the former Manseibashi Station and its brick arches](https://visit-chiyoda.tokyo/app/en/spot/detail/355) as a reference.

Try three tests on the same stretch of roughly 1–2 km.

- **Free roam.** Stop, look into a shop window or turn into a courtyard where there’s a way in. The district should be recognizable with the minimap off.
- **Time trial.** One car, your own ghost and a quick restart. There’s a clear braking landmark and room to improve your corner exit on the next attempt.
- **Circuit.** In two or three laps, work out where it pays to lift off earlier and where you can get back on the throttle sooner on exit. If the street layout doesn’t make for an interesting lap, keep it as a sprint.

## 7. The pleasure of driving

**Choose the level of assistance behind the wheel.** On the test figure eight, the driver compares several options with the same car, camera and track. Favorite Forza settings can provide a starting point. Numerical values can’t transfer directly between vehicle models. Judge the result by how well you can turn in, catch a slide and straighten the car on exit. Repeat the comparison on the pass before settling on the level of assistance.

We started with a lightweight rear-wheel-drive coupé. The reference for the second variant is an all-wheel-drive B600 car that the driver chose after comparing several setups. You can feel the weight shift on entry, use the throttle to tighten your line on exit and catch a slight slide with the stick. The player gets a car ready to drive with an automatic gearbox. The developer defines the car’s specifications and the changes allowed. Later, we can expose some parameters to players and allow them to share tunes within the limits of the original car.

You should feel the car’s mass, inertia, suspension movement and load transfer under braking. Tires lose grip progressively and you can hold a slide with throttle and steering. Torque delivery and the differential give the drivetrain its character. You can repeat a good corner exit, and a mistake still leaves a chance to catch the car. Tire noise, vibration and the camera tell you what the wheels are doing. Test precision in the city, then balance and drifting on winding mountain roads. Traffic brings the world to life. The organizer can remove it for a race.

## 8. Mountain roads

The [Haruna study](docs/proposals/kanto/pass/B2.md) is an original road inspired by the descent toward Ikaho in [Gunma](https://www.visit-gunma.jp/en/spots/lake-haruna/). B2 Wide sets the starting width for open country roads at 4.40 m per lane between stripe centers. Leave shoulders separate. Use the narrower B2 when testing the feel of a confined pass. Preserve the view down through the bends and back up the slope. Give a lookout enough room to leave the road completely, and place it where stopping reveals a different view.

Let the terrain shape a straight as carefully as a hairpin. A gradual climb can hide the valley until the next bend. Check how the road crests and falls away before adding another turn. A future Fuji drive would need its own study of the forest, terrain and scale of the mountain.

It’s useful to drive the same route in both directions. Downhill runs bring out braking mistakes and the car’s response as the rear axle unloads. Uphill runs reveal engine performance and grip at the driven wheels. Pay particular attention to retaining walls, gaps in the forest, views from above and the sense of speed on a narrow road.

## 9. Races by players and agents

Save a drive, draw a course on the map or ask an agent to choose a route to suit your mood. Sprints and circuits each support three ways of marking the course, for six combinations in all.

| Method | Sprint from A to B | Circuit |
|---|---|---|
| Barriers only | Exits are closed. You can cut corners within the barriers | Choose your own line on each lap |
| Mandatory gates | Choose your route between gates within the event boundaries | Repeat the same sequence of gates for the specified number of laps |
| Barriers and gates | Exits are blocked and you must pass through gates at key turns | Take every gated hairpin on every lap |

If you can cut a hairpin on a mountain road, the author decides whether to allow that line or place a mandatory gate. Barriers show where you can drive. Gates show where you must go.

**Missing a gate.** A “Checkpoint missed” prompt appears on screen. Turn around yourself or press the recovery button to have the game place the car in a safe spot before the missed gate. Missing a gate alone never triggers automatic relocation. We’ll finalize the button assignments on a gamepad.

**Rewind.** In a solo drive you can rewind a few seconds, pick a moment before a mistake and take control again at the speed you had then. This lets you practice the same corner entry several times. In a local race, opponents, traffic, the clock and checkpoint progress rewind with you. We propose keeping runs that use rewind separate when comparing records. In a live shared session, one player can’t rewind time for everyone else.

**Opponents you can collide with.** A bot learns its line, speed and braking points from a recording of someone else’s run. Its car takes part in collisions. If pushed off the road, the bot steers back onto the course on its own and continues racing from its actual position. A visual ghost remains a separate option for comparing times.

**Before the start** the game identifies all required chunks, checks that they’re installed and prepares the course. If memory permits, the entire working set stays loaded through restarts and repeated laps. On a long route, the game preloads nearby sections with a margin and gradually replaces them with the sections ahead. The loading method leaves the rules, available detours and grip unchanged.

A race is distributed as a small data package with references to the world. Each day an agent can propose 30 routes, test them with bots and publish one to ten good races. Once downloaded, the selection works offline. The first bot uses curvature, braking distance and the shared physics model. A trainable driver remains an option for the future. Players also help judge the quality of the selection.

## 10. Reproducible generation and three forms of online play

**World generation must be deterministic.** With the tools held fixed, the same inputs yield the same game data. Accepted contributions from agents become source material. Network play doesn’t require bit-for-bit agreement between physics simulations on different devices.

1. A catalog of player-created races, subscriptions to collections and event downloads.
2. Leaderboards and ghosts. A ghost shows a drive without colliding with cars. Compare results across compatible rules and road versions.
3. In the longer term, driving together in real time. The initial architecture already includes participants, commands, state snapshots and a single owner of session rules. A future server will confirm the world and results while the client responds to local input without waiting for the network. Building the network service remains a separate project.

## 11. World boundaries and fast travel

Roadworks block unfinished sections with cones, machinery, illuminated arrows, diversion signs and an “Under construction” sign (工事中). The street continues in view beyond the barrier. Remove the roadworks when the district opens. If a district is ready but the player hasn’t downloaded it yet, offer to install it. Temporary race barriers exist only in the race session. Both navigation and traffic account for each type of restriction.

Fast travel takes the player to a safe point that has finished loading. Traveling out of a ranked race ends the attempt. If installation fails, the player can continue driving in the original district.

## 12. Open development and add-ons

Development takes place openly on GitHub. To change a single interchange, building, car or race, all you need is a small example covering the change and any affected neighbors. Source code, tools, original models and geodata have clear provenance. World packages, visual add-ons, cars and events carry version and dependency information. User packages contain data only. The game never loads executable code from them. Cosmetic changes preserve result compatibility. Changes to road access and vehicle behavior require separate checks.

## 13. Risks and success criteria

| Risk | How to tell the solution works |
|---|---|
| Unconvincing handling | On a familiar hairpin you can deliberately adjust your line with the throttle and repeat a good exit |
| Interchange errors | Every intended vehicle connection works and the lower road never triggers a gate above it |
| Districts look alike | You can distinguish Akihabara, Asakusa and a suburb in Chiba without labels |
| Latency, overheating and rising memory use | Controls stay responsive after a long drive, a change of district and several restarts |
| Complexity of a custom engine | The bot, editor and game use the same rules, and a small example runs without the full map |
| Dull or impossible races | A bot checks that the route is drivable and players choose to come back to improve their times |
| World tied to one driver | Two participants in a single local test have independent input and progress |
| Expensive manual adjustments | A new block uses shared rules and edits survive a rebuild |
