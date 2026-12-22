# Tokyo road and rail sample

[World synthesis roadmap](ROADMAP.md#gameplay) · [Network](NETWORK.md) · [Terrain](ISLAND.md) · [Source rules](RESEARCH.md)

Stage 9.38 tests the same transport compiler on 36 distinct 500 m squares. The 23 urban windows cover a selection of sites in the special wards. Thirteen windows cover Tama. Site labels describe the intended test. A window can contain part of an interchange or a station approach. The full set covers about 9 km².

## Run the sample

Use a prepared [island overview](ISLAND.md) and a private `JH_WORLD_STORE` outside the checkout. Run from the repository root. Append one or more names from `list` to select a subset. With no names the commands operate on the sample.

```sh
python3 tools/world-store/game_regions.py list
python3 tools/world-store/game_regions.py fetch
python3 tools/world-store/game_regions.py build
python3 tools/world-store/game_regions.py verify
```

Only `fetch` contacts providers. It requests one bounded OpenStreetMap extract per site in sequence, including whole ways and turn restrictions, and adds missing GSI z14 tiles to the private cache. A failed request can be retried by name. The compiler records an independent terrain revision and preserves the current island pointer. The base runs use no model calls. Open any `game_*` result in the [network inspector](http://127.0.0.1:18796/network).

**Provenance.** Roads, railways, simple closed water polygons and turn relations come from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The private source record includes the query, service URL, response digest, OSM base timestamp, selected geometry and filtered attributes. Restriction relations, including conditional restrictions, go through the existing graph audit. Water multipolygons and roads crossing a selection without an in-box node can be missed. [GSI elevation tiles](https://maps.gsi.go.jp/development/ichiran.html) supply native ground heights with cached finer or coarser levels where available. No PLATEAU structures, surveyed bridge levels or licensed camera inventory are supplied in these windows. Keep observations and estimates separate.

**Storage.** Under `$JH_WORLD_STORE/network/v1/`, `regions/NAME.json` points to the transport snapshot and `runs/NAME.json` points to the compiled network. Both use immutable records in `objects/`. Retain the matching private terrain and source caches. Existing matching runs are reused. The verifier regenerates each base result from pinned inputs and checks its digest offline. Only code, hand-selected sample centers and aggregate measurements belong in Git.

## Pilot measurements

On macOS with an Apple M4 and Python 3.14.11 all 36 base networks replayed with identical result digests. All 48 explicit turn restrictions held. The build times include graph construction, profile fitting, crossing checks, junction geometry and publication with a prepared terrain atlas and Studio library. They exclude acquisition, loading those shared inputs and subsequent gameplay repairs. Other processes were active on the host.

| Region | Sites | Area (km²) | Roads (km) | Tracks (km) | Compiled movements / expected | Raw observations | Base time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wards | 23 | 5.75 | 177.511 | 96.248 | 9,939 / 10,161 | 1,061 | 64.86 s |
| Tama | 13 | 3.25 | 82.185 | 25.908 | 4,858 / 4,908 | 235 | 23.65 s |

The four observation counts cover missing movements, clearance conflicts, uncertain crossings and support gaps. The [Akihabara sample](RECONSTRUCTION.md#pilot-results) uses a different area and has already undergone two repair passes. Keep it separate from these raw observations. Shinjuku alone contributed 143 missing movements in the baseline. Some underground ramps shared node identifiers at different levels, so the measurements are sensitive to mapping conventions at one site.

## Forecast workload

Collect one compact gameplay result per site from a consistent revision, call budget and cache policy. Keep the results outside the checkout. Pass one or more JSONL files to the estimator.

```sh
python3 tools/world-store/game_forecast.py "$JH_WORLD_STORE/network/v1/reports/sample.jsonl"
```

Each record carries `name`, `area_km2`, `road_km`, `build_seconds`, `seconds` for the gameplay pass including model time, `inference_ms`, `calls`, `impact`, `remaining`, `job_outcomes` and the observation `total`. Empty counters can be omitted. Supply both timings and call count when a model ran. Partial samples list missing names. Duplicate sites are rejected.

- **Distance.** Divide remaining blockers by the sum of core road lengths and multiply by 100. Report ambiguous observations separately. The compiler evaluates full approaches beyond the window. This adds work and can raise the apparent issue density.
- **Time.** Scale baseline build plus gameplay time by region area divided by sample area. Subtract observed model time once for a local processing estimate. The [Tokyo Metropolitan Government statistics](https://www.toukei.metro.tokyo.lg.jp/kurasi/2026/ku26-23.htm) list 627.51 km² for the wards and 783.95 km² of cities plus 375.86 km² of county land for Tama. The islands are excluded.
- **Manual effort.** Model a ten-minute review for every open job. This counts each job once even when it groups several blockers. Automatic reuse can reduce that load and large interchanges can require more time.
- **Sensitivity.** The estimator omits one site at a time and reports the resulting range. The sample favors stations, busy junctions and populated hillside roads. It overrepresents these sites relative to ordinary streets and roadless mountain areas. The results describe a stress scenario. Larger contiguous runs can share approach work, and cache hits depend on run order. Downloads, verification, packaging and driving tests have separate costs.

## Driving review

Build the base runs above first. Use the [driving review guide](GAMEPLAY.md) for model configuration. The following example covers all 36 areas and permits one additional proposal per area after the initial checks. Keep the output log in a new file outside the checkout.

```sh
python3 tools/world-store/gameplay.py run regions --calls 90 --max-sites 1 --attempts 1 > "$JH_WORLD_STORE/regional-pass.jsonl"
python3 tools/world-store/gameplay.py verify regions
python3 tools/world-store/game_forecast.py "$JH_WORLD_STORE/regional-pass.jsonl"
```

All 36 game revisions reproduced offline with no lost movements or new forbidden turns. Of 1,296 raw observations, 495 blocked driving and 113 needed investigation. The limited pass resolved 96 blockers. **399 blockers and 113 uncertain observations remain in 129 jobs.** It also cleared two visual issues in Shibuya. None of these figures includes the four separate pilots.

| Sample | Open blockers / 100 road km | Uncertain / 100 road km | Open jobs | Qwen calls | Local work | Qwen time | Serial total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wards | 184.8 | 47.3 | 86 | 41 | 127.2 s | 130.3 s | 257.4 s |
| Tama | 86.4 | 35.3 | 43 | 27 | 95.8 s | 90.6 s | 186.4 s |

Local time includes the base build. For cached decisions we added the original measured model time and call count once. A direct replay with a warm cache reports only live calls. The private `network/v1/reports/sample.jsonl` contains the adjusted timing inputs. The corresponding `stage9_gameplay.json` records both the final pass and the adjusted estimate.

| Stress scenario | Local hours | Qwen hours | Total hours | Range omitting one site | Calls | Open jobs | Review hours at 10 min/job |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wards | 3.85 | 3.95 | 7.80 | 7.08–8.10 | 4,474 | 9,385 | 1,564 |
| Tama | 9.50 | 8.98 | 18.48 | 16.24–19.75 | 9,635 | 15,345 | 2,558 |

**Decision.** Hold citywide production. These figures describe one limited pass over deliberately difficult windows. The regional data lacks the detailed surveys and prior repairs used in Akihabara. Shinjuku alone accounts for 201 of the 328 remaining ward blockers. Excluding it reduces the ward rate to 74.8 per 100 road km. Test level separation at shared station nodes and repeat the full repair workflow on contiguous areas before budgeting manual work.
