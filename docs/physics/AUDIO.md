# Driving sound

The client synthesizes all sound locally. No third-party audio, stems, voice clips or recording data enter the build. The [handling study](RESEARCH.md#selected-handling-references) describes particular tunes. The [chassis notes](CHASSIS.md) describe the new bodies. The listening choices below do not establish the engines installed in the reference tunes.

## Evidence and listening notes

I checked the linked videos through publisher descriptions or YouTube title and author metadata, including all six suggested comparisons. I could not hear the YouTube tracks here. The four audio previews explicitly marked **heard** below were available separately. All judgments about our own takes come from offline playback and measurements. None establishes speaker balance on a handheld.

| Profile | Recording and evidence | Choice for this drive |
| --- | --- | --- |
| B600 Trueno AE86 | [Toyota](https://global.toyota/en/newsroom/toyota/36254910.html) identifies the original 1.6 L 4A-GEU. [ITB 16V drive](https://www.youtube.com/watch?v=rFh3CXhDGcw) and [modified exhaust on track](https://www.youtube.com/watch?v=hcPZxyZRxl0) are donor comparisons. **Heard** the [4A-GE exhaust start](https://freesound.org/people/qopsinonstudios/sounds/509628/), a brief catch followed by low pulses with a much finer rattle. Exact car unknown. | Retain the earlier modified flat-four interpretation for the AWD tune, with a [boxer layout reference](https://global.toyota/en/newsroom/toyota/36247827.html). The suggested 2.7 L swap and headers remain unverified. Keep the alternating emphasis and add intake bite when the throttle opens. |
| Drift RX-8 | Kyle Mohan Racing's [Road Atlanta run](https://www.youtube.com/watch?v=0M43KABigms), [dyno](https://www.youtube.com/watch?v=hEjBky9xdUw) and [higher range sweep](https://www.youtube.com/watch?v=KO4qYgN_phs). [Formula DRIFT](https://news.formulad.com/2015/behind-the-scenes/horsepower-wars-the-engine-bays-of-formula-drift-2015-by-larry-chen/) identifies a ported turbo 20B in 2015. I read the [track recording notes](https://pole.se/product/mazda_rx8/) about wastegate noise. The library car has no confirmed rotor count and I did not hear a three-rotor recording. | Use the competition three-rotor. The 2009 body year alone cannot specify the engine. Give idle a pronounced irregular beat, then smooth the three pulses per shaft turn under boost. |
| Supercar FXX-K Evo | [Mixed K and Evo onboard, start and acceleration](https://www.youtube.com/watch?v=43Vj9Gr7Wzg), [eight Evos at Monza](https://www.youtube.com/watch?v=V9fIusvK9oI), [Ferrari specifications, page 9](https://cdn.ferrari.com/cms/network/media/pdf/XXPROGRAMME_F1CLIENTI_Brochure_Ferrari.pdf#page=9). **Heard** low, closely spaced pulses and an increase in mechanical air noise around 9–17 s in the [F456 V12 example](https://freesound.org/people/djbono/sounds/18771/). This is a different Ferrari. | Model the combustion side of the hybrid 6.262 L V12. Keep three pulses per bank per turn audible above six combined pulses. At 9,000 RPM those are 450 and 900 Hz. Roll back the 1,800 Hz harmonic and give this car the shortest cut. |
| Rally Focus RS WRC 2001 | [McRae at Sanremo](https://www.youtube.com/watch?v=6Ct8AHPgHI8) includes a puncture. Exclude that tire reference. Compare [Finland onboard](https://www.youtube.com/watch?v=B-l9FDqc1Vw) and [entry 4](https://www.juwra.com/finland_2001_entries.html). The [period specification](https://au.motorsport.com/rally/news/ford-galp-energia-racing-s-focus-wrc-technical-features/1951076/) describes another team's turbo two-liter four. **Heard** a [different rally car cornering](https://freesound.org/people/Debsound/sounds/120838/), with abrupt changes in rasp between short applications of power. | Use a harder edge under load and a short pressure release on lift. No assumption about the exact anti-lag map. |
| SUV Pajero IV | [Long GR start](https://www.youtube.com/watch?v=re6Lec6seto), [2010 driving POV](https://www.youtube.com/watch?v=f6W_I_N56ck), [V98W catalog](https://gazoo.com/catalog/maker/MITSUBISHI/PAJERO/200610/10121200/) and [road impressions](https://www.b-otaku.com/level3/ShortImp4/Pajero-main-2.htm). **Heard** a muted continuous rumble with intermittent bumps in the first [older Pajero gravel take](https://freetousesounds.bandcamp.com/album/gravel-road-sound-effects-4x4-interior-sound-library). This comparison is for road texture only. | Follow the long fourth-generation body with a 3.2 L common-rail 4M41 turbodiesel sound. The older 1995 2.8 L reference remains relevant to handling. Emphasize low exhaust, idle clatter and slower spool. Keep the game's RPM and shifts. |

## What the player hears

[Mike Caviezel's primer](https://www.boomlibrary.com/blog/the-car-engine-sound-primer-mike-caviezel/) discusses throttle-dependent EQ, exhaust and intake. The [Wreckfest guide, pages 6, 14 and 23](https://www.audiokinetic.com/media/blog/LoopBasedCarEngineDesign/vehicle_audio_modding_guide_for_wreckfest-Wwise2019_2_9.pdf#page=14) separates loaded and unloaded sound at the same RPM. Apply that principle to continuous synthesis. The [engine](../../apps/client/src/audio/engine.rs) combines shaft orders and changing pressure per firing with filtered gas flow. Opening the throttle brings up the higher intake band. Lifting exposes a hollow lower band. Shifts briefly reduce the simulated demand or add a blip in the audio path. A parked idle recedes slightly until the pedal opens or the wheels roll. Turbo discharge comes from an audio envelope. Pedal and positive tractive force approximate demand. There is no measurement of manifold pressure.

The [racing sound study](https://blog.lostchocolatelab.com/2012/05/racing-game-sound-study.html) and [wheel load experiment](https://incoherency.co.uk/blog/stories/oculus-quest-racing-progress.html) inform the separation of grip and road cues. The existing [vehicle snapshot](../../apps/client/src/audio.rs) sums contact power over loaded wheels and distinguishes lateral scrub, spin, lock and loose coverage. The [tread](../../apps/client/src/audio/synth.rs) starts with a brush, briefly brings out the rubber at breakaway, then widens and lowers the moving band. Slow pressure, faster grain and sparse stone impulses have different time scales. Gravel can roll without sliding. No tire sample repeats.

## Reproduce the comparison

Run from the checkout root with FFmpeg on PATH. Save the first sweep on the unmodified pilot at `979e6c1` and the rest on the audio revision. Use absolute paths for the test process.

```sh
export OUT="$PWD/output/round3/audio"
mkdir -p "$OUT"
# Original revision
JH_AUDIO_PREVIEW="$OUT/before.pcm" cargo test --locked -p client --lib audio::tests::listening
# Audio revision
JH_AUDIO_PREVIEW="$OUT/after.pcm" JH_AUDIO_DIR="$OUT" cargo test --locked -p client --lib audio:: -- --nocapture
python3 -B scripts/audio-compare.py
```

Each car WAV plays the same synthetic drive twice, before at 0 and after at 8.8 seconds. There is no music. The [comparison script](../../scripts/audio-compare.py) meters each half and applies one fixed gain per half. Check idle, the dry pull at 2.10–2.78 s, upshift, lift, slide, downshift and release. The first and last takes share the same scenario and profile RPM scaling. The [separate skidpad test](../DEBUG.md#checking-tire-feedback) uses the simulation.

- `load.wav` holds 3,800 RPM in third for B600, Drift, Supercar, Rally and SUV, four seconds each. Open the throttle at 0.55 s and release at 2.25 s of each excerpt. The test compares the waveforms after accounting for a constant gain.
- `tires.wav` isolates the tread at triple gain for inspection. Scrub grows into a slide over four seconds. Spin rises at six seconds, lock at eight, rolling gravel at ten and loose sliding at twelve.
- On macOS ARM64, 48 kHz mono, the matched sweeps reached −21 LUFS with at least 4.7 dB of true peak headroom. In order above the matched 1.5–2 kHz band moved by +0.6, −5.1, −0.7, −3.4 and −4.7 dB. B600 retains some air in this band. The fixed-RPM load increase ranged from 6.5 to 9.4 dB. Full lateral slide in the isolated response test fell from −33.7 to −37.7 dBFS RMS. The tire tests also check release, brush, lock, spin and gravel. Spectral probes cannot establish comfort.

## A soundtrack for two places

The [score](../../apps/client/src/audio/score.rs) and [instrument voices](../../apps/client/src/audio/band.rs) are original. Each performance lasts 88 bars. An introduction, theme, answer, instrumental break, bridge, returns and coda draw on three written eight-bar phrases per piece. A return may change key, the order of the phrases, the lead player, accent and chord spacing. Familiar motifs recur within a piece. There are six finite compositions.

| Area | Piece | Meter and tempo | Listen for |
| --- | --- | --- | --- |
| Akihabara | Last Local | 4/4, 106 BPM | Electric piano over offbeat bass and a brushed backbeat |
| Akihabara | Vending Machine Blue | 4/4, 94 BPM | A late reed pickup over minor harmony and short keyboard answers |
| Akihabara | Green Signal | 4/4, 112 BPM | A plucked lead against longer chords and a quicker kick pattern |
| Haruna | Mist Above Takane | 4/4, 72 BPM | Widely spaced piano phrases and a slow pad |
| Haruna | Three Stone Steps | 3/4, 78 BPM | Bell over a broken chord, with a low minor cadence |
| Haruna | Pine Shadows | 4/4, 64 BPM | A breathy line, a modal center and quiet piano |

The [mixer](../../apps/client/src/audio/district.rs) leaves 64–120 seconds between pieces in the city and 88–144 on the pass. Distant rail joints cross a traffic bed in town. Wind, leaves and an occasional falling call take over on Haruna. These cues suggest a district. They do not claim the presence of a simulated train or animal. Throttle and slip reduce the music gradually. The vehicle signal keeps priority at every sample.

### Playback and integration

- The 64-bit driving snapshot and `Audio::update` are unchanged. A separate atomic byte selects the background from the validated pilot ID. Akihabara has its own pool. All `haruna-` routes share another, including `haruna-b2-wide` when the route owner adds it. The default world and circuit retain vehicle sound alone.
- Each district has a separate clock in seconds. Resets, switching cars and waiting at rest leave the score running. Sound off and pause send a zero snapshot. After a 10 ms fade the entire mix is silent and the clocks stop. Switching districts in a running mixer fades through ambient sound to avoid overlapping keys.
- [Android's route picker](../../android/DriveActivity.java) closes one drive before starting another. A pair of process-local atomic bookmarks carries performance number and elapsed microseconds across stream recreation, including changes of sample rate. Notes and room tails rebuild under a fade. A cold process picks a starting performance outside the callback. Exact continuity across process death would require settings storage.
- The stereo band uses a fixed pool of 32 notes. At 48 kHz its two preallocated delays use 82,560 bytes plus an 8 KiB sine table and small voice state. No assets are loaded at runtime. The callback takes snapshots, synthesizes, converts samples and stores bookmarks. Code review found no locks, allocations or I/O along that path. Other channel layouts receive a mono fold.
- **Lead handoff.** Keep the current Sound switch global. An independent music level or a fade that spans Android activities needs shared client work. The architecture's driver feedback section should mention the additional area byte and stereo background. Check that the wide selector supplies the proper pilot ID, that a return from the menu continues the same piece, and that the short release still reads on Thor. Preserve car settings and handling for that drive.

### Offline evidence

The same `JH_AUDIO_DIR` command writes `akihabara.wav` and `haruna.wav` with three 20-second excerpts each in table order. The car is silent and the background has 4× inspection gain. `ambience.wav` samples the quiet intervals at 9× gain. `transition.wav` uses the normal game level. An acceleration interrupts idle, followed by a switch to the pass at 9 s, a return at 21 s and mute from 25 to 26.5 s. The continuous switch is a mixer test. Android closes the stream in the picker.

The schedule test checks 120 starting positions per area, with 20 and 60 minute checkpoints. In the reference history in `schedule.txt`, the city had 5 and 13 starts, the pass 4 and 10. Over the full hour the closest starts of the same title were 565 s and 733 s apart respectively. Ambient intervals occupied 1,077 s and 1,059 s. The test also checks that each history visits its three titles and stays within its area.

For full sample rendering without writing hours of PCM, run the following optional check. It includes sample validation and metering in 240-frame blocks.

```sh
JH_AUDIO_LONG=1 cargo --config 'profile.test.package.client.opt-level=2' test --locked -p client --lib audio::previews::offline_budget -- --nocapture
```

On macOS ARM64 at 48 kHz, a minute of full-power RX-8 sliding used 0.75% of playback time without a district, 1.37% in town and 1.27% on Haruna. The one-hour parked renders in each district overlapped other workspace checks. They used 2.37% and 2.51% of playback time, peaked at −20.0 and −21.2 dBFS and had maximum adjacent changes of 0.0284 and 0.0119 of full scale. These wall times are offline measurements. They exclude the platform callback, device scheduling and hardware latency.

The tests cover mute edges, re-entry, retaining the music position across a new output rate and output headroom at 8, 44.1, 48 and 96 kHz. No hard cut was apparent in offline listening. A sudden device teardown can still interrupt a fade. Live device reopening, speaker balance and sustained thermal behavior remain untested.
