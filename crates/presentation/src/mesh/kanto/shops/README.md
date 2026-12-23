# Reusing the Akihabara street fronts

The [pilot](../../../../../../docs/proposals/kanto/README.md) builds these shops once in the static city mesh. The kit combines original procedural parts with the game's existing [Building Studio materials](../../../../../../ART_GUIDE.md#materials-and-districts). It adds no texture slot, generator change or runtime file.

## Fit a lot

1. Start with a counterclockwise convex lot and a ground elevation in meters. `Front::edge` puts the origin at the bottom center, with +X to the viewer's right, +Y up and +Z out to the street. Use `section` to split a frontage. Use `left_origin` for measured offsets from one end.
2. The Akihabara adapter in `site.rs` assumes non-overlapping rows and ground-based neighbors. A street normally covers the face with 1.5–9.01 m to pavement. The north cross street keeps its old centerline allowance. Where Chuo changes width or the river street bends, the smallest overlapping setback limits the entire front. The adapter accepts up to 0.1 m of lateral change per meter along the wall. The map owner controls lots, collision and access.
3. Reserve a stable identity in `Shop::new`. Numbered sites keep their assignments. Other names, including `shop_chuo_*`, use a bounded variation key outside the numbered range. This key can repeat. Always use the original site ID for identity.
4. Use `store` and `upper` together or build a row with `tenant`. They meet at 2.92 m. Keep glazing clear of any backing plane. Allow at least 3.30 m of frontage for a door, 0.90 m per outer pier and 0.88 m of depth behind the threshold. Short faces from 2.60 m get a recessed display. Detailed shops from 10.80 m get a separate service or lobby bay. Choose sign locations before windows. The stair needs a 6.05 m run and a 0.96 m recess. Check corner cuts and the opposite wall.
5. Use cladding, joints and service fittings on open backs. In a gap up to 2.01 m retain only cladding below the neighbor's roof. Cull shared walls up to that roof. Doors and stairs are visual cues. They create no new access.

## Compose a street

- `trade.rs` provides stepped sign cases, repeating window bands and a record emblem. Each band uses one quad at the scale of paired windows.
- `station.rs` fits the three landmark envelopes. The west wall of Radio Kaikan keeps the counter, sales gallery and stair entrance on both the 39 m and 26 m plans. On the shorter plan the lower `shop_180` annex carries the card stalls. Preserve the yellow entrance, corner cut and measured edge order when changing the plan.
- `chuo.rs` groups narrow tenants on the E=0 arterial from N=150. Components and repair shops lead into game rooms at N=330, then studios from N=432. Over a retail podium the tall corner building also faces the `outer` crossing. The quieter side streets pair walk-in shops with deliveries and service cores on long lots. These boundaries and colors are art direction for the pilot.

## Review

Run `cargo test --locked -p presentation kanto::shops -- --nocapture`. The tests exercise frontages from 3.33 to 43 m, adjoining roofs, two station layouts, named addresses on both sides, changing road widths, clearance and triangle validity. The vertex guards allow 3.6 MB for the original shops, 0.8 MB for the three plaza landmarks and an average 300 triangles per added site plus a shared allowance. Check sustained frame times on Thor separately.

Compare with `979e6c1` in the B600 chase camera at 110, 465, 486 and 499 m. Check the turn, yellow entrance, sight lines and window shimmer. On the extended plan use a fixed eye at (63, 88, 1.9) facing (78, 72, 7.7) for the west gallery. Look toward (3, 552, 9) from (−3, 452, 2.3), then move 70 m north. Return south from (−52, 545, 2). Coordinates are east, north and elevation in meters.

[Card Labo's walking directions](https://www.c-labo.jp/shop/kaitoricenter/access/) and [Japan Experience's shopping guide](https://www.japan-experience.com/all-about-japan/tokyo/shopping-souvenirs/akihabara-shopping) informed the station sight line and the spacing of signs above the avenue. [AKIBA PC Hotline](https://akiba-pc.watch.impress.co.jp/docs/news/news/1507260.html), [SoundStage! Solo](https://www.soundstagesolo.com/index.php/features/465-the-rise-and-fall-and-maybe-rise-again-of-akihabara-electric-town) and [ITmedia](https://www.itmedia.co.jp/pcuser/spv/2005/16/news017.html) informed the short awnings, drawer counters and narrow entries. Photos served as visual references only. Dimensions, finishes and placements are authored for the pilot.
