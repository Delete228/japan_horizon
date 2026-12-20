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
