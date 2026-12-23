# Kanto road comparison

**Try Haruna B2, then Haruna B2 Wide.** On desktop use `cargo run --locked -p client --bin japan-horizon -- --pilot haruna-b2-wide`. On Android choose the fifth entry. Use the same car and camera for both runs. See the [road profiles and sources](PROFILES.md) for lane, shoulder and junction dimensions.

1. Press Y twice from rest and approach the first hairpin. Check the view at 1,768, 1,868 and 1,968 m. Look to the right at 1,932 m for the lower switchbacks. Try both at rest and moving.
2. Press Y three times from a fresh start to compare second-bend braking. The entry is at 2,332 m, the midpoint at 2,380 m. Repeat with the guide hidden. Record speed at entry, first braking input and rail contacts.
3. Press Y five times from rest to find Takane at 3,452 m. On Wide only, the downhill right rail follows the outside of the gravel apron. Approach from at least 100 m away, park with all four wheels on gravel, hold the brake, orbit and rejoin the left lane. Repeat uphill in each car. When climbing, the pullout is on the left. Navigation and map jumps still target the through road.
4. In Akihabara check the Radio Center signs and the familiar yellow corner at 465, 486 and 499 m on the reference plan. On the shorter return trial use 439, 460 and 473 m. With the northern blocks installed, go straight after the Sobu span for the longer shopping street. Turn west at the broad crossing and return south. On the east side, check both crossings between JR and Yodobashi and circle the boarding island.

## Measured results

The reference is `979e6c1`. Roads commits `ef5d423` and `2ee5282` adapt navigation and street rendering to the shared plan. `ed36479` adds the Haruna comparison and its selector, collision, rendering and map tests. `d0a99d2` follows the boarding island when it exists. `16f1e14` follows each segment of an angled return, the current JR edge and the actual station lane. The plan in this branch stays at the reference revision.

| Wide check | Result |
|---|---|
| Descent and climb with the existing B600 guide driver | 6,204 m each way, 288.3 and 293.8 s, zero impacts. Peak offsets 1.00 and 0.93 m. The same driver produced the same times on B2. |
| Two rails sampled at 0.25 m, projecting from both directions | Station and lateral errors below 2 mm. Also projected the entire pullout from a distant starting station. The largest sampled midpoint difference between the rendered beam and interpolated contact face was 1.47 mm. |
| Through lanes and apron | The paved width and the opposite shoulder stay independent of the pullout. The right rail reaches 10.80 m from the axis after a 24 m taper. The existing wheel blend covers the asphalt to gravel transition. |
| First hairpin and Takane | Offscreen Metal at 1280 × 720 on Apple M4. The lower bends remain visible from high chase looking right. Both cars can look over the outside rail. A still cannot establish how long the driver has to recognize the view. |
| Maps | The upper atlas follows both rails. The lower strip uses its existing five values per sample, shifting the midpoint only at the apron. Dashboard records for the other scenes matched the reference. Java drawing on a desktop adapter showed the widening on the correct side in both directions. |

The parking test uses driver controls after positioning the stopped car. The gap is measured from the projected body envelope to the asphalt at the car's station during a three-second hold. All four cases had zero contacts and rejoined on asphalt.

| Car | Direction | Stop station, m | Minimum gap, m |
|---|---|---:|---:|
| Trueno B600 | Down | 3,451.17 | 1.61 |
| Trueno B600 | Up | 3,452.88 | 1.59 |
| SUV | Down | 3,451.11 | 1.52 |
| SUV | Up | 3,452.91 | 1.51 |

**Braking sensitivity.** Start at 2,222 m and 80 km/h. Replay the B2 driver's inputs on Wide from the corresponding left lane. With the baseline schedule both entered at 43.8 km/h and cleared the turn. Moving that schedule 50 m later gave 76.5 and 76.4 km/h, with one impact on B2 and none on Wide. Moving it 60 m later gave 79.6 km/h and a hit on each. This tests a single line and controller. Retain both variants for a player comparison.

## Integration notes

Separate local probes covered World Builder `9c0ebf8` and `b22701a` with the angled river street (baked plan blob `d534306a`). The latter uses Architecture `7ab8a18` and a 666.85 m guide. The map measured 492 × 712 m centered at X/Z (106, −264). The B600 covered 1,310.5 and 1,323.3 m on the northern drives, 414.3 and 424.8 m on the eastern approaches and 196.5 m around the boarding island. All 12 short Chuo barriers had one tree apiece. The paired crossings follow the gap between bus shelters at N195.5.

The new export moves the western JR edge to E134 and the namco lane to E129.5. The B600 completed the 109.5 m frontage and lane test and ran 311.2 m in each direction on the river street. The six segments through E0, 42, 68, 129.5, 224, 307 and 332 all have a 3.65 m clear gap per lane. The test checks rendered stripe edges against the local normal, both pavement limits, the deck shadow, posts, piers and the breaks at junctions. A separate projection of shop and landmark geometry, other ground footprints, piers, bollards and barriers found 1.72 m minimum clearance, excluding the intentional end barrier. The map jump stops 4 m short of that barrier.

The lead owns these joins on the combined revision.

- Refresh the guide length and station tests, eastern route, checkpoints and picker distance for the shorter guide. On `9c0ebf8` the shortest path from E224 N124 to E307 N160 goes south. Starting at E224 N174 exercises the intended crossing at N246. For that revision a temporary test copy passed using E222 and E308.75, N248 and a 100 s detour budget.
- The upper map test still targets E68 N108. Using the arcade junction at E42 N108 passed on the angled plan. The upper map also uses the first footprint point as its lower bound, shifting the Yodobashi label 11 m east of the lower map marker. Take extrema over the entire ring.
- Check `apps/client/src/atlas.rs` on the taller map. A 100 ms eastward press at 1× moves 12.613 m. Using the smaller extent for the speed scale gave 8.715 m in the isolated check.
- Four shop checks from `7ab8a18` still fail against the new parcels. The axis-aligned road test flags `shop_122`. Its projected clearance to the sloping strip is 3.23 m. Recheck neighboring roofs, the diner and karaoke pair, and the blind return with Architecture.
- Update the pilot overview and dashboard scene table for `haruna-b2-wide`, scene 21. Recheck the actual selector, both displays, touch, controller, pause, return and frame times on Thor. Live operation and packaging remain with the lead.

## Reproduce focused checks

```sh
cargo test --locked -p simulation haruna_wide -- --nocapture
cargo test --locked -p simulation --test kanto -- --nocapture
cargo test --locked -p simulation city_frame_and_jumps
cargo test --locked -p presentation mesh::kanto -- --nocapture
cargo test --locked -p presentation hud::atlas
cargo test --locked -p client --lib only_explicit_known_pilots
```

The branch passed formatting, both workspace test configurations (338 default and 347 all-feature tests), both workspace Clippy configurations and Android ARM64 client Clippy. The last workspace test runs used package test optimization levels 2 for simulation and 1 for presentation. The GPU image writer is ignored by the ordinary suite. The separate frame probe supplied the pilot poses. Android Java compiled against API 36. The MCP and drift checks, Kanto study scripts, Building Studio examples and tests, and physics lab unit tests passed. The combined plan and storefront checks above remain separate from these branch results.

The local review folder is ignored. Its `output/round3/index.html` links paired frames and logs. The gallery uses the normal scene shader and posed cameras. The headless drives run separately. The desktop Dashboard adapter checks geometry and approximate label clearance. Android font metrics and device performance remain unmeasured.
