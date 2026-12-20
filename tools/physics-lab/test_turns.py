# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic trajectory checks for the offline steering detector."""
import math
import unittest

import turns


def maneuver(sign=1):
    """Travel forward at 72 km/h, crossing the heading wrap after steering."""
    for time in range(0, 1441, 80):
        dt = max(0, time - 320) / 1000
        heading = math.radians(sign * (179 + 10 * dt))
        beta = math.radians(sign * (1 - 5 * dt))
        values = dict(
            t_ms=time, received_ms=time, car_ordinal=1, performance_index=500,
            drive_type=2, max_rpm=8000, speed_mps=20, gear=2,
            position_x_m=0, position_y_m=0, position_z_m=-time / 50,
            vx_mps=20 * math.sin(beta), vz_mps=20 * math.cos(beta),
            yaw_rad=math.remainder(heading, math.tau), yaw_rate_rad_s=math.radians(sign * dt * 20),
            steer=sign * 64 if 320 <= time < 1040 else 0, throttle=255 if time < 640 else 0,
            brake=0, handbrake=0, smash_dv_mps=0,
        )
        yield {k: str(v) for k, v in values.items()}


class TurnTests(unittest.TestCase):
    def test_signed_interpolation_uses_course_change_over_heading_wrap(self):
        for sign, side in [(-1, "left"), (1, "right")]:
            turn, = turns.detect(maneuver(sign))
            self.assertEqual((turn["side"], turn["t_ms"], turn["held_ms"]), (side, 320, 720))
            self.assertEqual(turn["entry_kmh"], 72)
            self.assertAlmostEqual(turn["mean_gas"], 0.32)
            self.assertAlmostEqual(turn["peak_steer"], 64 / 127)
            self.assertAlmostEqual(turn["mean_steer"], 0.72 * 64 / 127)
            self.assertFalse(turn["handbrake"])
            self.assertAlmostEqual(turn["yaw_300_deg_s"], sign * 6)
            self.assertAlmostEqual(turn["beta_600_deg"], sign * -2)
            self.assertAlmostEqual(turn["course_600_deg"], sign * 3)
            self.assertAlmostEqual(turn["course_1000_deg"], sign * 5)

    def test_reordered_samples_and_last_duplicate_preserve_the_event(self):
        rows = list(maneuver())
        rows[7], rows[8] = rows[8], rows[7]
        rows[7]["received_ms"], rows[8]["received_ms"] = "560", "640"
        rows.insert(6, dict(rows[6], steer="-127"))
        self.assertEqual(list(turns.detect(rows)), list(turns.detect(maneuver())))

    def test_incomplete_or_contaminated_turns_are_skipped(self):
        for change in [
            {"t_ms": "0"}, {"position_y_m": "70"}, {"received_ms": "2000"},
            {"car_ordinal": "2"}, {"performance_index": "600"}, {"drive_type": "1"},
            {"max_rpm": "7200"}, {"smash_dv_mps": "2"}, {"gear": "0"},
            {"vz_mps": "1.8"}, {"vz_mps": "-12"}, {"steer": "-127"}, {"speed_mps": "0"},
        ]:
            with self.subTest(change=change):
                rows = list(maneuver())
                rows[8].update(change)
                self.assertEqual(list(turns.detect(rows)), [])
        rows = list(maneuver())
        for cut in [rows[2:], rows[:-2], rows[:6] + rows[7:]]:
            self.assertEqual(list(turns.detect(cut)), [])

    def test_segment_number_disambiguates_repeated_timestamps(self):
        rows = list(maneuver()) + list(maneuver(-1))
        first, second = turns.detect(rows)
        self.assertEqual(first["t_ms"], second["t_ms"])
        self.assertEqual((first["segment"], second["segment"]), (1, 2))
        self.assertEqual((first["side"], second["side"]), ("right", "left"))

    def test_early_twitch_cannot_hide_a_later_clean_entry(self):
        rows = list(maneuver())
        rows[4]["steer"] = "0"
        prefix = [dict(r) for r in rows[:5]]
        prefix[4]["steer"] = "-10"
        for r in rows:
            r["t_ms"] = r["received_ms"] = str(int(r["t_ms"]) + 400)
            r["position_z_m"] = str(float(r["position_z_m"]) - 8)
        turn, = turns.detect(prefix + rows)
        self.assertEqual((turn["side"], turn["t_ms"]), ("right", 800))

    def test_straight_approach_and_sustained_command_are_required(self):
        for change in [{"vx_mps": "3"}, {"yaw_rate_rad_s": "0.2"}, {"handbrake": "255"}]:
            rows = list(maneuver())
            rows[2].update(change)
            self.assertEqual(list(turns.detect(rows)), [])
        rows = list(maneuver())
        for row in rows[5:]:
            row["steer"] = "0"
        self.assertEqual(list(turns.detect(rows)), [])

    def test_pedal_flags_distinguish_braking_and_lever_use(self):
        rows = list(maneuver())
        rows[6].update(handbrake="255", brake="128")
        turn, = turns.detect(rows)
        self.assertTrue(turn["handbrake"])
        self.assertAlmostEqual(turn["peak_brake"], 128 / 255)

    def test_invalid_observation_does_not_make_a_false_turn(self):
        for change in [{"yaw_rad": "nan"}, {"steer": "-128"}, {"brake": "256"}]:
            rows = list(maneuver())
            rows[9].update(change)
            with self.assertRaises(ValueError):
                list(turns.detect(rows))
