# Recreate a place like Akihabara

Use this process when the maintainer names a place for close reconstruction, including a request to treat it “like Akihabara”. The goal is to recognise the approach, the turn and the space that opens beyond it, even with the signs hidden. [AD-003](../DECISIONS.md#ad-003) applies to the selected place. The rest of the world remains authored.

**A name is enough to start.** World Builder locates the place and gathers the evidence. Use any supplied views and corrections. Never make the maintainer draw a boundary, collect screenshots or operate map tools. Ask only about an unresolved choice that materially changes the result, such as two plausible stations or incompatible eras. Continue the independent work.

## Assignment prompts

The lead passes the relevant instructions below with the named place, shared revision and area of responsibility. Include local exceptions and the approach to test.

- **World Builder.** Start with a scoped OpenStreetMap (OSM) extract for building outlines and approximate street axes. Use World Store to compare the selected geometry. Keep a single plan for the core, transition and outside connections. Separate stacked levels and verify openings from both sides. Generate from the reviewed footprints and road sections.
- **Roads & Infrastructure.** Maintain the project road profiles. Before generation, check the actual function, number of lanes and available space per segment. Choose and justify a profile, check it against local constraints and hand the dimensions to World Builder. Verify the generated street, both approaches and the narrowest turn. Check [vertical transitions in both directions](../../proposals/kanto/roads/PROFILES.md#shape-the-drive-in-both-directions).
- **Architecture.** Check each defining outline, entrance and gap. Retain simple shapes. Flag excessive detail and compare a lighter version with the original before accepting it. Coordinate changes to the ground plan with its owner. Choose [window families by building use](../../../ART_DIRECTION.md#author-a-district). Show the street with lettering hidden.
- **Lead.** Check the overlay and [drive across the boundary](#drive-across-the-boundary) in both directions. Record departures, unverified items and a repeatable regression for each corrected mistake. Add newly accepted lessons here so future teams can repeat the process without chat history.

## Agree on one plan

1. Locate the landmark, the expected arrival, what the player sees next and a way back. Check a north-up map, the [available OpenStreetMap geometry](#check-an-openstreetmap-export), an independent overhead view or site plan, and dated street views from both approaches. Look for operator plans and ground-level photos where roofs hide the street. Record source dates, disagreements and confidence. A rotated screenshot or an on-screen pin can mislead.
2. Draw two boundaries. Follow explicit directions first. Otherwise include the whole scene needed to recognise the place, including the space **between** objects. Extend the study to the next unchanged junctions. The edge of an image never sets the end of a road.
3. World Builder supplies one frame, plan revision, fixed connections, protected views and owner per object to Roads and Architecture. Identify who owns each entire stacked crossing. Roads fits lanes, shoulders, crossings, sidewalks and collision to that plan. Architecture fits masses, entrances, heights and frontage variation to the same envelopes. Resolve a conflict on the shared plan before detailing.

| Area | Preserve | Freedom |
| --- | --- | --- |
| Green core | Near-local 1:1 scale, street angles, turn order, relative distances, footprints and long axes, entrance sides, forecourts, setbacks, sightlines and vertical order. | Simplify minor details. Document any change to a defining shape, approach or access and its gameplay reason. |
| Purple transition | Connections in both directions, arrival and departure views, continuous grade, usable vehicle scale and a plausible change in street character. | Shorten repeated stretches, move secondary blocks or extend a route beyond the drawing. Blend into the authored world here. |

“About 95%” is the maintainer's visual target for the **shape of the core**. Report discrepancies in metres, degrees and route choices where supported. Never claim a measured match from a percentage of objects, an area ratio or a favourable camera.

## Drive across the boundary

Use the core as the reference for the level of detail seen from the car. The transition permits changes in geography and street character. It should be impossible to point to the seam by the sudden loss of entrances, shop depth, window articulation or roadside detail.

1. World Builder picks a busy exit and a quieter return. Cover the last frontage inside the core, the turn, the next block and the following approach. Include exposed sides and the opposite curb.
2. Architecture and Roads review one continuous drive each way with the same car, speed and camera. Save matched views before, at and after the first visible drop. Check shop and window repetition, bare walls, empty sidewalk stretches and sudden changes of rendering detail separately.
3. Fix the first weak stretch while keeping the strongest frontage intact. Compare at rest and in motion, with and without sign text. Check frame times and distant shimmer on the target device before repeating the treatment.

## Check an OpenStreetMap export

**OSM is the primary shape reference.** Use World Store in the map producer checkout as a comparison tool. Start with the two relevant layers. Consult another permitted source only to resolve a specific gap or check an important feature. Skip the full multi-source pipeline. Do not trace, scrape, measure or import geometry from Google Maps, Street View or Earth. Treat supplied annotations as design intent.

In a saved selection, check `features` for `source = osm-sites` and `kind = outline` for closed building ways, and `kind = street` with an OSM source for approximate road axes. Check original paths and attribution. A resolved building may come from another provider. The road query alone omits building outlines. The outline query at this revision can miss relation-based buildings, courtyards and parts. Verify these separately before closing a ring or filling a gap.

See [map handoff](MAP_HANDOFF.md#generated-files), then `tools/world-store/README.md` and `docs/world/WORLD_SOURCES.md` in the producer checkout. The commands below describe the producer at `88e1f92`. Check the available revision. Reuse the smallest authorised selection covering the core and its approaches.

- For a pinned run, read coverage for the selected window. Repeat `--window` for adjoining windows. Check for missing, filtered, stale or blocked layers. For a saved Viewer window omit `--run`. Never omit the window selector here. An empty list may read every window.
- For geometry from the same selection, use `source_inputs.selections(root, windows=[window], run=run)` with a nonempty window key. For a saved Viewer window only, inspect a known object with the second command. Verify matching source digests before combining sources.

```sh
python3 -B tools/world-store/world_sources.py --store "${JH_WORLD_STORE:?}" \
  coverage --run "${RUN:?}" --window "${WINDOW:?}" --json
python3 -B tools/world-store/registry.py --store "${JH_WORLD_STORE:?}" \
  --window "${WINDOW:?}" --full "${ID:?}"
```

- For an existing standalone catalogue, use `world_store.py query --bbox W S E N` with the private store configured. Bounds are longitude and latitude in degrees. Check `truncated`. Compact results omit vertices. Use `preview --bbox W S E N --output "$NEW_PRIVATE_HTML"` for a new private map, or `world_store.query(db, bbox, limit=limit, geometry=True)` on a read-only connection for paths. Confirm which features actually come from OSM. Building outlines and heights may have a different provider.
- If coverage is missing, request a bounded extract from the producer within the assignment or use a permitted OSM/Overpass extract in a separate private location. Even an offline Viewer session can write derived data. Continue with available independent plans and views and record gaps. Missing paths do not prove closure. A name or rectangle cannot authorise a replacement. For a real edit follow the [verified object and scene handoff](PROJECTS.md#whole-area).
- Keep the selection, query, date, digest, IDs, coordinate transform, credits and licence with private evidence. Retain [OpenStreetMap attribution](https://www.openstreetmap.org/copyright). Keep source data, screenshots and overlays out of the game repository. Leave the producer's databases, manual queues and published exports untouched.

## Choose road sections before generation

Roads owns the [profile table](../../proposals/kanto/roads/PROFILES.md) in the road or integrated pilot checkout. For each stretch between changes of use or constraint, record its purpose, direction, through and turning lanes, usable width per lane, paint, shoulders, separate sidewalks, crossing width, total paved width and transition points. Check independently against permitted street views, operator plans or public road drawings. Treat OSM `highway`, `width`, `lanes` and directional tags as clues. A divided road can have more than one mapped axis. Parking, boarding and turning space can look like through lanes.

Where evidence is weak, mark the profile as an assumption and test it. Where it conflicts with a station entrance, pier or protected turn, resolve the section with World Builder and document the exception. Keep experiments local until accepted. Use the B2 Wide section as the starting point for new open country roads. Identify deliberately narrow passes separately. Use the same reviewed dimensions for pavement, paint, barriers, terrain, navigation and collision. Compare generated clearances against the chosen profile.

## Review building complexity

Keep a clean, simple footprint. If many short edges generate redundant wall panels or triangles, preserve the source separately and try a simpler working copy in local metres. Remove duplicate vertices and merge near-straight runs first. Protect entrance recesses, characteristic corners and curves, setbacks, shared walls, courtyards, passage edges and support points. Keep cosmetic detail in the facade where possible.

Compare vertex and generated face counts before and after, maximum boundary displacement and the narrowest gap. Check closed rings, holes, winding, self-intersections, neighbour overlaps and door alignment. Inspect both the overlay and matched street views at near and far detail. Check vehicle clearance and collision. Reject or reduce the simplification if a landmark changes character or a route changes. Cosmetic levels of detail must keep the same playable geometry.

## Compare twice

**Before detail.** Register the reference and game plan north up in a common local metre frame. Record the origin and axes. Use fixed independent landmarks to check scale and direction. Hold back a third point to expose drift. Overlay the plans or compare them side by side at identical scale. Keep one transform across the core. Never stretch individual blocks to hide differences. Compare the following, then correct the plan and repeat.

- Check junction offsets, bearings, street widths and lane counts. Compare one usable lane between the inside edges of its markings. Record shoulders, sidewalks on each side and crosswalk widths separately.
- Compare footprint length **and** width, long axis, entrance side, curved corners, height and the full space to the next building. A plausible area can hide a quarter turn.
- Inspect decks visible and hidden. Sort shops, piers, walls, pedestrian passages and vehicle crossings by level. Trace each approach through the exit. A map intersection, street imagery coverage, an OSM layer tag or headroom alone cannot prove a drivable connection. Keep unknown access explicit.

**In the game.** Check the exported layout and simple volumes from a fixed pedestrian viewpoint and the driver's camera before adding signs. Repeat with finished fronts. Drive both ways and take the return with the same car, camera and controls. Check navigation, visible openings and collision together, including a blocked shortcut. Preserve matched views and add a regression for each corrected mistake. The lead reports what was tested, what remains uncertain and the next comparison. The maintainer judges the drive.

For each place leave a short reusable record in the task notes.

| Record | What the next owner needs |
| --- | --- |
| Place and scope | Named arrival, green and purple boundaries, exclusions, protected views and return |
| Evidence | Dates, private reference keys, coverage, missing layers, origin, axes and check points |
| Comparison | Reference vs game, difference, correction or deliberate compromise, owner |
| Verification | Content revision, plan with and without decks, matched views, driven and blocked routes, platform, pending checks |

## Akihabara example

Use the latest two-colour boundary for the station core, including the angled streets south of the Sobu tracks. The earlier view adds northern context. Keep both rail directions, the Electric Town exit, atré, the Radio Kaikan corner, the lane beside namco and the occupied shops below the deck. Check what a person sees on leaving the station separately from what a car can reach.

Across JR, Yodobashi's long axis follows Showa-dori. Check the curved station-facing corner and the open bus and taxi loop with its island between the station and the store. A wide east–west block or a street drawn straight through the island fails this comparison. See the [store access diagram](https://image.yodobashi.com/cms/original/Z120700/v002/pdf/0018.pdf) and [station approaches](../../proposals/kanto/README.md#protect-the-memory-before-compressing-the-map).

Keep the southern approach from the river. Continue Chuo-dori north for the requested extra 300–400 m, with distinct shopping blocks, a major junction and a quieter parallel return. The purple outline allows a transition beyond the image. Reuse these checks elsewhere with local landmarks and distances.
