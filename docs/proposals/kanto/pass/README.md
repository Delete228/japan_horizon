# Haruna descent · Kanto 1B

**Can the driver remember the tight second hairpin after one run?** Try B against the regular spacing of A. This original 2D experiment leaves the playable Tokyo Bay map unchanged. The [separate B2 drive](B2.md) shortens the approach, reshapes the turns and varies the shoulder width. The measurements below describe A and B.

![Downhill plan, both switchback layouts and shared elevation profile](pass.svg)

[Shibukawa City](https://www.city.shibukawa.lg.jp/manage/contents/upload/67d0012a6eff7.pdf#page=12) places Ikaho on Mount Haruna’s northeastern flank in Gunma. [JAF’s Route 33 account](https://jafmate.jp/drive/driveroute_20231120.html) describes the wooded approach from Ikaho, Takane’s view east to Mount Akagi and the open straight near the lake. The study takes those cues in reverse. All geometry, grades and artwork are invented. The sketch begins on the high rim and ends on the approach to town.

## Drive down, then climb back

- **0–2.000 km.** Leave open meadow on a 536 m straight. Let the forest close in through two broad bends. A shorter left and right break the sightline before the first major braking decision.
- **2.000–3.440 km.** The road loses 107.2 m across just 242.7 m of northward displacement. A direct connection would average a 44% slope. Switchbacks spread the drop over 1,440 m. Cut the uphill edge into rock and support the exposed edge. Keep the inside of each bend clear enough to read its exit.
- **3.440–4.552 km.** A shared right turns back across the slope. From km 3.832 to 4.140, ease to a 2% descent. Leave the east side open so the valley appears on the right. It should disappear behind the next spur.
- **4.552–6.732 km.** A sweep feeds a right and left with only 64 m of straight between them. Open the last two bends toward the first inns. On the climb, this short pair comes early. In B the tight middle turn now leads into a 424 m uphill pull.

## Swap only the three bends

The 8 m asphalt width, elevation at every station and both ends stay fixed. Fit two 3.5 m lanes and a 0.5 m margin per side in a future driving prototype. Only horizontal geometry changes.

| Downhill | Midpoint stations, m | Minimum radii, m | Straights between bends, m |
|---|---|---|---|
| A · left, right, left | 2232 / 2720 / 3208 | 40.1 / 40.1 / 40.1 | 344 / 344 |
| B · left, right, left | 2276 / 2848 / 3292 | 55.7 / 26.7 / 37.9 | 424 / 328 |

The entry heads east at (1821.06, 299.05, 1052.20) m on an 8% descent. The exit heads west at (1821.06, 541.71, 945.03) m on a 5.94% descent. Both have zero horizontal curvature at each join.

**First driving test, once paved.** Alternate A/B order between drivers, leaving guidance off. Use the same B600, camera, controls, light and surface, then repeat in the Drift RWD. Record braking station, minimum speed, missed exits and contacts per bend in both directions. After one run, ask which turn requires the largest slowdown and where the valley opens. Offer one more run and record the choice and reason. Rework B if drivers experience its second bend as a surprise even on return.

## Reproduce the geometry

Run these commands from this directory with Python 3.9 or later. The first checks both files against the source. The second deliberately replaces the CSV and the five measured paths in the drawing.

```sh
python3 study.py
python3 study.py --write
```

Filter [centerline.csv](centerline.csv) by variant before joining samples. Each route has 1,684 rows at 4 m intervals of horizontal arc length. The local axes are east, north and elevation in meters. Map these to engine XYZ as (east, elevation, −north). Heading is unwrapped degrees counterclockwise from east. Grade is signed percent along the route. On reversal add 180° to heading and negate grade.

[study.py](study.py) defines each turn by length and angle. Curvature ramps linearly over the first and last eighths, with constant curvature between them. Grade interpolates linearly between stations. The checks cover spacing, heading agreement, slope integration, curvature change, a 26 m radius floor, a 10% grade ceiling, matching joins and nonlocal clearance. Each chord is at most 4 m long. Samples four or more intervals apart must be over 14 m apart. The maximum heading change per interval is below 9°, so neighboring chords also advance in a common direction.

The terrain marks on the sheet are illustrative. Both alignments can now be [driven on desktop](../README.md#drive-the-five-scenes) with hillside cuts, shoulders, barriers and the original elevation profile. The pavement has no crossfall yet. The faster valley return remains a proposal. Keep the two descents separate until the first manual braking comparison.
