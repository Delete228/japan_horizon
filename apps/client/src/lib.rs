use model::{Input, Probe, STEP};
use presentation::{Renderer, Stats};
use std::time::Instant;

#[cfg(target_os = "android")]
mod android;
#[cfg(not(target_os = "android"))]
mod desktop;
#[cfg(not(target_os = "android"))]
pub use desktop::run;

#[derive(Default)]
struct Client {
    renderer: Option<Renderer>,
    probe: Probe,
    input: Input,
    previous: Option<Instant>,
    pending: Option<Instant>,
    accumulator: f64,
    samples: u32,
    elapsed: f32,
    stats: Stats,
}
impl Client {
    fn init(&mut self, target: impl Into<wgpu::SurfaceTarget<'static>>, w: u32, h: u32) {
        self.renderer =
            Some(pollster::block_on(Renderer::new(target, w, h)).expect("Graphics initialization"));
        self.suspend();
    }
    fn suspend(&mut self) {
        self.input = Input::default();
        self.previous = None;
        self.pending = None;
        self.accumulator = 0.;
        self.samples = 0;
        self.elapsed = 0.;
        self.stats = Stats::default();
    }
    fn set_input(&mut self, input: Input) {
        if input != self.input {
            self.pending = Some(Instant::now());
            self.input = input;
        }
    }
    fn frame(&mut self) {
        let Some(renderer) = &mut self.renderer else {
            return;
        };
        let now = Instant::now();
        let dt = self
            .previous
            .replace(now)
            .map_or(0., |t| now.duration_since(t).as_secs_f64());
        self.accumulator += dt.min(0.1);
        while self.accumulator >= STEP {
            self.probe.tick(self.input);
            self.accumulator -= STEP;
            if let Some(t) = self.pending.take() {
                self.stats.input_ms = Some(now.duration_since(t).as_secs_f32() * 1000.);
            }
        }
        self.elapsed += dt as f32;
        self.samples += 1;
        if self.elapsed >= 0.5 {
            self.stats.fps = self.samples as f32 / self.elapsed;
            self.stats.frame_ms = 1000. / self.stats.fps;
            self.samples = 0;
            self.elapsed = 0.;
        }
        if !renderer.draw(self.probe, self.input, &self.stats) {
            self.renderer = None;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn suspend_releases_controls_and_preserves_motion() {
        let mut game = Client::default();
        game.set_input(Input {
            gas: 1.,
            steer: -0.7,
            brake: 0.,
        });
        game.probe.tick(game.input);
        let speed = game.probe.speed;
        assert!(speed > 0.);
        game.previous = Some(Instant::now());
        game.accumulator = STEP / 2.;
        game.suspend();
        assert_eq!(game.probe.speed, speed);
        assert_eq!(game.input, Input::default());
        assert!(game.pending.is_none() && game.previous.is_none());
        assert_eq!(game.accumulator, 0.);
    }
}
