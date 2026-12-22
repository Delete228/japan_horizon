use serde_json::{Value, json};

fn tool(name: &str, description: &str, properties: Value, required: &[&str]) -> Value {
    json!({"name":name,"description":description,"inputSchema":{
        "type":"object","properties":properties,"required":required,"additionalProperties":false
    }})
}

fn num(min: f32, max: f32) -> Value {
    json!({"type":"number","minimum":min,"maximum":max})
}

pub fn tools(headless: bool) -> Value {
    let limit = if headless { 43200 } else { 2400 };
    let mut drive = json!({"steer":num(-1.,1.),"gas":num(0.,1.),"brake":num(0.,1.),"handbrake":num(0.,1.),
        "ticks":{"type":"integer","minimum":1,"maximum":limit}});
    let live = drive.clone();
    drive["autopilot_mps"] = num(1., 23.);
    let step = tool(
        "simulation_step",
        "Advance N ticks at 120 Hz then pause. Missing axes are zero. autopilot_mps overrides all axes.",
        drive,
        &["ticks"],
    );
    let sequence = tool(
        "simulation_sequence",
        "Run 1-64 segments then pause. Total tick budget equals one step's maximum. Return per-segment state.",
        json!({
            "segments":{"type":"array","minItems":1,"maxItems":64,"items":step["inputSchema"]}
        }),
        &["segments"],
    );
    let mut list = vec![
        step,
        sequence,
        tool(
            "vehicle_travel",
            "Start on a district road. Optional speed in m/s. Claim first in live mode.",
            json!({"road":{"type":"string","enum":simulation::RoadKind::ALL.map(simulation::RoadKind::id)},"speed":num(0.,70.)}),
            &["road"],
        ),
        tool(
            "vehicle_teleport",
            "Start a new run at the given track distance in meters. Optionally set the speed in m/s.",
            json!({"distance":{"type":"number","minimum":0},"speed":num(0.,70.)}),
            &["distance"],
        ),
        tool(
            "vehicle_select",
            "Select a car and stop at the current track distance. Clears tuning and lap progress. Claim first in live mode.",
            json!({"base":{"type":"string","enum":simulation::Base::PLAYABLE.map(simulation::Base::id)}}),
            &["base"],
        ),
        tool(
            "vehicle_tune",
            "Set session-local multipliers or assists. Unspecified settings persist.",
            json!({
                "grip":num(0.5,1.5),"power":num(0.5,1.5),"steer_gain":num(0.5,1.5),
                "abs":{"type":"boolean"},"tcs":{"type":"boolean"},"stability":{"type":"boolean"},
                "smooth_steering":{"type":"boolean"}
            }),
            &[],
        ),
    ];
    let mut add = |name, desc| list.push(tool(name, desc, json!({}), &[]));
    add(
        "vehicle_state",
        "Telemetry in SI units, radians, RPM and laps. Wheel order FL FR RL RR.",
    );
    add(
        "vehicle_reset",
        "Restart from the start line, preserving tune.",
    );
    add(
        "simulation_snapshot",
        "Save one in-memory snapshot including tune, replacing the previous one.",
    );
    add(
        "simulation_restore",
        "Restore the saved simulation and pause.",
    );
    if headless {
        list.push(tool("benchmark","Run a fixed test on a copy with current tuning. No rendering.",json!({
            "test":{"type":"string","enum":["acceleration","braking","lane_change","arc","slide","bridge","lap"]}
        }),&["test"]));
    } else {
        add(
            "agent_claim",
            "Take control of the live game for 15s, masking local driving axes. Mutations renew this lease.",
        );
        add(
            "agent_release",
            "Return control to the player. Cancel inputs, resume at 1x and reset the camera.",
        );
        add(
            "agent_status",
            "Read agent_active and lease_ms without renewing control.",
        );
        add(
            "simulation_pause",
            "Pause physics while continuing to draw.",
        );
        add("simulation_resume", "Resume real-time physics.");
        add(
            "vehicle_release",
            "Clear the agent's driving axes. Use agent_release to return control to the player.",
        );
        add("screenshot", "Capture the next game frame as PNG.");
        list.push(tool(
            "menu_button",
            "Press one pause-menu button after agent_claim. Read vehicle_state on the next frame. Settings revert on agent_release.",
            json!({"button":{"type":"string","enum":["start","back","up","down","left","right","accept"]}}),
            &["button"],
        ));
        list.push(tool(
            "vehicle_control",
            "Resume and override the local driver for N ticks, max 20 seconds of simulation.",
            live,
            &["ticks"],
        ));
        list.push(tool(
            "simulation_speed",
            "Set time scale for live physics.",
            json!({"factor":num(0.1,4.)}),
            &["factor"],
        ));
        let point = json!({"type":"array","items":num(-debug_api::CAMERA_LIMIT_M,debug_api::CAMERA_LIMIT_M),"minItems":3,"maxItems":3});
        list.push(tool("camera_set","0 chase, 1 hood, 2 overhead, 3 far, 4 free (requires eye and target XYZ, Y up), 5 bumper. Orbit yaw_deg positive right, pitch_deg positive down. Optional debug overlay.",json!({
            "mode":{"type":"integer","minimum":0,"maximum":5},"yaw_deg":num(-180.,180.),"pitch_deg":num(-12.,18.),"eye":point,"target":point,"overlay":{"type":"boolean"}
        }),&["mode"]));
    }
    json!({"tools":list})
}
