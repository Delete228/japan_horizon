# Kanto pilot · The first two drives

**Design work in progress.** This is a 2D review of an authored world. The pilot keeps local dimensions in meters. We can shorten the distance between districts, remove repetitive blocks and design connections. Tokyo Bay remains the playable default. The [wider proposal](../HONSHU_WORLD_PROPOSAL.md) has no fixed production footprint.

## Review the four sheets

From the checkout root, run the following with Python 3.9 or later. Open `output/kanto-review.html` locally. The result is self-contained. Use the tabs, zoom buttons and drag gestures. The source drawings also open separately.

```sh
python3 docs/proposals/kanto/pass/study.py
python3 docs/proposals/kanto/review.py
```

| Sheet | What to look for | What is still a guess |
|---|---|---|
| [01 · Kanto](region/notes.md) | Toggle the roads, rail and labels. Compare Inland with Shore from Akihabara to Hamano. | The 15 × 15 km window includes water. Its grid is a trial. A district marker stands for a place, not a finished district. |
| [02 · Station](station/README.md) | Follow the blue road from Manseibashi, the red return and the separate walking route. | Footprints and turns are schematic. A loop around the block could delay the reveal too long. |
| [03 · Exit view](exit.svg) | Start without lettering. Try grayscale. Point to the entrance, then restore color and lettering. | A composition sketch with invented signs and artwork. It makes no claim to measured dimensions, signage rights or game rendering quality. |
| [04 · Haruna](pass/README.md) | Move the slider. The markers compare A and B at equal distance, including the matched elevation profile. | Contours are illustrative. The straight sections of the hairpins may still feel too regular. |

## Protect the memory before compressing the map

The first important camera belongs to a person leaving the station. The second belongs to a driver. They have different jobs. Do not put a through road across the forecourt just to show the first view from inside a car.

**At the exit.** Start at JR Electric Town South and look slightly to the right. Frame the tall screen at the arcade, the glass diagonal at Sofmap, the yellow Radio Kaikan entrance and the smaller shop fronts continuing toward Chuo-dori. The [walk from the gates](https://www.c-labo.jp/shop/kaitoricenter/access/), [Sofmap frontage](https://www.gdm.or.jp/crew/2022/0430/437662) and [arcade](https://en.japantravel.com/tokyo/bandai-namco-arcade-akihabara/69652) inform the order. Original shapes and abstract art stand in for advertising. Keep a route back toward the dark electronics stalls under the railway. Try a tiny card shop beside a narrow lane. Protect the contrast with the large [Yodobashi Akiba](https://www.yodobashi.com/ec/store/floor/0018/) volume across the tracks.

**At the wheel.** Try 500–800 m of street first. Start with the bridge, the viaduct and the corner of the yellow fascia. Test the turn from both directions before committing to buildings. Let the next couple of blocks lose their oversized signs while small workshops, cables, piers and service entrances carry the transition. Keep the first quiet stretch free of another major attraction. The target is a driver who can find the entrance without guidance and come back another way. Record where they slowed down or missed it. If the view appears only after the turn, move the corner or open a sightline before adding signs.

**In the mountains.** The separate northeast descent toward Ikaho sits beyond the regional square. Hold the profile and endpoints fixed. Compare an even sequence with a broad opening left, tighter right and intermediate left. Then drive uphill. A strong downhill sequence can be dull on the climb. Only a driven comparison can settle the choice.

## How to judge scale

Start with the order of places and the time between choices. Keep the car, doorways, lanes and clearances at usable scale. Remove repetitive intersections before shrinking a neighborhood. Protect the approach, view and departure of each selected landmark. Count quiet seconds and opportunities to return by a different road. Do not use a guessed area from a commercial game as a measurement.

The first draft makes the coastal route both shorter and potentially faster. This risks making the neighborhood route irrelevant. Compare the routes at the same speed first, then drive freely. Before adding more coastline, test whether the rivers, ordinary streets and shortcuts make the inland return worth taking. Consider the larger window only after a timed drive shows a transition needs space.

## Next playable checks

1. Keep a working Tokyo Bay baseline. Block out the station corner, rail deck and return lane using existing tools. Record a pedestrian view and the driver's view with signs on and off. Preserve the curb line, entrance and overhead clearance after rebuilding.
2. Separately build the two mountain alignments with terrain cuts, banking, shoulders, barriers and a clear braking view. Use the same car, time of day and camera for the initial comparison. Check surface continuity and visibility in both directions. Keep the terrain and road independently editable.
3. Use the same fixed-step vehicle simulation, tune, grip, contact geometry and route rules on Thor and PC. Replay a shared input sequence and review differences in trajectory, contact and braking. Reduce decorative detail before sacrificing a route cue or changing gameplay. Keep the physics tune and building generator unchanged for this phase.
4. Run the separate streaming trial before joining districts. Mark unsupported rewind or travel scenarios pending. Report actual device timings and thermal behavior when available. A drawing, an estimated journey time or a headless test cannot settle this.

No source map tiles, private records, commercial game assets or imported coordinates are included. See the individual sheets for geography references. The maintainer judges recognition and enjoyment.
