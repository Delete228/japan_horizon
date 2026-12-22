# Akihabara · From the regional line to a street

[Street plan](streets.svg) · [Station sketch](../station/README.md) · [Regional plan](../region/notes.md)

A line on the regional plan represents a city corridor. This 360 × 312 m test draws one such corridor as a 14 m avenue with two lanes in each direction. The 8 m neighborhood streets allow a different approach to the station. The 5 m service lanes are slow shared access. The market, the card lane and the station forecourt stay pedestrian. Every position and dimension here was authored for the game. No survey or imported map is used.

## Try the approach

- Start on the left at the south end of Manseibashi. Drive north under the rail deck and turn left, left and left. Look east from C near (44, 110) toward the yellow corner of Radio Kaikan (80, 95). Turn right before the bollards. Turn right again toward the avenue and left to return over the bridge. The blue trace connects opposite lanes on the same bridge. Do not interpolate across the gap between its ends.
- Compare using the earlier west turn onto the return street, going north along the west street and turning right at the next cross street. Both approaches share the last sightline. Continue north on the avenue for a through route or take the east side of the return street under the station tracks. Outside connections are reserved for later design.
- Check the pedestrian view independently from A near (135, 116). Face the arcade and look right toward the escalator and the yellow entrance. The small electronics stalls sit below the crosswise railway on the way back to the avenue.

## Reproduce the study

From this directory with Python 3.9 or newer, run the first command to check the drawing and geometry. The second writes the study to standard output. The third rebuilds the drawing after editing the parameters.

```sh
python3 plan.py
python3 plan.py --json
python3 plan.py --write
```

Use `plan()` in [plan.py](plan.py) or read the JSON. Coordinates are meters east, north and up. Map them to engine XYZ as (east, elevation, −north). The ground eases from 1.25 m at the bridge down to 0 m at the return street. Sample `ground(north)` consistently over the whole pavement, including aprons. The Kanda spans north −42 to −10 m at the bridge. Its north bank bends south to fit the shops across the Station South crossing. This file is an experiment outside the game’s runtime and Studio formats.

- `roads` gives the axis points, paved width and class. `junctions` lists incident road IDs at shared vertices. Union each apron with the paved strips before meshing. Aprons reserve turning space. Only four extend beyond the wider street.
- `drive` samples a single center-of-car path at intervals of at most 1 m. Circular arcs are tangent to the straights. Minimum plan radius is 7 m. The horizontal drive length is 718.85 m.
- `buildings` and `rail` have counterclockwise footprint rings in the horizontal plane, plus base elevation and height. The 156 masses include six contiguous shells under the north–south railway and a low shop at the far side of the crossing. Yodobashi is represented by its district-facing edge. `bollards` marks the western boundary of the station square.
- `upper` holds the station and hotel silhouettes separately. They add height above occupied footprints. The hotel spans the railway in the study. Keep it clear of the tracks, the Sobu crossing and the lane below.

Checks cover shared crossings, building reserves, overhead clearance, sampled grade, left-hand travel on straights and a 1.25 m margin on either side of the sampled path. The desktop B600 test checks all four tires along the suggested drive and verifies the station lane and occupied strip using body contact. Test opposing traffic, curb behavior and recognition with a human driver before accepting the scene.

## Read the ground beneath the tracks

Switch off **Rail** in sheet 05. A narrow paved lane runs south between namco and the brown strip of occupied shops. In the pilot, `station_lane` reserves a 5 m strip with a 2 m sidewalk on each side. Its single junction is at the south end. The northern end continues on foot into the square. The access lane is excluded from the test drive. The station's east–west public passage is a separate space. The study omits its interior. At the crosswise line, the shaded market and its forecourt are distinct from the underpass on Chuo-dori.

| Deck | Permitted street axes beneath it | Ground use to protect |
|---|---|---|
| Sobu | repair, west, chuo, east | Low shops, Radio Center, atré and station volumes |
| Yamanote | return, north | Occupied bays east of the south lane, clear sidewalks on both sides |

The plan checks this list, the separation between the two facades and the continuous row of shops along the railway. For later districts review each span at street level, document both entrances to each crossing and test pedestrian and vehicle access separately. Keep collision and navigation consistent when bringing this geometry into the game.


## Export the playable block

Run `python3 -B export.py` here to check the simulation data or add `--write` to regenerate it. The shared data includes the occupied shops, rail supports, street posts, river edge and end barriers. The driving surface uses the same east and north coordinates as the drawing. World Z is negative north. Visual props can change independently of vehicle contact only when they have no physical footprint. See the [desktop comparison](../README.md#drive-the-three-scenes) for controls and measured drives.
