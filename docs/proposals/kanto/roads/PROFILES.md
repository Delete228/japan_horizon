# Kanto road profiles

**Keep the small approach legible beside the avenue.** Try the same car on a two-lane street, in the outer lane of Chuo-dori and on the pass. On Haruna compare B2 with B2 Wide before reaching the lookout. At the lookout the parking area introduces a second change.

These are authoring rules for the [playable study](../README.md). The public references below inform proportions and placement. All pilot dimensions are authored in meters. No survey, photographs or real traffic restrictions are embedded.

## Choose a profile before generation

For a specific place, start with building outlines and approximate street axes from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Use World Store for visual reference only. Do not import the full dataset or extract geometry or measurements from Google. Treat [`width`](https://wiki.openstreetmap.org/wiki/Key:width), [`lanes`](https://wiki.openstreetmap.org/wiki/Key:lanes) and [`highway`](https://wiki.openstreetmap.org/wiki/Key:highway) as clues.

Roads independently checks lane count, direction, use and available width against permitted evidence such as published cross sections and street views cleared for review. Distinguish through lanes from turning, loading and parking space. Choose by segment function.

| Situation | Starting profile | Check separately |
|---|---|---|
| Shared delivery access | 5 m shared strip | Bay, doorways and walking space |
| Two-way approach or return | 6.5–7 m near shops, 8 m on the existing link | Sidewalk on each side and turning clearance |
| Four lanes under a deck or beyond it | 14 m at the piers, 18 m on open Chuo | Transition length, supports and planting space |
| Open country road or pass | 4.40 m per lane as on B2 Wide | Preserve shoulders separately. Check the uphill and downhill views |
| Deliberately narrow pass | Start with the 3.50 m B2 comparison | Document the constraint and check passing and recovery space |

Before generation, Roads sends World Builder the segment limits, lane roles and widths, transitions, crossings, sidewalks and shoulders by side. Include the evidence, unresolved dimensions and the reason for each departure from the reference.

## Measure a lane

Take a section perpendicular to the road axis, away from a junction, taper or stopping bay. For a dashed boundary, measure through a painted dash. Record the distance between stripe centers `L`, the two paint widths `a` and `b`, and the clear gap `L − (a + b) / 2`. Measure the remaining shoulder to the inner face of the rail separately. A stripe has no collision.

| Section | Full paved width | Through lanes | One lane, centers | One lane, clear | Use |
|---|---:|---:|---:|---:|---|
| Service alley or shared station access | 5.00 | Shared | — | — | No lane divider. Check openings between posts and around turns |
| Small local approach | 6.50–7.00 | 2 | 3.05–3.30 | 2.90–3.15 | Trial near Radio Kaikan, before the pavers |
| Existing local link | 8.00 | 2 | 3.80 | 3.65 | Check the older grid and returns |
| Arterial at the constrained crossing | 14.00 | 4 | 3.40 | 3.25 | Retain pier clearance |
| Open shopping avenue | 18.00 | 4 | 4.40 | 4.25 | Accepted on open Chuo |
| Original A and B | 8.00 | 2 | 3.50 | 3.355 | Fixed 0.50 shoulder on each side |
| B2 | 7.80–10.00 | 2 | 3.50 | 3.355 | Variable shoulders |
| B2 Wide | 9.60–11.80 | 2 | 4.40 | 4.255 | Same shoulders, excluding the pullout |

**City.** Read the physical width `W` from each [Street](../../../../crates/simulation/src/akiba.rs). The [paint profile](../../../../crates/presentation/src/mesh/kanto/streets/profile.rs) sets edge stripe centers 0.20 in from either edge. Divide `W − 0.40` equally among four arterial or two local lanes, with 0.15 paint. At 14 m the center offsets on one side are 0, 3.40 and 6.80. At revision `979e6c1` they were 0, 3.50 and 6.65 with paint widths 0.17, 0.18 and 0.13. The outer gap grows from 2.995 to 3.25 while the inner gap falls from 3.325 to 3.25. Keep the accepted contrast between the approach and avenue in the [street plan](../streets/README.md). The renderer cannot choose or widen a street.

**Mountain.** The [pass mesh](../../../../crates/presentation/src/mesh/kanto/haruna.rs) uses 0.15 center paint and 0.14 edge paint. At each [B2 sample](../pass/b2.csv) retain `shoulder = half_width_m − 3.50` on both sides. The 0.40–1.50 from stripe center to rail leaves 0.33–1.43 beyond the paint. Use `L + shoulder` as the ordinary offset to either rail. For controlled comparisons put the downhill car at `−L / 2` relative to the axis, with right positive. Normal starts, Y and map jumps retain the centerline.

For the [1.625 m Trueno and 1.875 m SUV](../../../physics/CHASSIS.md), centering the car between the **inside edges** leaves 0.865 and 0.740 per side on B2, then 1.315 and 1.190 on Wide. Starting midway between **stripe centers** shifts 2.5 mm of that room from the center stripe to the shoulder side. These are straight, aligned body clearances. Check overhang in a turn. The resulting gaps span 2.06 and 2.62 Trueno widths. The player's perspective comparison suggested more correction room. A curved stripe and an oblique camera make screen ratios unsuitable for setting meters.

**Use length as a second scale check.** The B600 Trueno measures 4.205 m from nose to tail and 1.625 m across. One B2 Wide lane exceeds that length by 0.195 m between stripe centers and 0.050 m between paint edges. Compare a length marker across one lane on a straight in plan, away from the shoulder. Keep the car facing forward for the driving test.

The player's visual estimates from another game suggest about one car length plus 0.5 m on a pass and plus 1 m on some open country roads. These are approximate impressions. If testing the idea, compare about 4.7 m on a pass or 5.2 m on an open stretch with the accepted 4.40 m, using stripe centers for all three. Keep shoulders, centerline, grade, car, speed and camera fixed. Check the space to correct a slide and whether the bend still rewards judging entry speed. Retain the baseline pending playtest.

## Fit the street to the site

1. **Keep a common ground plan.** Match east, north, elevation, heading and grade at each join. Use the exported strips, junction aprons, loading polygon, piers and closures. Follow `ground(north)` across the whole Manseibashi approach, including transverse paint and sidewalks. The 1.25 m rise over 38 m has a peak grade of 4.93% with cubic easing. Preserve the water cut. Check the deck and ground separately with rail visible and hidden. A crossing on the drawing grants no turn through a station or an occupied bay.
2. **Ease a width change.** Where straight segments of the same class meet, move the stripes inside the wider section. Allow 12 m per meter of edge shift with a minimum run of 6 m. Limit the run to the wider segment, or half of it if both ends taper. On segments longer than 6 m use `t²(3 − 2t)` for the fraction of the shift after fraction `t` of the run, giving zero slope at each end. On shorter steps use linear interpolation. For example, the `29ec54e` trial widens Chuo in four 6 m steps of 14.5, 15.5, 16.5 and 17.5 m from N160, then reaches 18 m at N184 before the N192 junction. From 14 to 18 m on a long block the run is 24 m. Halfway, the edge stripe center is 7.80 m from the axis. Keep the exact pavement supplied by the plan. On a changing alignment measure from each segment normal. Clip markings to the clear distance between aprons, project the deck shadow onto the strip and keep each side of a pedestrian crossing within the corresponding edge. A physical taper requires matching surface and route checks by World Builder. Reserve the full pier envelope before starting the flare.
3. **Protect the turn.** Break paint, gutters and street furniture where the cross street or apron reaches the approach. Place zebra bars across the usable width, with a stop bar on the approaching half only. Check both directions with left-hand traffic. Keep the waiting area, corner view, loading bay and return beside namco clear. Face signs toward incoming cars. Check the view from a low car before repeating a tree or signal.
4. **Allocate each side independently.** Start at 2 m along namco, 1.5–2 m on service streets, 3.5 along `loading` and 2–3.5 on local streets. Keep the constrained bridge margin of 1.56. Try 3.5 at busy storefronts and up to 5 where a tree row needs another 1.5 or people wait at crossings. Widen into available space, easing back toward doors, supports and corners. Measure the narrowest clear walk after furniture. A facade setback may include private space. Skip a tree or hedge where the crown, trunk or foliage would intrude. Draw solid fences and bollards only on actual collision geometry. An opening requires the corresponding change in that geometry.

**Sightline check for new blocks.** Try looking along the lane from 1.20 m above the road to a 0.10 m target 30 m ahead, then inspect both ends of the zebra from that approach. Check signs, branches and piers separately from parked vehicles. The first check borrows the [MLIT definition of sight distance](https://www.mlit.go.jp/road/road_e/q4_standard.html) and the [Article 19 example at 30 km/h](https://www.mlit.go.jp/road/road_e/q4_standard_2.html). It is a proposed visibility probe. Keep the game camera unchanged for the driving comparison.

## Shape the drive in both directions

On rolling ground, draw the longitudinal profile alongside the plan. A straight can rise toward a crest, turn and reveal a descent, or keep climbing at a different grade. Vary the length and strength of climbs with the land. Ease changes of grade through crests and dips while keeping a clear sense of ascent. Avoid periodic waves, short bumps at joins and artificial undulations across flat districts.

Drive the same stretch uphill and downhill with the same car and camera. Check the horizon before the crest, when the next bend becomes readable, how much road the player can see on the far slope and whether the tires stay settled through the transition. Preserve the view back up the switchbacks as carefully as the view down. Keep long views available from the moving car. Add a turnout sparingly where stopping reveals a distinct view and safe space exists to enter, park clear and rejoin.

## Fit the road to the slope

Use the [B2 grade and shoulder transitions](../pass/b2.py) along horizontal distance. Keep zero crossfall in this comparison. Follow the contour, cut into rising ground and tie the outer edge into a descending bank. Use a retaining face where a cut would occupy an adjacent road. Test the terrain against **both** legs at a switchback. Keep the downhill view across the lower bends open at 1,768, 1,868 and 1,968 m, without raising the bank or adding a screen of trees.

At Takane widen only the downhill right edge of Wide from 3,388 to 3,516 m. Return the outer rail smoothly to the normal shoulder at both ends. Leave the through lanes and the uphill driver's right shoulder unchanged. At Y5, 3,452 m, the ordinary Wide rail offset is 5.90 m. Test projection past 7 m into the bay, parking with the full car outside the through lanes, rejoining both ways and containment at the outer edge. Check the same spot in navigation and on both maps.

**Find it on B.** Add 528 m on this lower section only. Compare the 33 samples at four-meter intervals with the B rows in [centerline.csv](../pass/centerline.csv) from 3,916 to 4,044 m. All headings agree to the stored precision. The midpoints at 3,452 and 3,980 m both face 62.70149° counterclockwise from east. Elevations are 932.1603 and 920.8800 m respectively. B provides an open view. Its existing rail remains closed. The [first hairpin](../pass/B2.md) has a different offset of 408 m.

## Check against Japanese roads

**Straight sections.** [MLIT, Road Structure Ordinance, Articles 5 and 8](https://www.mlit.go.jp/road/road_e/r1_standard.html) lists ordinary Type 3 lane widths of 3.50, 3.25, 3.00 and 2.75 m for classes 1 through 4 respectively. The 3.50 m outer lane plus a 1.25 m shoulder in class 1 totals 4.75 m. This combines two distinct spaces on a divided road. Keep the shoulder separate in the mountain comparison. There is no 4.70 m standard through lane in this table.

**Tight bends.** [Articles 17 and 18](https://www.mlit.go.jp/road/road_e/q4_standard_2.html) describe widening through a transition. [Kumagaya's design report, figure 2.28](https://www.city.kumagaya.lg.jp/about/soshiki/sangyo/mitinoekiseibi/oshirase/boshuyoukou.files/kihonsekkeizumen.pdf#page=50) gives 1.25 m of additional width per lane for the listed ordinary roads in the 26 to under 32 m radius band. The [second B2 bend](../pass/B2.md) reaches 27.1 m. Its game lanes are already generous. For a first comparison ease from 4.40 to 4.70 m per lane and back there, with the same shoulders. The 0.30 m increase is a playtest proposal. Keep both ends and the rest of the route unchanged. Check speed choice, steering corrections, contacts and visibility in both directions.

| Public example | What carries over |
|---|---|
| [Tokyo's Radio Kaikan observation](https://kingsalmon.metro.tokyo.lg.jp/progress/experiment06/singular-perturbations.html) recorded both vehicles and pedestrians. The [Electric Town association](https://akiba.or.jp/pedestrianzone) describes a roughly 570 m Sunday pedestrian zone along Chuo-dori between Manseibashi and Sotokanda 5. | Keep the slow shared frontage distinct from a long shopping axis. The pilot models the avenue when open to cars. Neither source determines its lane widths. |
| [MLIT worked example 31, p. 1](https://www.mlit.go.jp/common/001293307.pdf#page=1) applies Article 5(4) to increase 3.25 to 3.50. The [Route 357 Suehiro Bridge notice](https://www.ktr.mlit.go.jp/chiba/chiba00635.html) specifies a temporary change from 3.50 to 3.25 on two Tokyo-bound lanes during works. | Separate ordinary lane dimensions from local constraints. Both 4.40 game profiles deliberately exceed these examples. |
| [MLIT marking circular, table and note 4](https://www.mlit.go.jp/notice/noticedata/sgml/070/79000121/79000121.html) lists 0.15 for urban lane dividers and edge lines and discusses usable space lost to center paint. [MLIT's shoulder explanation](https://www.mlit.go.jp/road/soudan/soudan_06_04.html) cites 0.50–1.25 on ordinary new or rebuilt roads. | Report centers, clear gaps and side margins independently. The pass retains its existing stripe widths and extends beyond that general shoulder range at both ends of the scale. |
| [Road Structure Ordinance, Article 11(3–4)](https://www.mlit.go.jp/road/road_e/q4_standard_2.html) distinguishes ordinary and busy walks and adds space for trees. [Route 14 Ryogoku](https://www.ktr.mlit.go.jp/toukoku/toukoku00038.html) specifies 5 m sidewalks on a planned six-lane section. [Kawasaki Route 15](https://www.ktr.mlit.go.jp/kawakoku/kawakoku_index013.html) made room for planting and cycling by reducing the median from 13 to 6 m. | Budget planting by block and available space. Keep ordinary shop approaches narrower. Check corner and pedestrian visibility using [MLIT greening guidance §2-2(2–3)](https://www.mlit.go.jp/common/001085089.pdf#page=3) and [Article 27(2)](https://www.mlit.go.jp/road/road_e/q4_standard_3.html). |
| [JAF's Route 33 account](https://jafmate.jp/drive/driveroute_20231120.html) describes the wooded climb from Ikaho, the Takane view and the long high straight. [Takane’s site description](https://tabi-mag.jp/gu0324/) places parking beside a viewing deck near bend 23. | Reverse that sequence for the descent. Protect views and exposed slopes following [MLIT road design §§3-1 and 5-2](https://www.mlit.go.jp/road/sign/kijyun/pdf/2017dezainshishin.pdf#page=2) and [barrier guidance §§1-2 and 2-1](https://www.mlit.go.jp/notice/noticedata/sgml/070/79000131/79000131.html). The side, grade and station of the playable pullout are design choices. |

**Thor playtest decision at `b2c4482`.** Use B2 Wide for new open country roads. The player liked the extra correction room in both directions. Keep A, B and B2 intact as narrower references. Compare one eased local widening on a tight hairpin with Wide using the same car, approach speed and camera. Preserve the views across the lower bends from above, back up the pass from below and from Takane.

Keep the existing street widths and building positions in Akihabara. The junction edges and sidewalk transitions still need work. Fit each corner to its incoming curbs with tangent joins. Test a T, an oblique crossing and the station loop. Check both edges of the angled sidewalk and the full narrowing and widening on Chuo. The circular aprons and stepped pavement in this revision are temporary. Review the surface, collision, both maps and the driver's view together before applying the result elsewhere.
