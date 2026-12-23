# Driving sound

The client synthesizes all sound locally. No third-party audio, stems, voice clips or recording data enter the build. The [handling study](RESEARCH.md#selected-handling-references) describes particular tunes. The [chassis notes](CHASSIS.md) describe the new bodies. The listening choices below do not establish the engines installed in the reference tunes.

## Evidence and listening notes

I checked the linked videos through publisher descriptions or YouTube title and author metadata, including all six suggested comparisons. I could not hear the YouTube tracks here. The two audio previews explicitly marked **heard** below were available separately. All judgments about our own takes come from offline playback and measurements. None establishes speaker balance on a handheld.

| Profile | Recording and evidence | Choice for this drive |
| --- | --- | --- |
| B600 Trueno AE86 | [Toyota](https://global.toyota/en/newsroom/toyota/36254910.html) identifies the original 1.6 L 4A-GEU. [ITB 16V drive](https://www.youtube.com/watch?v=rFh3CXhDGcw) and [modified exhaust on track](https://www.youtube.com/watch?v=hcPZxyZRxl0) are donor comparisons. **Heard** the [4A-GE exhaust start](https://freesound.org/people/qopsinonstudios/sounds/509628/), a brief catch followed by low pulses with a much finer rattle. Exact car unknown. | Retain the earlier modified flat-four interpretation for the AWD tune, with a [boxer layout reference](https://global.toyota/en/newsroom/toyota/36247827.html). The suggested 2.7 L swap and headers remain unverified. Keep the alternating emphasis and add intake bite when the throttle opens. |
| Drift RX-8 | Kyle Mohan Racing's [Road Atlanta run](https://www.youtube.com/watch?v=0M43KABigms), [dyno](https://www.youtube.com/watch?v=hEjBky9xdUw) and [higher range sweep](https://www.youtube.com/watch?v=KO4qYgN_phs). [Formula DRIFT](https://news.formulad.com/2015/behind-the-scenes/horsepower-wars-the-engine-bays-of-formula-drift-2015-by-larry-chen/) identifies a ported turbo 20B in 2015. | Use the competition three-rotor. The 2009 body year alone cannot specify the engine. Give idle a pronounced irregular beat, then smooth the three pulses per shaft turn under boost. |
| Supercar FXX-K Evo | [Mixed K and Evo onboard, start and acceleration](https://www.youtube.com/watch?v=43Vj9Gr7Wzg), [eight Evos at Monza](https://www.youtube.com/watch?v=V9fIusvK9oI), [Ferrari specifications, page 9](https://cdn.ferrari.com/cms/network/media/pdf/XXPROGRAMME_F1CLIENTI_Brochure_Ferrari.pdf#page=9). | Model the combustion side of the hybrid 6.262 L V12. Keep three pulses per bank per turn audible above six combined pulses. At 9,000 RPM those are 450 and 900 Hz. Roll back the 1,800 Hz harmonic and give this car the shortest cut. |
| Rally Focus RS WRC 2001 | [McRae at Sanremo](https://www.youtube.com/watch?v=6Ct8AHPgHI8) includes a puncture. Exclude that tire reference. Compare [Finland onboard](https://www.youtube.com/watch?v=B-l9FDqc1Vw) and [entry 4](https://www.juwra.com/finland_2001_entries.html). The [period specification](https://au.motorsport.com/rally/news/ford-galp-energia-racing-s-focus-wrc-technical-features/1951076/) describes another team's turbo two-liter four. **Heard** a [different rally car cornering](https://freesound.org/people/Debsound/sounds/120838/), with abrupt changes in rasp between short applications of power. | Use a harder edge under load and a short pressure release on lift. No assumption about the exact anti-lag map. |
| SUV Pajero IV | [Long GR start](https://www.youtube.com/watch?v=re6Lec6seto), [2010 driving POV](https://www.youtube.com/watch?v=f6W_I_N56ck), [V98W catalog](https://gazoo.com/catalog/maker/MITSUBISHI/PAJERO/200610/10121200/) and [road impressions](https://www.b-otaku.com/level3/ShortImp4/Pajero-main-2.htm). | Follow the long fourth-generation body with a 3.2 L common-rail 4M41 turbodiesel sound. The older 1995 2.8 L reference remains relevant to handling. Emphasize low exhaust, idle clatter and slower spool. Keep the game's RPM and shifts. |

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
