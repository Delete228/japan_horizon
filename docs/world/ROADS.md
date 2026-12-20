# Reconstruct and review streets

[Map roadmap](ROADMAP.md) · [World Store](../../tools/world-store/README.md) · [Connections](CONNECTIVITY.md) · [Carriageways](CARRIAGEWAYS.md) · [Rail structures](VIADUCTS.md)

## Try the three selections

1. **Akihabara → Roads → Route → Example** shows the shortest preview path between two selected nodes. Try **Reverse**. One-way travel, excluded edges, missing turns and the edge of the window can make the return trip impossible. Select two dots to try another pair. **Show smaller groups** highlights the five edges outside the largest component. Three boundary nodes suggest checking a larger area before joining any ends. The example in the original local registry runs 1,289 m over 32 edges and has no return path within that window. Example endpoints depend on pinned IDs.
2. **Roads → Surface** shows counts by material and width source. Zoom in to see the lane guides. Click a street or use **Review streets** to step through flagged ways in **Inspect**. Compare the modeled profile with estimated or missing samples. At way 46983934 the OSM width is 5.5 m and the median of 14 cross sections is 7.994 m. Keep both until reviewed.
3. **Crossings → Piers** cycles through elevated crossings with proposed pier sites. Switch **Rail heights** between **Observed** and **Reconstructed** to compare the [two previews](VIADUCTS.md#continuous-rail-profiles). The following counts describe the earlier observed runs. In **3D scene**, hide buildings to see JR Tōhoku crossing Yasukuni-dori. One proposed run is 115.6 m long with four trial sites. **Sōbu** shows a paired slab with no proposed pier. **Survey gaps** visits unresolved crossings. In **Observed → Layers**, toggle **Airborne bands** for the selected returns and **Proposed rail spans** for the earlier slabs and supports. Never infer clearance from them.
4. **Locate → Edobashi → 3D scene** opens a separate level diagram. There are 30 bridge ways, two tunnel ways and seven ramp ways. A way may have more than one of these roles. Use **Focus** and the arrows to step through the 50 crossings without a shared connection. **Review** visits the three with unresolved level order on Showa Street. **Inspect pair** opens the source features. The roof outline on a bridge with no outer floor gives no deck elevation.
5. **Locate → Hachioji → Roads → Surface** shows all 32 materials as unknown, including three tracks. Open **Route** to explore five weak components. Ground samples can suggest a street profile where the road model is missing.

## Read the numbers

Counts below come from the local snapshots. A junction is a node with at least three incident edges. Edges run between nodes and retain intermediate points. An eligible edge can enter the routing preview in its allowed direction. A movement is one transition from an incoming edge to an outgoing edge. A count of available movements gives no guarantee of physical clearance or legal access.

| Window | Eligible / all edges | Movements | Applied / unresolved turn relations | Withheld movements | Ordered / uncertain crossings |
|---|---:|---:|---:|---:|---:|
| Akihabara | 210 / 244 | 359 | 6 / 4 | 6 | 0 / 0 |
| Edobashi | 314 / 320 | 556 | 2 / 2 | 2 | 47 / 3 |
| Hachioji | 68 / 68 | 218 | 0 / 0 | 0 | 0 / 0 |

The graph measures centerline distance in the selection's east and north frame. One-way restrictions and permitted transitions determine reachability. Nodes at the selection border can start or end a test. They cannot connect a route through unseen streets. In Akihabara the graph has 189 nodes across 9.007 km. It retains 33 conditional or directional edges and one restricted edge outside the travel preview.

## Directions and turns

- Load [OSM restriction relations](https://wiki.openstreetmap.org/wiki/Relation:restriction) into the checked local context cache. Use a covering window when available. Keep the timestamp and checksum separate from those of the way geometry. Missing coverage and a successful empty response are different states. A failed request leaves the basic graph usable.
- Require verified way references, a compatible direction and no conditional or restricted access for each traversed edge. Missing explicit access counts as possible travel. A boundary, grade or coordinate conflict blocks onward movement. Immediate reversal over the same edge is excluded. Node barriers and dimensions require separate review.
- Check a simple via-node restriction against the incoming and outgoing OSM way IDs. Apply motorcar, motor vehicle, vehicle and general rules in that order. A single-way no-U-turn still allows travel onward on the same way. Where a condition, exception or unknown rule makes a decision ambiguous, withhold affected transitions at the matching approach. For a via-way relation, withhold entry into its via ways from the specified approach. Retain unapplied relations, including those with missing members, for review. [Lane arrows](https://wiki.openstreetmap.org/wiki/Key:turn:lanes) are evidence only.
- Search the allowed transitions using Dijkstra's algorithm with state keyed by node and incoming edge. A cheaper arrival may forbid a turn that is available from a different approach. Missing profile sections remain gaps in 3D. A dashed overlay traces a route edge in plan when its elevation is incomplete. All paths are local connectivity tests.

## Separate diagram and survey geometry

The viewer draws each street at its selected width and adds illustrative lane dividers. At a junction it reconciles modeled endpoint samples within 0.5 m of the node median for display. It adds a circular join only where at least two incident strip ends agree within 2 cm and the node has no flagged conflict. A 0.75 m road bridge edge is illustrative. Profiles, unknowns and raw source samples stay unchanged. Lane dividers, corner radii, markings, banking and collision geometry still require independent validation.

**Roads → Levels** hides survey layers. It sorts signed OSM layers into display planes, with fallback ranks for bridges and tunnels, and tapers the approaches over up to 25 m near shared nodes. The artificial spacing is independent of the magnitude of a layer tag. The diagram cannot supply elevations, gradients or clearance. Switch back to **Surface** or **Crossings** to compare available metric evidence. [Screened airborne bands](PROFILES.md) support 60 of 87 elevated rail and street candidates in Akihabara. The other 27 are open questions.

## Automatic transport review

The production pass calls `transport_repair.repair(data)` on a local selection before placing the environment. It can repeat the call with the [shared section index](TILE_SEAMS.md#shared-road-sections). Both passes operate in memory and read no additional source files. They preserve the raw tags, profiles, graph, restrictions and survey evidence. Rebuild trial pier reservations when street widths change. The game continues to use its own collision data.

**Roads → Surface → Inspect** shows the previous preview width and lane count alongside a repaired section. The [width checks](CARRIAGEWAYS.md#how-the-section-check-works) first require three or more consistent cuts. On an ordinary ground street, a rejected section can replace the class estimate when the smallest strip count allowing up to 4.5 m per lane yields one to three lanes at least 2.7 m wide. Keep the directional split open on two-way streets. Preserve explicit counts, widths and conflicting or conditional evidence. Exclude parking, shoulder, cycle, bus and lane tags from this estimate. Explicitly unmarked streets cannot gain several strips through this rule.

`design.section_repair` stores the previous design values and issues. `width_evidence` keeps the local observations, including rejected sections. An inferred lane count has `lanes_source=plateau`. A change using neighboring sections adds `shared_section=true`. The viewer distinguishes estimates from tagged counts. When available, **Nearby photos** shows separate surface or lane observations, the photo distance and decision status. Proximity alone cannot establish the photographed street. These observations do not change a road's design or access.

After the original [profile pass](CARRIAGEWAYS.md#vertical-evidence), the production pass can fill an otherwise missing ground interval up to 30 m with a grade up to 6%. It requires a modeled profile whose only gap reason is a missing road face. Both ends need modeled heights on the same alignment or at verified ground-only graph nodes. The new samples carry the label `supported`. No extrapolation extends the ends. Ambiguous levels, clipping breaks, conflicting junctions, bridge or tunnel transitions and mixed terrain and model references stay open.

`transport_repairs` counts `lane_estimates` and `shared_widths` by way, `height_estimates` and `unresolved_height` by supported and missing sample respectively, and `tag_order` by [rail crossing](VIADUCTS.md#reconstruction-and-review-rules). The counts describe the current selection. A way crossing the grid can contribute to more than one window. Run `python3 -B -m unittest test_transport_repair` and `node test_transport_panel.js` from `tools/world-store`.

## Stored information and checks

The local selection adds `transport_version=1`. Feature indices only have meaning in that saved selection.

- `roads` stores counts. Each street has a `design` with width, lane and surface provenance, issues and a profile of longitude, latitude, absolute elevation in meters or null, distance from way origin in meters and evidence class. The original profile is preserved.
- `graph` contains nodes, edges, crossings, movement triples and rule decisions. A movement triple holds the via node ID, incoming edge ID and outgoing edge ID. Withheld entries additionally list relation IDs. Each street's `network` links it to its edges and components.
- `viaducts` stores proposed runs and trial support sites. An elevated crossing's `passage` gives the linked span IDs or an unresolved reason. Coordinates are longitude and latitude. Vertical values use each source's original meter reference.
- Open a pre-transport selection to derive overlays offline in memory. Retry the area to rebuild and persist them with current cached evidence. The compact registry query omits dense profiles. Use `--full` for one street's geometry, outgoing movements and restrictions or a railway's proposed spans.

Run the [synthetic checks](../../tools/world-store/README.md#test-without-maps), then restore each selection offline and compare counts. Confirm distinct edge IDs, valid object references, a degree sum equal to twice the edge count and finite mesh coordinates. The game does not load these artifacts. Keep imported sources and saved windows outside Git. Street geometry and turn data derive from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL 1.0. See the linked survey notes and each selection's data credits for other providers.
