# Road network repair

[Roadmap](ROADMAP.md#network) · [Original networks](NETWORK.md) · [Local comparison](http://127.0.0.1:18796/network#akihabara_5x5_fixed)

Stages 9.12–9.19 recover missing movements and test alternate structure layouts before generating collision. Each run keeps its original graph, survey and case list. A cleared check can mean a better geometric test, a changed representation or a provisional structure. Stage 10 must still test the driving surface.

Continue with [transport reconstruction](RECONSTRUCTION.md) to propose numerical edits, inspect evidence and queue unresolved work for manual Codex review.

## Run and inspect

Use Python 3.11+ and the [private store and original runs](NETWORK.md#run-locally). Run from the repository root with `JH_WORLD_STORE` set outside the checkout. The batch requires the full `akihabara`, `edobashi`, `hachioji` and `akihabara_5x5` networks. Only the estimate needs the matching graph-only sample.

```sh
python3 tools/world-store/network_repair.py cases akihabara_5x5
python3 tools/world-store/network_repair.py inspect akihabara_5x5 CASE_ID
python3 tools/world-store/network_repair.py pilots --fresh --qwen 120
python3 tools/world-store/network.py verify akihabara_5x5_fixed
python3 tools/world-store/network_repair.py estimate akihabara_5x5_fixed akihabara_5x5_graph
```

Use an ID from `cases` in place of `CASE_ID`. A case groups turns at one node, crossing observations by kind and carrier pair, or support gaps on one deck. Each keeps the original items. Inspection returns local profiles with station, east, north, elevation, width, crossfall and evidence basis, traffic tags, nearby edges, crossing records and any relevant choices. Distances and elevations use meters. Inspect the repaired name to see the remaining cases.

- `--fresh` first regenerates the original solve from pinned sources and answers and compares its digest. Source downloads are separate. Without the flag the repair starts from the saved original.
- The optional `--qwen` limit covers the whole batch including retries. The default permits zero live requests. Local exact answers and rules still apply. Use `--no-rules` to disable transfer and promotion. Live questions use the existing OpenCode model configuration and serial inference lock.
- To work on one area, use `python3 tools/world-store/network_repair.py build akihabara trial --fresh`. A result needs a different name and can only be rebuilt from the same original network. The batch uses the suffix `_fixed`.
- Open **Repaired cases** in the [viewer](http://127.0.0.1:18796/network#akihabara_5x5_fixed). Step through the groups, then use **View original here** and **View repairs here** to hold the camera in place. The circle marks the first cleared item in a group. The other filters show remaining issues. A measured profile can be empty when all heights came from terrain and inference.

## Decision and validation contract

1. **Recheck the evidence.** Test the actual swept sections including margins and crossfall. A broad overlap can disappear or have enough vertical space. A profile trial may move only inferred interior heights. Keep measured and authored samples, end chords, station positions, source attributes, direction and widths. Check the grade and affected crossings again. Take a short bank extension only with a continuous bridge approach, adequate opening and verified land.
2. **Generate alternatives.** Try bounded strip simplification, paired approach cuts and one-way lane assignments when the markings contain one extra slot. Retain every direction. Reject a lost movement, a bad mouth, an overlap with a neighboring junction or a missing Studio patch. Test entire support runs with shifted or offset piers, shared rail supports, portals and longer clear spans. The 34 m normal, 44 m extended and 28 m end limits are game assumptions. Leave a gap open when only a partial layout fits.
3. **Rank an ambiguity.** Qwen receives small categorical questions about lane markings or viable support choices, including rounded peak span and new post count. Coordinates, source IDs, raw tags, images and editing tools stay out of these requests. One word selects a listed option or `unknown`. A malformed reply can retry once within budget. A missing lane answer leaves that ambiguity open. For a support tie the geometric order can select an already screened plan. Qwen cannot grant access, supply missing heights, or waive a clearance check.
4. **Check the result.** Compare the directed edge pairs against the unchanged target graph. Check the emitted lane connections against the Studio objects, validate the scene and compare all four diagnostics. Reject worse clearances, new support gaps and lost strips or junctions. Retry failed ranked junctions with geometry alone. Roll back a failed geometry transaction before trying supports. Failed support changes leave the earlier valid state intact.
5. **Reuse decisions.** An exact answer, including `unknown`, takes precedence. A new question can use a unanimous preference after accepted votes on at least two different edges, geographic cells and question fingerprints. Lane patterns retain markings, width evidence, count and alternatives. Support patterns retain network, width and gap classes, alternatives, post counts and which options require an extended span. Every use is screened again. A rule cannot vote for itself.

### Storage and recovery

Under `$JH_WORLD_STORE/network/v1/`, `runs/NAME.json` points to compressed, digest-addressed results in `objects/`. The `jh.network_repair.v1` section records the parent, exact choices, accepted indices, geometric trials, changes and remaining cases. `repair/answers/` and `repair/rules.json` are private caches. Keep the store, source data and access configuration out of Git.

Verification replays from the pinned parent using the recorded decisions with no live calls. It rejects changed evidence, a changed Studio kit, additional or missing questions and digest mismatches. To switch a rebuilt trial back, use `python3 tools/world-store/network_repair.py rollback trial`. The previous revision must pass offline replay first. A second switch reverses it. The original network remains available independently. Rebuild from the original after an incompatible solver change.

## Pilot results

All four published results replayed from their parents without a model call. Local times include regeneration from pinned inputs and the repair pass with answers cached. The small Akihabara window overlaps the grid. Count each area independently.

| Area | Original → remaining | Turns | Clearance | Missing evidence | Support gaps | Local time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Akihabara | 93 → 64 | 16 | 13 | 3 | 32 | 6.78 s |
| Edobashi | 103 → 83 | 4 | 21 | 25 | 33 | 10.52 s |
| Hachioji | 16 → 0 | 0 | 0 | 0 | 0 | 2.15 s |
| Akihabara 5 × 5 | 685 → 485 | 56 | 178 | 110 | 141 | 66.28 s |

**Grid accounting.** The original and repaired runs cover 224.559 km of mapped roads and 83.141 km of tracks. The four counters fell by 200 observations (29.2%). Open groups fell from 521 to 371. A partially improved group can still be open. The 220 edges with profile warnings and 22 unresolved turn relations are tracked separately. Hachioji retains seven profile warnings and has no measured height samples.

| Check | Before → after | What changed | What remains |
| --- | ---: | --- | --- |
| Missing directed movements | 94 → 56 | 21 from strips and junction cuts, 17 from lane assignments. The solver tested 108 geometry candidates. | 37 intersecting approaches, 13 duplicate corners, 4 unavailable movements and 2 lane exclusions. |
| Insufficient clearance | 263 → 178 | 19 disjoint footprints and 59 adequate openings passed a tighter test. Seven profile adjustments moved 297 inferred stations. | 78 road–rail, 55 rail–rail, 38 terrain and 7 road–road checks. |
| Uncertain crossings | 113 → 110 | Three short abutment proposals met the bank checks. | 57 unknown bed levels, 43 missing terrain heights, 8 uncertain bank crossings and 2 unknown vertical orders. |
| Support gaps | 215 → 141 | 22 longitudinal shifts, 22 lateral offsets, 6 shared supports and 24 span choices. The plans add 99 proposed posts. | 675 unsupported stations, down from 802. A gap can contain multiple stations. |

The target graph contains 10,385 directed entrance-to-exit pairs derived from the surveyed connectivity, travel direction, access and resolved restrictions. The compiler retained all 10,291 original pairs and recovered 38, reaching **10,329 / 10,385 (99.46%)**. All 58 explicit blocks stayed closed. Junctions missing every expected movement fell from 15 to 11. The percentage measures compilation of the known graph. Check source coverage and unresolved restrictions separately.

## Time and scope

Measurements used an Apple M4 on macOS with Python 3.14.11 and prepared local sources. The four warm runs took **85.73 s** together. On the grid, 28.95 s went to regeneration and 37.33 s to loading, repairs and publication. Junction work dominated the latter at 31.59 s. Independent verification of all four runs took 64.28 s in a separate replay.

The last ranking pass over saved baselines took **95.13 s** across the four areas. It used 30 live serial Qwen requests (46.30 s, 12,976 reported tokens) and 13 exact replies. Earlier lane answers were already available. The final batch involved 35 distinct questions, seven of which received an unknown answer. In the grid alone, six lane decisions and 19 support decisions were used. Seven support answers were unknown. All 43 questions across the four warm repeats hit the exact cache. Including the earlier prompt trials, 52 live calls took 78.86 s and 21,547 tokens. Avoid adding the two batch times as they both include repair.

Two current preferences qualified for transfer, one for lane markings and one for lateral support placement. The repeated batch used zero transferred answers. In a retrospective check, withholding every vote with the same question fingerprint left four lane choices reproducible and three questions with insufficient votes (one lane and two support cases). This sample cannot establish transfer accuracy on a new district.

Use the [original area and road inventory assumptions](NETWORK.md#stage-911-estimate). The estimator adds the measured repair cost per square kilometer to the matching published full run. The two Tokyo cases halve or retain variable baseline work. Both charge full local repair time per unit area.

| Serial scope with prepared sources | Approximate local time |
| --- | ---: |
| [Tokyo's 23 wards](https://www.toukei.metro.tokyo.lg.jp/kurasi/2026/ku26-23.htm) | 1 h 35 min–1 h 59 min |
| Tokyo Metropolis including islands | 5 h 34 min–6 h 56 min |
| Japan, logical graph including local I/O | 4 h 40 min |
| Japan, dense urban processing extrapolated by [road length](https://www.mlit.go.jp/road/toukei_chousa/road_db/pdf/2025/1-1.pdf) | About 107 h |

The national extrapolation applies one dense sample to 1,221,850 km of general roads. Mapped carriageways, service roads, rail density and rural geometry differ. Retain the **5–9 engineering days** allowance for the importer, regional ownership and benchmarks. Add about 154 s per 100 new serial ranking calls at the last measured rate. The number of unique questions remains unknown. These estimates exclude downloads, indexing, region joins, retries, human work, independent verification, collision, baking and installation. No citywide or national run was started.

**Next test.** Inspect the Manseibashi route before stage 10. Prioritize adjoining junctions, road–rail separation and the river crossing from the remaining cases. Require actual terrain or structure evidence where the vertical order is unknown. Validate wheel contact and deck ownership independently before updating the playable map.
