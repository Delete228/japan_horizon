use super::*;

#[test]
fn drift_follows_wheel_contact_and_slip() {
    let mut sim = Simulation::default();
    let input = Input::default();
    sim.car.wheels[2].slip = 0.3;
    assert_eq!(Targets::from_vehicle(&sim, input).skid, 0.);
    sim.car.speed = 18.;
    let drift = Targets::from_vehicle(&sim, input);
    assert_eq!(Targets::unpack(drift.pack()).skid, 1.);
    sim.car.wheels[2].load = 0.;
    assert_eq!(Targets::from_vehicle(&sim, input).skid, 0.);
    sim.car.wheels[0].longitudinal_slip = -0.85;
    assert_eq!(Targets::from_vehicle(&sim, input).skid, 1.);
}

#[test]
fn bounded_audio_and_fade_to_silence() {
    for rate in [8000, 44100, 48000, 96000] {
        let mut synth = Synth::new(rate);
        let mut energy = 0.;
        for i in 0..rate {
            let x = synth.next(Targets {
                rpm: 900. + 7600. * i as f32 / rate as f32,
                throttle: 1.,
                skid: 1.,
            });
            assert!(x.abs() < 1.);
            energy += x * x;
        }
        assert!(energy / rate as f32 > 0.001);
        for _ in 0..rate / 10 {
            synth.next(Targets::default());
        }
        assert_eq!(synth.next(Targets::default()), 0.);
    }
}

#[test]
fn listening() {
    // Optional mono, 48 kHz, S16LE clip. The test never opens a device.
    let Some(path) = std::env::var_os("JH_AUDIO_PREVIEW") else {
        return;
    };
    let mut synth = Synth::new(48000);
    let mut pcm = Vec::new();
    for (ms, from, to, throttle, skid) in [
        (800, 900., 900., 0., 0.),
        (2000, 900., 7100., 1., 0.),
        (170, 7100., 4500., 0., 0.),
        (1700, 4500., 6500., 1., 0.),
        (530, 6500., 3950., 0., 0.4),
        (1250, 3950., 6200., 0.75, 0.92),
        (1000, 6200., 4000., 0.2, 0.35),
        (1250, 4000., 1500., 0., 0.),
        (100, 0., 0., 0., 0.),
    ] {
        for i in 0..ms * 48 {
            let rpm = from + (to - from) * i as f32 / (ms * 48) as f32;
            let sample = synth.next(Targets {
                rpm,
                throttle,
                skid,
            });
            pcm.extend_from_slice(&((sample * 32767.) as i16).to_le_bytes());
        }
    }
    std::fs::write(path, pcm).unwrap();
}
