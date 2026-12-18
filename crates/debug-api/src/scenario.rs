//! Repeatable comparisons on a copy of the same car and course.
use crate::{Input, Result, Simulation, Value, json, summary};
use model::STEP;

pub fn bench(base: &Simulation, args: &Value) -> Result<Value> {
    let mut sim = base.clone();
    let kind = args["test"].as_str().ok_or("Missing test name")?;
    let hundred = 100. / 3.6;
    // The second straight is level. Use the first arc as a constant-radius test.
    let (start, speed, limit) = match kind {
        "acceleration" => (660., 0., 1200),
        "braking" => (680., hundred, 1200),
        "lane_change" => (680., 18., 540),
        "arc" => (280., 18., 1800),
        "slide" => (sim.track.skidpad_distance() - 12., 17., 196),
        "bridge" => (0., 18., 1650),
        "lap" => (0., 0., 18000),
        _ => return Err("Unknown benchmark"),
    };
    sim.teleport(start, speed);
    let mut path = 0.;
    let mut peak_side: f32 = 0.;
    let mut peak_roll: f32 = 0.;
    let mut peak_load: f32 = 0.;
    let mut completed = false;
    for i in 0..limit {
        let auto = sim.autopilot(18.);
        let input = match kind {
            "acceleration" => Input {
                gas: 1.,
                ..Default::default()
            },
            "braking" => Input {
                brake: 1.,
                ..Default::default()
            },
            "lane_change" if i < 144 => Input {
                steer: 0.32 * (std::f32::consts::TAU * i as f32 / 144.).sin(),
                ..auto
            },
            "slide" if i < 46 => Input {
                gas: 0.,
                steer: 0.45,
                handbrake: 1.,
                brake: 0.,
            },
            "slide" => Input {
                steer: (sim.car.side_speed * 0.13 - sim.car.yaw_rate * 0.5).clamp(-1., 1.),
                ..Default::default()
            },
            _ => auto,
        };
        let c = sim.car;
        sim.tick(input);
        let car = &sim.car;
        path += (car.x - c.x).hypot(car.z - c.z);
        peak_side = peak_side.max(car.side_speed.abs());
        peak_roll = peak_roll.max(car.roll.abs());
        for w in car.wheels {
            peak_load = peak_load.max(w.load)
        }
        completed = match kind {
            "acceleration" => car.speed >= hundred,
            "braking" => car.speed.abs() <= 0.05,
            "lap" => sim.laps >= 1,
            _ => i + 1 == limit,
        };
        if completed {
            break;
        }
    }
    Ok(
        json!({"test":kind,"completed":completed,"seconds":sim.ticks as f64*STEP,
        "path_m":path,"peak_abs_side_mps":peak_side,"peak_abs_roll_rad":peak_roll,
        "peak_wheel_load_n":peak_load,"end":summary(&sim)}),
    )
}
