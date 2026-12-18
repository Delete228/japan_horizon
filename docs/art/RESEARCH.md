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
