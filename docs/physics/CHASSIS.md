# Five cars on the same road

The Kanto pilot uses the five original handling profiles with new geometry. Keep the tuned masses for this comparison. A heavier or lighter car also changes acceleration, tire load, spring deflection and impact response. Changing mass in the same experiment would make the effects of wheel placement harder to identify.

## Can we recover the weights of the reference tunes?

The [recording format](../../tools/drive-log/src/main.rs#L17-L24) includes driver commands, motion and engine data. It has no mass column. The [research log](RESEARCH.md#selected-handling-references) identifies the cars compared in Forza Horizon 6. It does not establish a matching garage weight for any of the five tunes. Manual transcription is possible. Neither a performance class nor a match in acceleration establishes mass.

| Profile | Game mass | What we can verify |
|---|---:|---|
| B600 AWD | 1,073 kg | [Toyota's three-door GT Apex](https://www.toyota.co.jp/jpn/company/history/75years/vehicle_lineage/car/id60009032/index.html) and the [1983 5MT catalog](https://response.jp/assistance/catalog/model/TO/S083/F001/M001/G001/) give 940 kg for the stock rear-drive car. The game car is 133 kg heavier and has AWD. The contribution of any conversion is unknown. |
| Supercar | 1,050 kg | No confirmed mass for the reference tune. The 1,050 figure in [Ferrari's programme, page 9](https://cdn.ferrari.com/cms/network/media/pdf/XXPROGRAMME_F1CLIENTI_Brochure_Ferrari.pdf#page=9) is engine and motor output in CV. |
| SUV | 2,050 kg | The handling study used an older modified Pajero. The new body is based on a five-door Pajero IV. The [2018 long Super Exceed](https://gazoo.com/catalog/maker/MITSUBISHI/PAJERO/200610/10121200/) weighs 2,290 kg, 240 kg more than the game profile. Other trims vary. |
| Rally AWD | 1,270 kg | The [2001 Focus RS WRC](https://www.juwra.com/ford_focus_wrc01.html) is listed at 1,230 kg. The [period FIA rules](https://historicdb.fia.com/sites/default/files/regulations/1440586352/appendix_j_2001_low.pdf#page=20) define a competition minimum. A 40 kg difference tells us little about a particular race setup. |
| Drift RWD | 1,080 kg | [PASMAG's RX-8 feature](https://pasmag.com/features/vehicle-features/magic-trix-kyle-mohan-2009-mazda-rx8) reports 2,580 lb (about 1,170 kg) with driver for a two-rotor build. Our three-rotor reference and the weight convention differ. |

The B600 figure appears in `b970df1`. The SUV has used 2,050 kg since `5fd10f4`. Between `5fd10f4`, `5f3eb27` and `0ba49bd`, the Supercar moved from 1,320 to 1,180 to 1,050 kg. Drift moved from 1,190 to 1,080 kg. The 1,270 kg Rally profile appears in `0ba49bd`. These commits establish the history of the [settings](../../crates/simulation/src/presets.rs). To revisit a mass, first match the model, class, upgrades and displayed weight of the specific saved tune. Compare one change at a time on the same launch, braking zone and hairpin.

## Geometry in the integrated build

Distances are in millimeters. Nose and tail run from the vertical projection of the center of mass to each bumper. The contact rectangle includes the lower flares and static tire envelopes. Mirrors and wing tips are cosmetic. The clearances below assume a centered car on a straight 3,500 mm lane measured between line centers.

| Profile | Length × contact width | Nose / tail | Wheelbase | Tire section front / rear | Space per side |
|---|---:|---:|---:|---:|---:|
| B600 | 4,205 × 1,625 | 1,963 / 2,242 | 2,400 | 185 / 185 | 937.5 |
| Supercar | 4,896 × 2,051 | 2,650 / 2,246 | 2,665 | 285 / 345 | 724.5 |
| SUV | 4,900 × 1,875 | 2,155 / 2,745 | 2,780 | 265 / 265 | 812.5 |
| Rally | 4,152 × 1,770 | 2,092 / 2,060 | 2,615 | 205 / 205 | 865 |
| Drift | 4,470 × 1,936 | 2,265 / 2,205 | 2,700 | 235 / 265 | 782 |

- **B600.** Use the AE86 outline, [835 and 970 mm overhangs](https://historicdb.fia.com/sites/default/files/car_attachment/1601061601/homologation_form_number_5275_group_a.pdf#page=2) and 185/70 R13 tires. The 53% front load is a game setting.
- **Supercar.** Use the [Evo wheelbase and tire sizes](https://www.ultimatecarpage.com/spec/6956/Ferrari-FXX-K-Evo.html) with an [earlier FXX K body envelope](https://www.em.autocar.co.uk/car-news/new-cars/2015-ferrari-laferrari-fxx-k-engine-price-and-video). Tracks and overhangs are estimates. Retain the game's 44% front load, AWD and power delivery.
- **SUV.** Use the long V98W outline and 265/60 R18 tires. The [service dimensions](https://mmc-manuals.ru/manuals/pajero_iv/online/Service_Manual/2017/00/html/M100100090997500ENG.HTM) give 765 and 1,355 mm overhangs.
- **Rally.** Use [Focus RS WRC 01 dimensions](https://groups.google.com/g/rec.autos.sport.info/c/m7VCUNt8_6E) and 1,550 mm tracks. The 650 mm diameter approximates a [gravel tire](https://press.pirelli.com/rally-finland/).
- **Drift.** Use the [RX-8 donor wheelbase and tracks](https://news.mazdausa.com/download/2009-RX-8-Spec.pdf#page=9), staggered tires from the featured build and custom wide flares. The body width is an art choice.

## What follows the dimensions

The [simulation](../../crates/simulation/src/vehicle.rs) places both axles from wheelbase and static weight distribution. Each axle uses its own track, tire width and radius. Spring compression at rest equals the static wheel load divided by the spring rate. Pitch, roll and vertical travel use deflection from that position. Springs, dampers, center of mass height, power and grip remain tuned values. The tires still share a local ground plane.

Wheel inertia scales with radius squared. Final drive scales with rear rolling radius to keep the relationship between road speed and engine speed. The B600 has a corresponding brake torque correction. Drift steering compensates for its longer wheelbase. Yaw inertia follows the squared wheelbase ratio on four cars. Rally keeps the tested 1,750 kg·m². These estimates preserve familiar behavior within the [driving tests](../HANDLING.md). They cannot guarantee identical handling.

## Reproduce

Run from the checkout root. The final command requires a graphics adapter and writes local PNGs in `output/vehicle-frames`. In the overhead view, red marks the contact rectangle and cyan marks the hub centers. Use the [hub coordinates](../../ART_GUIDE.md#models-from-blender-and-other-editors) for custom shells.

```sh
cargo test --locked -p simulation profiles -- --nocapture
cargo test --locked -p simulation --test kanto -- --nocapture
cargo test --locked -p presentation mesh::vehicles::tests -- --nocapture
cargo test --locked -p presentation --features debug-api vehicle_frames -- --ignored
```

The [clearance checks](../../crates/presentation/src/mesh/vehicles/tests.rs) compare the five stock meshes with simulated bounds, wheel sweeps and peak suspension compression during braking, cornering, combined input and acceleration. They sample selected poses. They do not certify arbitrary upgrades, imported GLBs or every impact. Repeat the station approach and the second Haruna turn with the same camera before drawing conclusions about lane width.
