# Street connections and level conflicts

[World viewer](../../tools/world-store/README.md) · [Elevation profiles](PROFILES.md) · [World architecture](../../ARCHITECTURE.md#world)

A street can pass over another road, disappear into a tunnel or meet an exit ramp. The local viewer uses shared [OpenStreetMap nodes](https://wiki.openstreetmap.org/wiki/Node) to decide where ways connect. A crossing drawn in plan never adds a turn on its own. The graph excludes railway tracks and PLATEAU surface triangles. The latter provide independent [elevation checks](PROFILES.md).

## What the pilot shows

These figures come from the three private selection snapshots. Counts refer to clipped street centerlines, including restricted roads. A divided road may have separate ways in each direction. Lengths use the viewer’s approximate local meter scales.

| Selection | Verified OSM ways | Edges | Total length | Nodes with sampled Z / all nodes | Junctions | Boundary nodes | Interior ends | Components |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Akihabara | 156 | 244 | 9.007 km | 172 / 189 | 118 | 45 | 7 | 2 |
| Hachioji | 32 | 68 | 4.040 km | 0 / 64 | 33 | 19 | 8 | 5 |
| Edobashi interchange | 164 | 320 | 17.214 km | 172 / 268 | 148 | 74 | 19 | 4 |

- In Akihabara, 239 edges belong to the largest component. The remaining five edges reach three boundary nodes and have no interior end. Expand the selection before attempting to connect them. Seven interior ends in the main component include five service roads. A cul-de-sac can be intentional.
- In Hachioji the two largest components have 38 and 25 edges. The window has a ground model, but the stored street profiles lack supported roadway heights. A tunnel should retain an unknown road elevation there.
- The interchange window (139.77504, 35.68130, 139.78154, 35.68692, west, south, east, north) contains 50 street crossings without a shared connection. At 47 the tags imply level order. Three require review along Showa Street, way 690601667. The service road crosses near 35.682485° N, 139.776727° E. Way 97671366 crosses twice farther south. All three remain disconnected in the graph.

## How to read the graph

1. The loader checks the original Overpass extract against its SHA-256 and matches the way ID and all source vertices. Only the routing and carriageway tag allowlist is added to the existing record. Each reference list must have a positive integer node ID per vertex. A way lacking these references stays isolated, with `verified=false`. Source queries can omit ways that cross a window without a vertex inside.
2. Each visible piece retains its shape points, original direction, start and end distances in meters from the way origin, and source feature index. Cuts at the rectangle get separate IDs. Leaving and returning to a window produces separate pieces. A point touching one corner has no length. Interior bends shared by multiple ways become graph nodes. Complete edge IDs combine the pinned object identity, endpoint pair and occurrence ordinal. A new split, changed node ID or clipped extent can change the resulting keys.
3. A shared node at a bridge approach may connect two differently tagged endpoints. If two through ways at a shared node have incompatible [levels](https://wiki.openstreetmap.org/wiki/Key:layer), or their supported street profiles disagree by over 0.5 m, isolate each way at that node and flag a grade conflict. Coordinate disagreement across source snapshots also isolates the node. These checks leave each way internally continuous. The 0.5 m threshold is a review heuristic. The coordinate key rounds to ten decimal places when joining a profile sample to its own vertex. No proximity threshold creates street connections.
4. The displayed node elevation is the median of available coincident endpoint samples in the original model reference. Missing elevations remain null. For separate street segments the viewer records point crossings, including coincident endpoints. Different layers or a bridge or tunnel against a ground street suggest order only. Collinear overlaps and self-crossings each need separate review.
5. Nodes on the selection edge are counted as boundaries. Interior degree one marks an end, two marks a through node and three or more indicate a junction. A loop contributes two incidences. Weak components ignore direction, access and turn rules. A large component can contain an unreachable one-way street. Component numbers are local to the selection.

## Travel assumptions

The edge path runs from `a` to `b` in source order. [One-way tags](https://wiki.openstreetmap.org/wiki/Key:oneway) can indicate forward, reverse (`-1`), both or unknown. Motorcar overrides take precedence over broader tags. Roundabouts and motorways default to forward. Other ways default to both. Reversible, unsupported and time-dependent one-way tags produce an unknown direction.

The graph checks [access tags](https://wiki.openstreetmap.org/wiki/Key:access) from the most specific motorcar tag through motor vehicle, vehicle and general access. Explicit permission, restricted use and unknown access are separate. Conditional and directional restrictions retain the relevant tag strings with a separate flag. The graph never evaluates a Sunday schedule against the computer clock. In Akihabara 33 edges have conditional or directional restrictions and one carries a restricted access value. Inspect [conditional rules](https://wiki.openstreetmap.org/wiki/Conditional_restrictions), turn restrictions, node barriers, vehicle dimensions and elevation conflicts before treating any path as usable in a game.

## Verification and credits

Run `python3 -m unittest discover -s tools/world-store -p 'test_roadgraph.py' -v` with synthetic snapshots. For a real selection, verify that all edges have distinct keys, each endpoint references a graph node and the sum of degrees is twice the number of edges. Rebuild from the same pinned registry and compare the resulting edge keys.

Street graph and counts derived from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). See the local source catalog for acquisition dates and attribution, and [road profile credits](PROFILES.md) for height evidence.
