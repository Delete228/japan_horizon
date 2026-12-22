# Driving review for roads and railways

[Roadmap](ROADMAP.md#gameplay) · [Reconstruction](RECONSTRUCTION.md) · [Tokyo sample](REGION_SAMPLE.md) · [Akihabara 5 × 5](http://127.0.0.1:18796/network#akihabara_5x5_play)

Open **Network**, select a `*_play` revision and choose **Driving review → Needs work**. Filter by initial impact, action or tag. Select a record and use **Locate** to inspect the affected edges and profile. **View baseline here** preserves the camera on the parent network. Each observation retains its original cause, survey basis, level, visibility, traffic exposure, rule and measurements. An unknown opening stays unknown until measured or bounded. The general crossing list can include stricter survey checks.

## Reproduce a revision

Use the private `JH_WORLD_STORE`, matching Studio kit, terrain atlas and four published `*_deep` parents. Run from the repository root with Python 3.11 or later. Verification rebuilds from pinned inputs and saved decisions without model access.

```sh
python3 tools/world-store/gameplay.py verify pilots
python3 tools/world-store/gameplay.py status akihabara_5x5_play
python3 tools/world-store/gameplay.py pending akihabara_5x5_play
```

To **publish a new game revision**, use the following command. Replace `pilots` with a single source name such as `akihabara_5x5_deep` to limit scope. Zero calls is the default and runs only the numerical pass. A fresh pass can therefore differ from a prior assisted result.

```sh
python3 tools/world-store/gameplay.py run pilots --calls 90 --attempts 2 --photos --sample
```

- Use the [OpenCode configuration](RECONSTRUCTION.md#operator-workflow) with a Qwen model. A single inference lock serializes requests. The budget counts live calls per area, including inspections. `--max-sites` limits additional proposals after classifying uncertain cases. The default covers all remaining sites with blockers.
- The model recommends a check or bounded dimensions. A numerical trial checks adjacent approaches and the directed graph, then returns a rejection reason for a retry or a pair of before and after diagrams. A model response cannot waive a required check. `--sample` requests one additional review each of a repair and an accepted deviation where available. Sample reviews are advisory.
- `--photos` permits relevant approved local imagery when available. Otherwise the model sees schematic views. The regional sample has no photo inventory. No external search runs here.
- Under `network/v1/`, `runs/NAME_play.json` points to an immutable object in `objects/`. Previous pointers go to `play/history/`. `play/advice/` keys suggestions by model, instructions, facts and image content. Validate cached dimensions again. Rerun after a source, geometry or policy change. Old results describe their pinned parent. A policy mismatch fails verification.
- `pending` returns unresolved jobs and their observation IDs for this result digest. Keep the parent queue for history. A maintainer request is required to start a manual Codex review.

### Inspect a whole site through MCP

```sh
python3 tools/world-store/gameplay.py mcp akihabara_5x5_play
```

Use stdio. Call `list_sites`, then `get_site` with a returned site ID. Request a plan, section or approach for the relevant zero-based `observation`. Submit `trial_site` with `site` and numeric `settings` inside the returned ranges in meters. Use `view_trial` to compare a successful fit. `accept_trial` keeps it in this session and returns a recipe. Closing the process discards the trial. Only the batch command publishes. Qwen uses the same trial and validation functions through a restricted OpenCode client.

## Rules for driving-1

- Treat a missing legal movement, an obstructed road or a submerged deck as a blocker. Check uncertain heights and order of levels. A missing decorative support is visual. Test existing posts separately.
- Allow 3.0 m of vertical space for passenger cars plus tunnel lining where applicable. Reserve 0.30 m for a visible track bed below a road, with no moving trains. Ignore buried rail interiors that never enter play. Revisit these game assumptions before adding trucks, trains or tunnel interiors.
- Adjust connected profiles, terrain at the bank, approach widths and junction shapes in a separate layer. Prefer moving the decorative railway. Keep the original measurements, authored anchors, access rules and directed connections. Recheck swept openings, posts and adjoining surfaces. Keep an unsupported change open.
- Attribute a repair only to a validated geometry change. Keep the initial impact even after a fix. Count an entire job as open if any required observation remains. Credit Qwen once when its proposal or measurement choice contributed to a fully closed job.

## Pilot results

All four game revisions replayed offline. Each preserved every previously compiled movement, the directed graph and the explicit turn restrictions. Counts refer to observations in the corresponding `*_deep` revision. The two Akihabara runs overlap.

| Parent | Blockers | Uncertain | Repaired or verified | Open blockers | Still uncertain | Open jobs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Akihabara 5 × 5 | 121 | 14 | 121 | 14 | 0 | 9 |
| Akihabara | 17 | 0 | 16 | 1 | 0 | 1 |
| Edobashi | 23 | 4 | 20 | 4 | 3 | 3 |
| Hachioji | 0 | 0 | 0 | 0 | 0 | 0 |

### Akihabara 5 × 5

The 224.559 km of roads and 83.141 km of track in this pilot have **135 observations requiring action**. Of those, 107 of 121 confirmed blockers were repaired and all 14 uncertain observations were resolved. The 14 still open are confirmed blockers. The 115 acceptable deviations and 146 deferred visual issues do not count as repairs.

| Original kind | Total | Repaired or verified | Accepted | Deferred | Open |
| --- | ---: | ---: | ---: | ---: | ---: |
| Missing directed movement | 53 | 50 | 0 | 0 | 3 |
| Clearance conflict | 168 | 57 | 87 | 13 | 11 |
| Uncertain crossing | 50 | 14 | 28 | 8 | 0 |
| Gaps in support placement | 125 | 0 | 0 | 125 | 0 |
| **Total** | **396** | **121** | **115** | **146** | **14** |

- **Routes.** Compiled movements rose from 10,332 to 10,382 of 10,385. All 58 explicit prohibitions held. Keep 22 unresolved turn relations separate. Profile warnings fell from 220 to 199 and require separate evaluation. Stage 10 still needs to test continuous wheel contact.
- **Clearance.** The numerical pass rechecked 12 missing bank heights and separated two overlapping service approaches. The model helped bound nine bank observations. Of 1,097 existing support candidates, eight conflicted with the driving envelope. Five moved and three provisional candidates were omitted. No flagged obstruction remained in that check. Missing spans still need visual work.
- **Workload.** Of the original 133 jobs, 92 had no driving action. The solver closed 29 jobs and Qwen assisted in three. Nine remain open from the 41 requiring work. By observation, the solver handled 112 and Qwen helped with nine. All 18 additional proposals for the nine pending jobs failed validation. Both sample reviews returned keep. No manual queue was processed.
- **Revision.** The game result digest is `4f27718caabe2af7b4a6d3a07798dbc2b66173077e382df6deefde3fc77aaed7`. A final warm pass on an Apple M4 with Python 3.14.11 took 39.3 s including two live calls and 25 reused responses. The offline verification took 24.8 s. This excludes acquisition and the earlier reconstruction passes.

See the [36 additional areas and workload estimate](REGION_SAMPLE.md#driving-review). Keep the separate pilot and regional reports in the private store under `network/v1/reports/stage9_gameplay.json`.
