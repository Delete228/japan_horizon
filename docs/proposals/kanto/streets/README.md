# Akihabara · where to turn

[Street plan](streets.svg) · [Station sketch](../station/README.md) · [Yodobashi approaches](yodobashi.md) · [Offline 3D study](../blockout/README.md)

This 412 × 312 m game district expands a regional corridor into 14 streets and 25 junctions. Chuo-dori and Showa-dori have four lanes on 14 m of pavement. Local streets are 8 m wide. Service and shared access lanes use 5 m. The shared plan supplies the street mesh, collision geometry and navigation graph. The original 718.85 m blue drive is one option.

## Try the approaches

1. **Keep the familiar turn.** Start in the left lane at the south end of Manseibashi. Pass under the railway and take three lefts. At C, around (44, 110), look east for the yellow corner of Radio Kaikan. Turn right at (68, 108), right again toward Chuo-dori and left onto the bridge. The two ends of the line occupy different lanes.
2. **Pull up at Radio Kaikan.** Continue straight at C onto the pavers. A 15 × 3 m loading bay with tapered ends sits on the shop side. Continue beside Sofmap and namco. Turn south between the arcade and the occupied railway frontage. Across the zebra at the T, the New Akihabara Center facade closes the view. Both directions are available in the pilot.
3. **Find Yodobashi.** Continue east on the return street beneath the station tracks. Turn north on the station street at east 202. Pass under Sobu and turn east at the four-way crossing on Kanda Myojin-dori. The next choice is a T under the Showa expressway at east 275. Turn south and compare the two overhead decks.
4. **Read the exit on foot.** In the separate sightline study, face south from A near (135, 117). The arcade is ahead. Look right past the escalators to the yellow entrance. The lane beside namco runs along the tracks. The station passage to the east side is outside this study.

## Read the ground beneath the tracks

Hide **Rail** on sheet 05. Six contiguous shells fill the bays alongside the 5 m lane, which has 2 m sidewalks on both sides. The lane connects at both ends. The frontage passes between the protected walks at JR and the shops. It stops short of the tracks. The station entrance, Radio Center aisles, card alley, Yodobashi south walk and all shop interiors stay closed to cars.

| Elevated structure | Street axes passing beneath it | Ground use to protect |
|---|---|---|
| Sobu | repair, west, chuo, east, showa | Shops, Radio Center, atré and station volumes |
| Yamanote | return, north | Occupied bays east of the south lane |
| Showa expressway | showa, north, east_bay, return | Street-level T and sidewalks. No entrance ramp |

## What is fixed and what needs a drive

**Fixed for this experiment.** Preserve the corner, the end of the Radio Kaikan block and the contrast between the market, atré and small shops. Leave the western turn available. Keep the east side accessible by road without driving through a station or a tenant.

**Design choices.** The bay and continuous slow link allow a close arrival while keeping the original line. The nearest loading street now leaves 3.5 m on each side to the shop walls, down from 7.5 m. The west approach to the Kaikan corner leaves 4 m between the road edge and the ordinary shops. The two protected walks at the station are 4 m and 6 m deep before storefront trim. See the [setback and pier checks](yodobashi.md#check-the-east-side).

**Evidence and limits.** The [district guide](https://akiba.or.jp/astyle/img/omotenashi2026map.pdf), [station approach photos](https://www.cos-akiba.com/html/page3.html) and [Tokyo street observation project](https://kingsalmon.metro.tokyo.lg.jp/progress/experiment06/singular-perturbations.html) inform the order of landmarks and the mix of people and vehicles. They do not establish legal access, parking or lane directions. [Chiyoda's terrain overview](https://www.city.chiyoda.lg.jp/documents/17651/tochiriyo-2.pdf#page=2) supports a low-lying eastern district. It cannot establish street-by-street grades. Retain short straight axes and the existing 1.25 m eased change over the 38 m bridge approach as hypotheses. Compare any surveyed change against the same corner view first. No road coordinates, map tiles or photos are imported.

**Next comparison.** Hide guidance and ask a driver to stop near the entrance and then find the southern crossing. Watch for an unwanted straight run toward JR or a missed turn beside the arcade. Test the return at low speed before judging a lane width. The simulation uses one ground profile throughout the block. Curbs are visual, lights are static and pedestrians and opposing traffic are absent.

## Reproduce the study

From this directory with Python 3.9 or newer, run the first two commands to verify the SVG and the simulation data. Use the third to inspect the metric source. Add `--write` to either check after changing the source.

```sh
python3 -B plan.py
python3 -B export.py
python3 -B plan.py --json
```

Use `plan()` in [plan.py](plan.py). Map east, north and elevation to engine XYZ as (east, elevation, −north) in meters. The Kanda spans north −42 to −10 m at the bridge. Its north bank bends south to fit the shops across the Station South crossing. Use `ground(north)` over pavement and aprons.

- `roads` gives axes, widths and class. Each shared node belongs to every incident centerline. Six junction aprons extend beyond the wider street. The loading bay is a separate paved polygon outside the through lane.
- `drive` samples the reference car path at intervals of at most 1 m. Circular arcs are tangent to straights. The minimum plan radius is 7 m. The checks reserve 1.25 m on either side of the path.
- The 180 ground footprints and overhead rings run counterclockwise. `upper` holds the station, hotel and expressway. [The exporter](export.py) adds supports, posts, protected walks and perimeter barriers. Its output is included in the simulation at compile time.

From the checkout root run `cargo test --locked -p simulation --test kanto -- --nocapture`. Starting from the B600 at rest, the reference drive took 75.9 seconds with a peak center offset of 0.33 m. Separate tests drive around namco, stop in the bay and pass both eastern intersections. All four tires stayed on pavement with no impacts. These are controller checks on macOS ARM64. Human recognition and handheld performance require separate tests.
