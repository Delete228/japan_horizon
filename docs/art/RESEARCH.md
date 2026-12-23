# Art research

[Art direction](../../ART_DIRECTION.md) · [Decision log](DECISIONS.md) · [Artist guide](../../ART_GUIDE.md)

Give each question the next R number. Record the date, author or PR, status, sources, hypothesis and comparison method. Add observations, test limitations and a link to any resulting decision. For external references, link to the original work, credit the creator and describe the detail of interest. Record the provenance of assets added to the game in [CREDITS.md](../../art/CREDITS.md).

## R-001

**Electric facades in motion · 19 December 2026 · Planned**

How can shop windows retain photographic detail at a stop without shimmering under acceleration? Large areas of reflected light and simpler frames may help players distinguish shopfronts even at low resolution.

Start with the [Electric street scene](../electric.png) and [window texture](../../art/buildings/electric/window.png) from version 0.1.12. Use the Art Workshop to compare the original with a photographic variant of your own. Export the same image at two resolutions. Record the dimensions of both sources and the resulting texture layers. If the importer resizes both to the same dimensions, account for that when interpreting the results.

1. Choose a facade and a neighbouring building that uses the same window. Capture each variant outside the shop and on the approach to the intersection. Keep the car, camera, lighting, display resolution and graphics settings fixed.
2. Drive the same route slowly and at speed. Record both speeds, the device and the game version. Follow the [debugging rules](../DEBUG.md) when controlling the game.
3. Compare repetition, seams, frame shimmer and visibility of the car silhouette, road edge and turn. Record observations separately for Thor and Windows.
4. Attach the comparison to the PR. For a lasting example, save your own paired screenshots under `docs/art/comparisons/R-001/`. Include test conditions and available metrics from the [design agent brief](../../art/AGENTS.md).

For a separate [graphics settings](../../README.md) comparison in 0.1.13 or later, pause at the same viewpoint with one texture variant. Record **ANTI-ALIASING** and **ANISOTROPY** on each device. Change one setting at a time, check facade edges and the road surface, then resume at the same speed to judge shimmer. Note any unavailable modes.

**No results yet.** Texture dimensions and filtering remain open questions.

## R-002

**Visual references · 19 December 2026 · Gathering references**

Which details evoke mid-2000s racing games on a modern display? The team suggested the following starting points. Individual screenshots still need to be selected.

| What to compare | Where to look |
|---|---|
| Bodywork, highlights and street lighting | Need for Speed Underground 2 |
| Asphalt, facades and density of detail | Need for Speed Most Wanted (2005) |
| Daylight, proportions and readability on a handheld | Gran Turismo 4 and Gran Turismo PSP |
| Japanese road infrastructure | Tokyo Xtreme Racer and photographs of real streets |
| Mountain roads and vegetation | Initial D Street Stage |

For each image, link to the original source. Describe what players can see from the driving camera, which technique to try and how it might interfere with driving. Collect HUD examples separately. Test the chosen technique by staging a similar view on the test map using original assets and compare it with the current game.

## R-003

**Building fronts and silhouettes · 20 December 2026 · Japan Horizon contributors · Offline trial**

Can the same shop adapt to a wide corner lot and keep a single identifiable entrance? Does removing facade details preserve the building's color and outline? See the [building kit plan and references](BUILDING_KIT_PLAN.md) and [original artwork credits](../../art/CREDITS.md). Use [Building Studio](../../tools/world-builder/README.md) to reproduce the views. Both captures show synthetic lots. They contain no survey imagery.

| [Shop stack](comparisons/R-003/shop_stack-near.png) · Orbit · Near | [Asakusa](comparisons/R-003/asakusa-near.png) · Street · 30 m · Near |
|---|---|
| ![Six stories with a single convenience store below the apartments](comparisons/R-003/shop_stack-near.png) | ![Kaminari-mon between two timber shops with sign textures hidden](comparisons/R-003/asakusa-near.png) |

On macOS 26.5.2 ARM64 with Python 3.14.11 and the local WebGL 2 preview, start with the default 12 × 10 m shop. Redraw the outline with six points and a 24.5 m front. The L-shaped version measured 156.25 m². Both had one street entrance and the longer version filled the additional bays with displays. The geometry test also compares 12, 32 and 80 m fronts.

Compare the three fictional streets with lettering disabled, using Near at 30 m, Mid at 100 m and Far at 230 m. The gate and lantern remain visible in Asakusa. The stripe on the Chiba shop survives the loss of its windows. In Akihabara the distant office initially changed from blue glass to the district wall tint. The simplified front now keeps the same glazing tint across all three levels. The repeating office grid is still conspicuous up close. Tokyo Skytree retains both decks in the 1.2 km view. Chase uses the stationary camera lens and height with an original silhouette guide. The 30 and 90 km/h passes are straight approaches in the preview.

| Example | Near triangles | Mid | Far |
|---|---:|---:|---:|
| Shop stack | 3,726 | 898 | 46 |
| Corner shop | 514 | 258 | 42 |
| Timber hall | 1,034 | 470 | 68 |
| Loading bays | 602 | 62 | 14 |
| Temple pool, default key | 1,198 | 698 | 60 |
| Tokyo Skytree | 13,680 | 6,180 | 2,280 |
| Tokyo Tower | 5,808 | 2,784 | 1,824 |
| Kaminari-mon | 4,014 | 2,766 | 1,478 |
| Tokyo Station, Marunouchi | 12,338 | 6,938 | 1,258 |

The 422 source and asset files under the kit occupy 9,933,109 bytes. The 22 new PNGs use 87,642 bytes on disk. At native size with all mip levels, their estimated RGBA8 cost is 6,447,320 bytes before alignment, excluding existing shared materials. One sequential pass over the 39 gallery examples with the kit already open took 0.64 s. This timed Python generation of all individual building levels and the near street scenes, excluding file export and rendering.

No new assets are bundled with the game. A controlled drive through a turn, stability of fine window frames in motion, game draw calls, frame times and peak memory on Mac, Windows and Thor remain to be checked after integration. No change to the art direction is proposed.

## R-004

**Street profiles and occupied facades · 20 December 2026 · Local review · PR #7**

Can an artist distinguish a residential slab, an electronics district and a market lane from their approach views? Varying details within a consistent building and changing the width, lighting and layout of each block should give the districts different silhouettes. The [review builder](../../tools/world-builder/README.md#browse-the-15-street-studies) uses two fixed cameras for each location. These are visual studies based on the approved reference selection. They do not reproduce measured streets.

[First views](comparisons/R-004/street-studies-1.jpg) · [Second views](comparisons/R-004/street-studies-2.jpg) · [Original artwork](../../art/CREDITS.md)

| Location | Reference and photographer | Detail to compare |
|---|---|---|
| Akihabara | [01A · ElHeineken](https://commons.wikimedia.org/wiki/File:Akihabara_Night.jpg) | Projecting light boxes and large posters above shops |
| Kabukicho | [02A · Basile Morin](https://commons.wikimedia.org/wiki/File:Kabukicho_red_gate_and_colorful_neon_street_signs_at_night,_Shinjuku,_Tokyo,_Japan.jpg) | Red entry arch and individual tenant colors |
| Omoide Yokocho | [03A · Alexkom000](https://commons.wikimedia.org/wiki/File:2024-10-20_Omoide-Yokoch%C5%8D,_Shinjuku.jpg) | Warm counter light and hanging lanterns |
| Nakano Sun Mall | [04A · Charlie fong](https://commons.wikimedia.org/wiki/File:Nakano_San_Mall_Shopping_Street.jpg) | Repetitive covered span and changing shop widths |
| Asakusa | [05A · Asturio Cantabrio](https://commons.wikimedia.org/wiki/File:Asakusa_Nakamise_2021-12_ac.jpg) | Low eaves, cloth and timber |
| Yanaka & Nezu | [06A · Rubber Soul](https://commons.wikimedia.org/wiki/File:Steegje_in_Nezu_2-ch%C5%8Dme,_Bunky%C5%8D-ku,_-6_oktober_2013_a.jpg) | Small setbacks, plants and wires |
| Den-en-chofu | [07A · Syced](https://commons.wikimedia.org/wiki/File:Houses_in_Denenchofu.jpeg) | Deep plots, trees and boundary walls |
| Takashimadaira | [08A · 東京団地鉄道](https://commons.wikimedia.org/wiki/File:Toei_Tatsumi_danchi_tdr.jpg) | Shared balcony rhythm with different apartments |
| Makuhari Bay Town | [09A · Xser21](https://commons.wikimedia.org/wiki/File:%E5%B9%95%E5%BC%B5%E3%83%99%E3%82%A4%E3%82%BF%E3%82%A6%E3%83%B3%E3%81%AE%E8%A1%97%E4%B8%A6%E3%81%BF.jpg) | Pastel blocks and shops turning the corner |
| Toyosu & Shinonome | [10A · Souka Kinmei](https://commons.wikimedia.org/wiki/File:Canal_Zone.jpg) | Tower pairs and lines of lights above the water |
| Ginza | [11A · Basile Morin](https://commons.wikimedia.org/wiki/File:Illuminated_street_corner_at_blue_hour_-_facade_of_the_building_Fujiya_in_Ginza_Chuo-ku_Tokyo_Japan.jpg) | Glass blocks and large corner advertising |
| Marunouchi | [12A · Kestrel](https://commons.wikimedia.org/wiki/File:Tokyo_Station_Marunouchi_Building_P5228787.jpg) | Brick station against office glazing |
| Chiba Roadside | [13A · LERK](https://commons.wikimedia.org/wiki/File:Ministop_Kashiwa-akehara_2chome_store_20260222_151947.jpg) | Parking and a continuous shop band |
| Chiba Monorail | [14A · ノボホショコロトソ](https://commons.wikimedia.org/wiki/File:Chiba_Urban_Monorail_01.jpg) | Suspended vehicles and exposed supports |
| Tokyo Port | [15A · ナカタニゴー](https://commons.wikimedia.org/wiki/File:Hinode_Pier,_Tokyo_01.jpg) | Loading bays, long sheds and open quays |

Compared both camera sets in the local WebGL 2 viewer on macOS ARM64. Repeated camera graphics were conspicuous on the first Akihabara pass. Additional artwork gives the neighboring shops different subjects. Warm reflected light makes the counter and stools visible in Omoide. The Ginza side street now continues past the shop corner. The reference sheets capture the local review before minor overhead line adjustments. In the default Shop stack orbit, switching from Off to Makuhari keeps the single entrance and adds apartment lighting and plant pots. The automatic guards now share one design across the front. This example used 3,726 near triangles with the profile off and 1,670 with the profile on.

The 45 additional PNG files use 60,304 bytes on disk and approximately 5.78 MiB in RGBA8 with mipmaps at native dimensions. This estimate excludes alignment and render targets. None of the review assets enter the game build. The scenes use static props, simplified distant buildings and manually arranged roads. Gameplay clearance, a controlled driving comparison, device frame times and GPU memory remain untested. This experiment leaves the existing art direction unchanged.

## R-005

**Map-controlled buildings · 20 December 2026 · Offline review · PR #7**

Can a resolved map appearance reproduce the street studies while keeping site constraints? The [first views](comparisons/R-005/street-studies-1.jpg) and [second views](comparisons/R-005/street-studies-2.jpg) use the same cameras and road layouts as [R-004](#r-004). The two new sheets were exported from the local WebGL 2 viewer on macOS ARM64. They contain original kit artwork by Japan Horizon contributors under GPL-3.0-only. The photo index remains private. See the sources above for the visual targets of all 15 studies.

The [review scenes](../../tools/world-builder/streets.py) contain 225 building placements including landmarks. The generator routes use separate [companions](WORLD_GENERATOR_SPEC.md#traits). The wide Akihabara shops leave end piers beside the windows for posters. Kabukicho uses stacked light boxes, Asakusa uses timber and short curtains and the housing estates use repeated rails with varying household details. Toyosu and Marunouchi now have brighter groups of occupied windows. Frontage props in the scene remain manually placed scale references.

In Studio, importing the supplied pair in reverse order loaded the 10 m retail frontage below five office floors. Changing the width to 15 m flagged the stale front length and blocked export until synchronization. The tint regression keeps the same entrance, parts, bounds, projections and generation key. For the plain site route, all three GLB byte digests, socket data and choices matched the previous kit at `7700cdd` across 41 cases including legacy street settings.

External objects await world placement. The straight exterior stair needs a matching 3 m flight. Spiral and switchback requests retain a diagnostic. Very large buildings can simplify upper details to stay within the local mesh budget. The preview uses opaque tints for lamp temperature and brightness. No driving, mobile performance or runtime integration was tested in this study.

## R-006

**Exterior fire escapes · 20 December 2026 · Building Studio on macOS ARM64**

Can the stair silhouette distinguish a compact spiral from two opposing flights on the same service wall? In the WebGL 2 viewer, start with [Spiral escape](../../tools/world-builder/README.md#compare-fire-escapes) and change only `services.fire_escape`. The site has four 3 m stories, an 11 m rear wall and 3 m of clearance. Each row uses the same viewing direction with Studio fitting the building bounds. The clear wall shows the previous appearance for both requests in [R-005](#r-005).

| Near view | No stair | Spiral | Switchback |
| --- | --- | --- | --- |
| Orbit | ![Bare rear wall](comparisons/R-006/none-orbit.jpg) | ![Spiral and landing doors](comparisons/R-006/spiral-orbit.jpg) | ![Two flights per story](comparisons/R-006/switchback-orbit.jpg) |
| Opposite corner | ![Wall from below](comparisons/R-006/none-reverse.jpg) | ![Central mast and curved rail](comparisons/R-006/spiral-reverse.jpg) | ![Half landings and braces](comparisons/R-006/switchback-reverse.jpg) |

The amber rail traces a turn around the mast or a change of direction at each half landing. The lower view separates the landings from the wall. At mid detail the switchback retains both slopes. At far detail both treatments leave the same shell.

The offline compiler produced the following triangle counts and GLB sizes for `spiral_escape` with world key `japan_horizon`. Each far mesh has 36 triangles and uses 4,468 bytes.

| Setting | Near triangles | Near GLB bytes | Mid triangles | Mid GLB bytes |
| --- | ---: | ---: | ---: | ---: |
| None | 3,944 | 283,996 | 1,206 | 89,380 |
| Spiral | 6,467 | 437,696 | 1,586 | 114,476 |
| Switchback | 6,794 | 457,332 | 1,704 | 121,552 |

Both stairs use [existing materials](../../art/CREDITS.md#building-kit-v1). The comparison images stay in documentation. No new textures or game assets ship with this change. The offline checks cover reserved space and repeated exports. A drive past neighboring buildings, shimmer in motion, frame times and peak memory on game devices remain untested.

## R-007

**Can a shop and a viaduct change together without narrowing the street?** The [district demo](authoring/README.md#review-a-district) uses an invented shop, road and railway in `demo_grid`. The authored version changes the shop variation from `0` to `corner_02` and moves the west support from east −10 m to −12 m. The track and entrance should stay fixed. Both versions use kit revision 3 and the same camera for each pair.

| View | Original | Authored |
| --- | --- | --- |
| Orbit | ![Original rail span and shop](comparisons/R-007/base-orbit.jpg) | ![West pier moved two meters](comparisons/R-007/review-orbit.jpg) |
| Street at 30 m, near | ![Original approach](comparisons/R-007/base-near.jpg) | ![Authored approach](comparisons/R-007/review-near.jpg) |
| Street at 100 m, mid | ![Original approach at mid detail](comparisons/R-007/base-mid.jpg) | ![Authored approach at mid detail](comparisons/R-007/review-mid.jpg) |
| Street at 230 m, far | ![Original span silhouette](comparisons/R-007/base-far.jpg) | ![Authored span silhouette](comparisons/R-007/review-far.jpg) |

The gap stays open through all three distances. The road surface at 4 m and the underside at 11 m leave 7 m clear. Moving the same support to station 20 m fails the protected passage check. The change in shop detail is easiest to see near the building. The support position remains visible in the simplified span.

| Synthetic assembly | Near triangles | Mid triangles | Far triangles | Combined GLB bytes across all levels |
| --- | ---: | ---: | ---: | ---: |
| Original | 4,248 | 1,534 | 124 | 412,376 |
| Authored | 4,226 | 1,534 | 124 | 411,600 |

Inspect the [arched passage](comparisons/R-007/arch.jpg), [station approach](comparisons/R-007/station.jpg), [pedestrian bridge](comparisons/R-007/footbridge.jpg) and [interchange](comparisons/R-007/interchange.jpg) from the same Studio session. The arch uses the same 16 segments for its visible curve and its obstacle boundary. Legal lane transitions come from the supplied junctions and ports.

Captured in Building Studio on macOS ARM64 with WebGL 2. The 40 and 100 km/h approach previews move a camera. Game driving on these structures, checkpoint and recovery behavior, device frame times and AYN Thor rendering remain untested. [Credits](../../art/CREDITS.md#building-kit-v1).

## R-008

**How dense should the shopping avenue be?** Compare the [Akihabara street map](https://akiba.or.jp/town/), [electronics district photographs](https://www.japan-guide.com/e/e3003.html), [temple district](https://www.japan-guide.com/e/e3004.html), [Daikoku PA](https://www.shutoko-sv.jp/pa/daikoku) and [Irohazaka](https://www.japan.travel/en/spot/301/). These are composition references. The playable region uses original geometry and lettering, synthetic fixtures and the existing [building kit](../../ART_GUIDE.md#practice-map-buildings). No photographs, street coordinates or imported map tiles are part of the scene.

Compare the Arcade chase camera at rest and after 180 steps at 70% throttle. In the first pass the station stood behind a broad empty apron. Narrow, deep commercial parcels and tighter setbacks now frame the exit. A black-and-white crossing and the station clock mark the turn. At the summit the first panorama left daylight below the far ridgeline. The lower horizon and lighter haze now reveal the bay and tower between the slopes.

On Apple M4, inspect the station, scramble, pagoda, double ramp and summit in the game. The full-screen route preview also has headless mesh checks. On AYN Thor the stationary Arcade start showed 119 FPS, 8.4 ms per frame and 120 Hz physics on the lower panel. This is a single sample. Sustained frame times, thermal behavior and physical controller feel still need a longer drive. The shoreline remains angular and distant buildings lose signage.

## R-009

**Reading the climb and the station approach · 23 December 2026 · Kanto pilot**

Can a single view show both the length of the pass and the shape of the turns? We compared fixed cameras looking uphill at the [B2 Wide road](../proposals/kanto/roads/README.md) and compared the station from above with views along the [shop fronts](../proposals/kanto/streets/README.md). The village and upper road fit in the valley view, but folds in the slope obscure part of the middle section. A closer view shows the spacing of the three hairpins. In town, the yellow entrance and the lane under the tracks are easier to pick out at street level.

The project team used [the game renderer](../../crates/presentation/src/lib.rs) and the playable tracks at `b2c4482`. The local capture used an offscreen Metal target on Apple M4, 1920 × 960, 4× MSAA, 4× anisotropy and the normal scene shader. We hid the HUD, positioned the cars and set a fixed camera and vertical field of view for each frame. The PNGs have no post-processing. The free camera can show places the player cannot reach. These stills do not measure performance or visibility in motion.

| Frame | Camera XYZ in meters | Target XYZ in meters | Vertical FOV |
| --- | --- | --- | ---: |
| [Radio Kaikan](../kanto/akihabara.png) | 55.4, 1.19, −111.96 | 81, 3.25, −98.78 | 47° |
| [Station lane](../kanto/station-lane.png) | 131.73, 1.17, −46.5 | 129, 3.95, −87 | 44° |
| [Yodobashi](../kanto/yodobashi.png) | 183.5, 9, −155.5 | 244, 21, −182 | 51° |
| [Hairpins](../kanto/haruna-hairpins.png) | 1460, 1070, −959 | 1422, 1005, −470 | 33° |
| [Valley](../kanto/haruna-route.png) | 3620, 957, −2650 | 2660, 657, −1250 | 36° |
| [Climb](../kanto/haruna-ascent.png) | 2.3, 1.26, 7.22 | −1.25, 1.01, −7 | 39° |

Only the last row uses car-relative coordinates, with X right, Y up and Z behind the car. Place the Supercar at 2,942 m along B2 Wide facing uphill. In town the B600 faces east at X 61, Z −109 and the Drift RWD faces south at X 129.5, Z −54. For a driving comparison, repeat the same streets with the standard chase camera.
