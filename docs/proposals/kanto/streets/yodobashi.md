# Yodobashi Akiba · two approaches

This is an original, compressed street study in the [Kanto pilot](../README.md). It uses the local meter grid in [plan.py](plan.py). The public references below informed relationships and visual cues. The geometry, travel distances, clearances, signage and tenant mix are design choices. No photos, traced footprints or map data ship with this scene.

## What to preserve

- From the station street, see the glazed base and low screen first. A large stone wall with grouped advertisements turns toward Kanda Myojin-dori. The station intersection has four arms.
- Going east along the north wall, find the second corner by the high deck over Showa-dori. The street ends in a T here. A shuttered service face follows the corner. The vehicle route runs under both the expressway and the crosswise Sobu tracks.
- The shop row under Sobu and the occupied bays under Yamanote stay solid with or without the elevated geometry. Between Yodobashi and the Sobu shops, the southern walk stays closed to vehicles at both ends. There is no garage shortcut, entrance to the store or ramp to the elevated road.

## Evidence and interpretation

[Tohata's project description](https://www.tohata.co.jp/works/?mode=show&seq=317) describes the stone finish, lower show windows, nine above-ground levels and southern pedestrian link from the station plaza toward Showa-dori. The [B1–1F guide](https://www.yodobashi-akiba.com/information/information_b1_f1.html) lists food counters, a bakery and services. The [store diagram](https://image.yodobashi.com/cms/original/Z120700/v002/pdf/0018.pdf) identifies several entrances and the large screen at entrance 2. The [Yunika display brief](https://www.yunikavision.jp/news/nF6STv4E) places it across from JR Central Gate and gives a 9.85 × 3.12 m display. The west wall uses a similarly proportioned panel with original in-game graphics.

The [TX station plan](https://www.mir.co.jp/en/howto/route_map/assets/pdf/2024_01_en.pdf) distinguishes the station square, JR connection and Kanda Myojin-dori exits. The [store access page](https://www.yodobashi.com/ec/store/map/0018/) confirms underground parking. Its exact ramp and service door locations are outside this experiment.

[Townphoto's street sequence](https://townphoto.net/tokyo/akihabara5.html) documents the southwest and southeast approaches, the eastbound street ending at Showa-dori and the Ueno expressway overhead. The [Tokyo accessibility guide](https://www.daredemo-tokyo.metro.tokyo.lg.jp/en/facility/shopping/40344/) and [hotel access photographs](https://www.keikyu-exinn.co.jp/en/hotel/akihabara/access.html) inform the curved advertising surface, large graphics and the view across a crossing. Advertisers change. The paired faceted upper corners, colored poster choices, shutter placement and overhead structure dimensions are interpretations for recognition at speed.

## Check the east side

Compare the same car, camera and time of day on both approaches. Start with the view from the bridge at the south end of the station street. Look past the filled shop bays to the west entrance. Then head east at northing 192 and turn south under the expressway. Repeat from Showa-dori looking north. Try hiding all lettering. The contrast between the two junctions should survive. Whether drivers can actually distinguish them in motion remains an open test.

| Check | Pilot result in meters |
| --- | --- |
| Store footprint and height | 53 × 28 envelope, two 5 × 5 corner cuts, 1,459 m² footprint and 44 high |
| Regular setbacks | 4 to west and north walls, 5 to the service wall on the east |
| Southern walk | 7 between walls before projecting awnings, piers and rails |
| Pier at (266, 162) | 1.12 from the foot to the road, about 1.93 to the facings at the narrowest allowance |
| Overhead | 11.66 to the Sobu lights, 19.31 to the expressway beam lights and 4.85 between the rail parapet and the expressway girders at the crossing |

In the first offline frame comparison against `78e9b36`, the blank pale wall on the north approach was the store itself. It now shows the curved corner, stone courses and station screen. Looking into the southern walk shows occupied shopfronts on both sides, with the pedestrian fence in front. The Showa views separate the two decks. That comparison exposed repeated windows and open canopy ends, addressed in a second detail pass.

The service-side pier originally left about 0.93 m behind its foot. Moving the east wall back one meter opened that route without moving the supports or narrowing a lane. A shallow strip of opposite storefronts closes the view from the T at the study boundary. The study makes no accessibility or live train clearance claim. The overhead road has no simulated traffic. Run `python3 -B docs/proposals/kanto/streets/export.py` and `cargo test --locked -p presentation eastern_underpasses_leave_both_carriageways_open` from the checkout. The visual test checks that low transit geometry clears the two streets at the crossing. The [simulation tests](../../../../crates/simulation/src/akiba.rs) check the supports against the road plan.
