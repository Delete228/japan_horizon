# World sources

[Map roadmap](ROADMAP.md#sources) · [World Store](../../tools/world-store/README.md) · [Source catalog](RESEARCH.md) · [Compilation](../../ARCHITECTURE.md#builder)

Stage 7 creates editable, versioned survey records for world synthesis. The [command line](../../tools/world-store/world_sources.py) works offline. The [driving pilot](BAKING.md) still reads its published production grid. Changes in this store leave the installed game map untouched.

## Inspect coverage first

Run from the map checkout with Python 3.11 or newer. Use the private store that contains the saved selections and catalog.

```sh
export JH_WORLD_STORE="../japan_horizon_world_data"
python3 tools/world-store/world_sources.py coverage
python3 tools/world-store/world_sources.py coverage --window 6477408379af0a9b980a --json
python3 tools/world-store/world_sources.py coverage --run akihabara_5x5
```

The default reads all saved viewer windows in key order. Repeat `--window` to choose several. With `--run`, the keys refer to pinned production inputs before Studio and review overlays. A published run must still match its source index. The report reads saved data only. Append `--blocked SOURCE_KEY` to model an exclusion. A blocked row retains diagnostic counts. This flag applies to the report only. Build from inputs cleared for the intended use and follow the [private storage policy](../art/authoring/MAP_HANDOFF.md#storage-decision).

Each window has seven rows with source revisions, evidence counts, gaps and fallback suggestions. The short identifier after `@` is the first ten hexadecimal digits of the source metadata digest. JSON includes full digests and version labels. A change in the provider checksum, tile list or terms changes the digest.

| Status | Interpretation |
| --- | --- |
| `available` | Evidence exists. Counts of objects say nothing about the percentage of land covered. |
| `partial` | Some samples, references or metadata are missing, or crossing order needs review. |
| `missing` | No supporting evidence. Ground heights cannot establish a deck elevation. |
| `empty` | A matching survey query returned no relevant records in this selection. |
| `conflicting` | Evidence disagrees. Inspect competing values or levels before relying on them. |
| `blocked` | An excluded source contributes to this row. Check the source list before reuse. |

### Pilot results

These are counts from the three saved [graph selections](CONNECTIVITY.md). Road heights count graph nodes with supported samples. Rail counts ways with any screened sample over all ways. Building counts include both shells and unmatched outline records.

| Selection | Ground samples | Water features | Street ways | Road heights | Rail | Building records | Land cover areas |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Akihabara | 16,209 / 17,161 | 1 | 156 | 172 / 189 | 38 / 84 | 736 | 10 |
| Edobashi | 22,484 / 25,256 | 1 | 164 | 172 / 268 | 0 / 9 | 1,001 | 4 |
| Hachioji | 17,103 / 17,161 | 5 | 32 | 0 / 64 | Empty query | 286 | 37 |

Edobashi has 50 road crossings without a graph connection. Three need level review. Hachioji has 35 field areas and two vegetation areas. Preserve the missing road heights until a reconstruction is labeled and checked.

## Build a project

```sh
python3 tools/world-store/world_sources.py build pilot_sources
python3 tools/world-store/world_sources.py build akihabara_sources --run akihabara_5x5
python3 tools/world-store/world_sources.py verify akihabara_sources
python3 tools/world-store/world_sources.py inspect akihabara_sources
```

Choose a lowercase project ID beginning with a letter and containing at most 48 letters, digits or underscores. A build with the same ID refreshes the project and retains its approved edits. Repeat the same selection options to retain its extent. Without an area the project includes every owner from the supplied windows. Each build reports its revision, number of owners, boundary count and rebuild statistics. Use `inspect PROJECT --owner ID` for the original base hash, resolved record, proposals, evidence references and shared points. Both `inspect` and `verify` accept `--revision DIGEST` from project history.

For a route or polygon, supply a GeoJSON geometry in longitude and latitude degrees, with a closed exterior and optional holes for a polygon. The following example uses invented coordinates. Replace them with positions inside the available surveys.

```json
{"type":"LineString","coordinates":[[139.0,35.0],[139.001,35.001]]}
```

```sh
python3 tools/world-store/world_sources.py build corridor --run akihabara_5x5 --area route.json --margin-m 200
```

- **Core.** Include complete objects intersecting the route or polygon, including edge contacts. For supported catalog sources restore all subpaths by original source ID and matching source revision. This can recover multiple exterior parts dropped by the preview. It cannot recreate geometry absent from the importer.
- **Context.** Keep nearby objects read-only. The initial margin defaults to 200 m. Follow verified source nodes along approaches for up to another 300 m, stopping at candidate height anchors. Flag missing references, conflicts, open ends and exhausted searches. Distinct road and railway networks never connect by plan proximity.
- **Coverage.** The selection can only expand within the supplied snapshots. `survey_bounds_covered` checks a conservative rectangle enclosing the request and margin against the union of survey windows. For a gap, supply more neighboring windows or a larger run. Inspect `area.unresolved` for individual approaches. A project without an area skips approach expansion and reports `unresolved_approaches` as null. Layer coverage is reported per input window. No route or clearance is certified here.
- **Frames.** Preserve source coordinate labels and native vertical references. Unknown datums stay unresolved. [Frame helpers](../../tools/world-store/source_area.py) use double-precision Earth-centered coordinates and local east, north, up meters. Supply WGS84 ellipsoid heights to these helpers. A zero-height frame origin is a mathematical reference only. Transform positions with translation and rotation, directions and velocities with rotation alone. Selection uses horizontal coordinates and a local metric scale for short distances.

## Revision contract

The private folder `world_sources/v1` contains `projects/<name>.json` with an ordered history of manifest hashes. Each hash names `objects/<sha256>.json.gz`. The digest covers canonical uncompressed JSON using [the store encoder](../../tools/world-store/world_store.py). Each writer verifies existing blobs and replaces the project pointer atomically after validation. Retain the entire folder for replay and the original store for future refreshes.

| Record | Required contents |
| --- | --- |
| `jh.world_sources.v1` manifest | `windows` keyed by selection ID, each with snapshot hash, ENU frame, restored path count and coverage. `request` holds geometry and margin. `area` records the actual core and context. `lineage` stores reviewed split and merge events. `result` pins the resolved revision. |
| `jh.source_snapshot.v1` | Original source metadata, coordinate references, inventory, terrain, whole features, profile evidence, notices, quarantined node IDs, restoration count, original frame and selection digest. |
| `jh.source_revision.v1` | One record per world ID in `objects`, input hashes, dependencies and stamps, approved edits, shared boundaries, retired ID mappings and a content digest. Execution statistics stay outside this digest. |

Each attribute and the geometry have a field origin. Observed and derived values remain distinct. Pilot proposals can be estimated, generated or unknown. Authored replacements have their own approval and keep the original observations in the snapshot. Competing identities stay flagged. Bindings in `identities.sqlite3` survive repeated imports. Preserve this database when moving the store.

### Edits and locks

Use `apply PROJECT changes.json` with the current manifest hash and the **complete** intended overlay. Start with `inspect PROJECT` to retain existing edits and locks. An empty list explicitly clears the overlay. The example below uses placeholders.

```json
{
  "base": "<project revision>",
  "edits": [
    {
      "world_id": "<owner>",
      "base": "<owner input hash>",
      "approved": true,
      "locked": true,
      "attrs": {"floors": 3},
      "reason": "Keep the approved frontage"
    }
  ]
}
```

A shared coordinate change uses `"boundary": {"id":"street:2","base":"<boundary hash>","at":[139.001,35.00001]}` on one participant. The boundary hash covers every participant. The operation updates the same point on all of them. It cannot move a locked neighbor, leave the work area, change the coordinate dimension or collapse a segment. A stale or ambiguous target stops publication. To undo changes, submit the earlier overlay against the current revision after checking the object bases.

For a reviewed split or merge use `lineage decision.json` with `{"before":["<old>"],"after":["<new A>","<new B>"],"approved":true,"reason":"Survey split"}`. Reverse the cardinalities for a merge. All IDs must already be registered. The append-only ledger retains old bindings. Refresh the affected surveys and review retired edit targets explicitly. If ordinary refresh rejects an old overlay, use a fresh comparison project to inspect successor IDs and submit `build PROJECT --replace-edits changes.json` with the original project's current revision, new object hashes and the full reviewed overlay.

### Acceptance tests and limits

Run the [synthetic example](../../tools/world-store/test_world_sources.py) and related checks from `tools/world-store`.

```sh
python3 -B -m unittest test_world_sources test_source_area test_source_coverage test_source_revision
```

The fixture creates two overlapping surveys, two parts of one building, a tenant and three streets. Changing a join updates both roads. A locked building survives adding the other survey. A clean rebuild from pinned inputs must reproduce the same digest.

The private 5 × 5 Akihabara trial combined 61,566 observations into 59,215 owners with 3,430 shared transport points. Catalog lookup recovered missing parts for 12 distinct buildings. Among 5,095 flagged identities, 5,094 were outline records and one was a building. They remain candidates for matching. In a separate two-window test a point edit rebuilt nine of 1,337 records, reused 1,328, preserved a locked building and matched a clean rebuild. Input order gave the same revision.

Rebuilds reuse unchanged resolved objects. The current implementation still reads and verifies complete snapshots and writes a complete compressed result for each changed revision. Measure that cost before scaling to regional jobs. Road fitting, application of vertical datum corrections, Studio authoring and game chunk generation are separate workflows.
