# Street details in the desktop preview

[Road reconstruction](ROADS.md) · [Source check](AKIHABARA.md) · [Street generator](../../tools/world-store/streetscape.py) · [Builder contracts](../art/WORLD_GENERATOR_SPEC.md#register)

The environment pass uses the saved road design and graph. It runs locally. Opening a selection does not request new street data. The output is visual guidance for the [map workflow](ROADMAP.md). A crossing, signal or sidewalk grants no permission to drive, turn or enter a site.

## What comes from the map

- The [PLATEAU pilot](AKIHABARA.md#plateau-coverage-changes-within-a-short-drive) uses furniture functions `1110` for crosswalks, `1120` for stop lines and `1030` for lane dividers. Check these code lists for other releases. Fit transverse paint by projecting the record onto a nearby road section. Clip the lateral extent to its width. Split lane triangles at disconnected components and check the width, lateral offset and profile interval of each stripe. Reject ambiguous dimensions. Suppress nearby generated dashes where a measured divider fits.
- New OSM site downloads include bus stops, traffic signals, crossings, street lamps, traffic signs and utility poles. The existing amenity query supplies vending machines. The local cache retains previous extracts. Older snapshots can lack the newer node classes. A train station supplies no bus stop or surface height. Indoor, upper-level and building-linked points stay out of the roadside layer. Check the saved selection for source versions and credits.
- Use a verified, eligible road with elevation samples. A conditional closure can preserve mapped detail when the way has verified geometry and a known direction without restricted access. This leaves the routing exclusion intact. A source point inside a road can anchor a proposed signal or sign beside it. Other roadside props keep their mapped plan position or are omitted.
- A mapped object's `state` is `derived`. The fit, height, dimensions and orientation involve modeling choices. An automatic addition is `generated`. Keep unresolved source features available for inspection even where no detail was placed.

## How to read the geometry

Each object has a stable ID for its source, purpose and placement. `feature` identifies the source index within this selection. `params.road_id` points to the road's persistent identity even when the source is a separate place or paint record. The local `points_m` follow east, north and absolute source elevation. Horizontal chainage `s_m` starts at the source way origin. Signed `t_m` is positive to the right of increasing chainage. It describes the center of a transverse marking or the initial offset of a longitudinal strip. Side labels follow that same orientation. Point yaw increases clockwise from north. The projection uses zero crossfall.

| Detail | Rule |
| --- | --- |
| Sidewalk and curb | Honor side-specific evidence first. The automatic fallback uses paved arterials at least 5.5 m wide. A 2.08 m walk rises 0.12 m and includes the 0.16 m curb strip. |
| Guardrail | Place inside the modeled width on bridges, ramps and motorways. Reject unmeasured intervals. A modeled bridge can continue above water. |
| Marking and crosswalk | Use accepted paint first. For gaps, try 3 m lane dashes on a 6 m pitch with lane evidence. Honor `lane_markings=no`. A sufficiently long arterial approach may receive a 3 m zebra crossing. Preserve explicit unmarked crossings. The 5 cm display lift prevents coplanar faces. |
| Lamp, sign and signal | Try 31 m light spacing and 105 m sign spacing on paved arterials. Respect explicit lighting tags. A generated signal requires a generated crossing at a junction with at least four incident edges. These are schematic placements with no traffic logic. |
| Pole and wire | Try one side of a residential or unclassified street at a 24 m pitch. Use a separate world-key phase per purpose and street. Connect adjacent successful proposals on the same clear section, with a half-meter center sag. Each wire names both supports in `params.poles`. |
| Bus stop and vending machine | Require a mapped object near an eligible ground profile. Never infer one from retail density. |

Split at missing elevations, trim generated strips at junctions and check each swept segment against buildings, water, other streets, rail corridors, pier locations, trees and mapped parking entrances. Leave tunnels, service roads, tracks and known loose surfaces undecorated. A second pass checks entrances, rail clearances and spacing between props. It removes wires that lost either pole. The desktop budget is 12,000 street objects per selection, with an issue on the last retained proposal if truncated.

The nearest-road fit can miss a crossing on divided carriageways or place it on only one side. An incomplete source extract, narrow frontage or conservative plan exclusion can leave a gap. Review clearances and placement against independent evidence before any bake. A saved `jh.environment.v1` attachment does not yet implement the final lane, traffic, collision or asset contract.

## Verification

Run `python3 -B -m unittest discover -s tools/world-store -p test_streetscape.py` from the repository root. The tests use synthetic profiles, closures, obstacles and mapped tags. The offline pilot accepted 7 source-derived crosswalk proposals in Akihabara and 22 in Edobashi. The Hachioji selection had no mapped pavement materials. It produced poles and wires without adding asphalt or lane markings. These counts refer to preview fits in the saved windows. They do not measure survey completeness.
