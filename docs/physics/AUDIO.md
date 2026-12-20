# Engine and tire sound

Japan Horizon generates each voice from the current drive. The [engine](../../apps/client/src/audio/engine.rs) uses a continuous shaft phase, combustion pulses, filtered turbulence and resonances. There are no recordings in the synthesizer. The references below guide the firing rhythm. The balance of exhaust, intake and mechanical noise is an artistic choice for a driving camera.

## Five engine voices

The [handling references](RESEARCH.md#selected-handling-references) include modified cars. Published specifications describe real vehicles. The selected builds can differ, and their control logs do not establish exhaust geometry or sound levels.

| Profile | Evidence and limits | Listening target |
| --- | --- | --- |
| B600 | The [AE86](https://global.toyota/en/newsroom/toyota/36254910.html) originally used a 1.6 L 4A-GEU. The selected tune points to an enlarged 2.7 L flat-four swap. A [2.4 L boxer](https://global.toyota/en/newsroom/toyota/36247827.html) is a useful layout reference. The donor and induction hardware remain uncertain. | A rounded paired exhaust beat with a low shaft component. The higher harmonics open up under power. |
| Supercar | [Ferrari’s FXX-K Evo specifications, page 9](https://cdn.ferrari.com/cms/network/media/pdf/XXPROGRAMME_F1CLIENTI_Brochure_Ferrari.pdf#page=9) list a 6.262 L V12 and an electric motor. The candidate build retains V12 displacement. We model the combustion sound alone. | The two banks give a rising, smooth note. At high RPM the lower bank rhythm comes forward and the sharper combined pulses recede. |
| SUV | [Mitsubishi’s engine history](https://www.mitsubishi-motors.com/en/company/history/company/index.html) and the [Pajero catalog](https://gazoo.com/catalog/maker/MITSUBISHI/PAJERO/199101/) identify the 2.8 L 4M40 inline-four turbodiesel. The selected build is consistent with this family. | A low exhaust resonance and bursts of mechanical clatter strongest at idle. Airflow builds gradually under load. |
| Rally AWD | The [2001 Focus WRC specification](https://au.motorsport.com/rally/news/ford-galp-energia-racing-s-focus-wrc-technical-features/1951076/) gives a turbocharged two-liter gasoline four. This agrees with the selected competition car. | A sharper firing edge than the SUV, with a stronger rush of air when the driver lifts or shifts. |
| Drift RWD | [Kyle Mohan Racing identifies the #99 RX-8](https://news.formulad.com/2020/fd-news/kyle-mohan-racing-debuts-2020-fd-livery-celebrating-sustainablility/). [Formula DRIFT documents a turbo 20B three-rotor build](https://news.formulad.com/2015/behind-the-scenes/horsepower-wars-the-engine-bays-of-formula-drift-2015-by-larry-chen/) in a later race season than the car’s model year. The selected competition build also points to three rotors. | An uneven idle settles into a faster, brighter pulse on throttle. The engine remains audible under sustained tire slip. |

## How the layers interact

An engine order is a multiple of shaft speed in revolutions per second. A four-stroke four-cylinder fires twice per turn. The V12 fires six times, three times in each bank. A rotary fires once per rotor per turn of the eccentric shaft, following [Mazda’s explanation of rotary operation](https://filecache.mediaroom.com/mr5mr_mazdaca/210703/download/Mazda_Rotary%20Press_Information%202017.pdf#page=4). At 9,000 RPM the V12 therefore has a 450 Hz bank rhythm and 900 Hz combined firing frequency. Reducing the energy at 1,800 Hz softens the whine while preserving both rhythms.

Throttle and tractive load control brightness and level. Each gear change briefly cuts or raises the demand. On turbo voices a slower airflow envelope produces a short rush as the throttle closes. This envelope affects audio only. The oscillator fades higher harmonics as they approach the output’s Nyquist frequency.

The [tire layer](../../apps/client/src/audio/synth.rs) has its own noise source. Loaded wheels can scrub, slide sideways, lock or spin, and loose ground changes the texture. Both layers share the final level trim and soft limiter. The [audio callback](../../apps/client/src/audio.rs) consumes one atomic snapshot per buffer and performs no file reads or allocations.

## Compare revisions

Run `cargo test --locked -p client --lib audio::`. The tests check firing frequencies, the balance between bank and combined exhaust at high RPM, peak levels, gear changes, tire response and fade to silence. The [offline previews](../DEBUG.md) include a five-car sweep and a separate skidpad drive.

Each voice in the sweep lasts 8.8 seconds. Compare the last part of the first acceleration, from 2.10 to 2.78 seconds within each clip, with zero tire slip. Check low orders and the 1.5–2 kHz band separately. Listen again at matched loudness to distinguish a change of tone from a change of level. Use the skidpad drive to check the balance during a slide. A synthetic sweep cannot predict speaker response on a handheld.
