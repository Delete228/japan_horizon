//! Wall-clock deadlines for the platform event loops. Physics owns its own clock.
use std::time::{Duration, Instant};

#[derive(Default)]
pub(super) struct FramePacer {
    limit: u16,
    next: Option<Instant>,
}

impl FramePacer {
    pub fn deadline(&self, limit: u16) -> Option<Instant> {
        if limit == self.limit { self.next } else { None }
    }

    pub fn finish(&mut self, started: Instant, limit: u16, skipped: bool) {
        // Keep the phase when a timer wakes a little late. After missing a
        // whole frame, start fresh instead of queueing catch-up draws.
        let period = match limit {
            0 => Duration::ZERO,
            fps => Duration::from_secs_f64(1. / f64::from(fps)),
        };
        self.next = if skipped {
            Some(started + period.max(Duration::from_millis(16)))
        } else if limit == 0 {
            None
        } else {
            let due = self.deadline(limit).unwrap_or(started) + period;
            Some(if due > started { due } else { started + period })
        };
        self.limit = limit;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn late_wakes_do_not_accumulate_or_trigger_catch_up_frames() {
        let mut pacer = FramePacer::default();
        let start = Instant::now();
        let period = Duration::from_secs_f64(1. / 120.);
        for i in 0..120 {
            let now = start + period * i;
            let late = if i == 0 { 0 } else { 1 };
            pacer.finish(now + Duration::from_millis(late), 120, false);
            assert_eq!(pacer.deadline(120), Some(now + period));
        }
        let stall = start + Duration::from_secs(3);
        pacer.finish(stall, 120, false);
        assert_eq!(pacer.deadline(120), Some(stall + period));
    }

    #[test]
    fn changing_the_limit_takes_effect_immediately_and_auto_only_waits_on_skips() {
        let mut pacer = FramePacer::default();
        let start = Instant::now();
        pacer.finish(start, 30, false);
        assert!(pacer.deadline(30).unwrap() > start);
        assert_eq!(pacer.deadline(120), None);
        assert_eq!(pacer.deadline(0), None);
        pacer.finish(start, 0, true);
        let retry = pacer.deadline(0).unwrap();
        assert!(retry > start);
        pacer.finish(retry, 0, false);
        assert_eq!(pacer.deadline(0), None);
    }
}
