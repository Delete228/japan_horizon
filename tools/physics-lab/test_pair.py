# SPDX-License-Identifier: GPL-3.0-only
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pair import align, clip, compare, pair, pulse_timing, replay, rising_edges, summary, write_csv


def game(ms, **kw):
    fields = dict(t_ms=ms, received_ms=ms+10, car_ordinal=1, performance_index=400,
                  drive_type=1, max_rpm=6500, smash_dv_mps=0, yaw_rad=0, steer=0,
                  throttle=0, brake=0, handbrake=0, speed_mps=0, yaw_rate_rad_s=0,
                  vx_mps=0, vz_mps=0)
    return dict(fields, **kw)


def pad(ms):
    return dict(t_us=(ms+10)*1000, win_us=ms*1000, x=ms/1000, rt=0, lt=0, a=0)


def tick(i):
    return dict(time_s=i/120, x=0, rt=0, lt=0, a=0, steer=0, gas=0, brake=0,
                handbrake=0, rack_rad=0, speed_mps=0, yaw_rate_rad_s=0, beta_rad=0,
                heading_rad=0)


class PairTests(unittest.TestCase):
    def test_replay_selects_and_records_stick_response(self):
        def simulate(cmd, **kwargs):
            write_csv(cmd[3], [tick(i) for i in range(5)])

        with TemporaryDirectory() as tmp, patch("pair.subprocess.run", side_effect=simulate) as run:
            for name, options in (("linear", {}), ("progressive", {"progressive": True})):
                samples, selected, meta = pair([pad(i) for i in range(0, 41, 5)],
                                               [game(i) for i in (0, 20, 40)])
                out = Path(tmp) / name
                replay(samples, selected, meta, "rally", out, "lab", grade=0.01, gravel=True, **options)
                flags = ["--speed-mps", 0, "--grade", "0.01", "--gravel"]
                if name == "progressive":
                    flags.append("--progressive")
                self.assertEqual(run.call_args.args[0][4:], flags)
                report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
                self.assertEqual(report["stick_response"], name)

    def test_late_and_duplicate_packets_do_not_delay_the_signal(self):
        packets = [game(0), game(40, received_ms=75), game(20, received_ms=77),
                   game(40, received_ms=81, steer=3), game(60, received_ms=85)]
        times, frames, quality = align(packets, "t_ms", "received_ms", 1000)
        self.assertEqual(times, [10000, 30000, 50000, 70000])
        self.assertEqual(frames[2]["steer"], 3)
        self.assertEqual(quality["duplicates"], 1)
        self.assertEqual(quality["max_gap_us"], 20000)
        with self.assertRaisesRegex(ValueError, "reset"):
            align([game(10), game(300), game(20)], "t_ms", "received_ms", 1000)

    def test_boundary_sample_never_uses_future_input(self):
        rows = [pad(i) for i in (0, 10, 20)]
        result = clip([0, 10000, 20000], rows, 8000, 18000)
        self.assertEqual([(r["t_us"], r["x"]) for r in result],
                         [(0, 0), (2000, 0.01), (10000, 0.01)])
        self.assertEqual(rows[0]["t_us"], 10000)

    def test_crop_and_vehicle_checks(self):
        pads = [pad(i) for i in range(0, 105, 5)]
        frames = [game(i) for i in range(0, 120, 20)]
        frames[0]["performance_index"] += 1
        with self.assertRaisesRegex(ValueError, "Car or tune"):
            pair(pads, frames)
        samples, selected, meta = pair(pads, frames, 25, 70)
        self.assertEqual(meta["start_us"], 30000)
        self.assertEqual([t for t, _ in selected], [0, 20000, 40000])
        self.assertEqual((samples[0]["x"], samples[-1]["x"]), (0.02, 0.06))
        with self.assertRaisesRegex(ValueError, "exceeds"):
            pair(pads, frames, 25, 125)
        with self.assertRaisesRegex(ValueError, "overlap"):
            pair(pads, frames, 60, 70)

    def test_short_window_inside_long_gap_is_invalid(self):
        with self.assertRaisesRegex(ValueError, "gap"):
            pair([pad(0), pad(5), pad(200)], [game(100), game(120), game(140)])
        with self.assertRaisesRegex(ValueError, "gap"):
            pair([pad(i) for i in range(0, 401, 5)], [game(0), game(20), game(400)])

    def test_idle_is_not_evidence_of_matching_controls(self):
        result = summary(compare([(0, game(0))], [tick(0)]))
        self.assertIsNone(result["steer"]["active_mae"])
        self.assertIsNone(result["course_mae_deg"])

    def test_pulse_timing_preserves_uncertainty_and_rejects_ambiguous_pairs(self):
        rows = [dict(tick(i), steer=s) for i, s in enumerate((1, 0, -0.8, -0.4, -0.7, 0.5))]
        edges = rising_edges(rows, "time_s")
        self.assertEqual(edges["left"], [(1/120, 2/120)])
        self.assertEqual(edges["right"], [(4/120, 5/120)])
        ref = dict(edges, left=[(0.030, 0.050)], right=[(0.04, 0.05), (0.08, 0.1)])
        results = pulse_timing(edges, ref)
        crossing = results["left"]["matches"][0]
        self.assertAlmostEqual(crossing["min_ms"], 30-2000/120)
        self.assertAlmostEqual(crossing["max_ms"], 50-1000/120)
        self.assertFalse(results["right"]["matches"])
        self.assertFalse(pulse_timing(ref, edges)["right"]["matches"])

    def test_sample_at_or_before_frame_and_yaw_wrap(self):
        frames = [(0, game(0, yaw_rad=math.pi-0.1)),
                  (16000, game(16, yaw_rad=-math.pi+0.1, steer=127, speed_mps=20, vz_mps=20))]
        ticks = [tick(0), dict(tick(1), steer=0.75, speed_mps=20, heading_rad=0.2), tick(2)]
        rows = compare(frames, iter(ticks))
        self.assertEqual(rows[1]["time_s"], 1/120)
        self.assertAlmostEqual(rows[1]["ref_heading_rad"], 0.2)
        self.assertAlmostEqual(summary(rows)["course_mae_deg"], 0)
        self.assertAlmostEqual(summary(rows)["steer"]["active_mae"], 0.25)
        with self.assertRaisesRegex(ValueError, "Short"):
            compare(frames, ticks[:1])
        with self.assertRaisesRegex(ValueError, "range"):
            compare([(0, game(0, steer=-128))], ticks)
