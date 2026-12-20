# SPDX-License-Identifier: GPL-3.0-only
"""Run with python3 -B -m unittest discover -s tools/physics-lab."""
import csv
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pad_suite


def state(t, x, heading=0, beta=0):
    return dict(time_s=t, x=x, steer=0, gas=0, handbrake=0, speed_mps=25,
                heading_rad=math.radians(heading), beta_rad=math.radians(beta),
                rack_rad=math.radians(2 * x), yaw_rate_rad_s=math.radians(10 * x))


class PadSuiteTests(unittest.TestCase):
    def test_raw_steps_ramp_reversal_and_lever_release(self):
        cases = dict(pad_suite.cases())
        for percent in (25, 50, 100):
            for side, sign in (("left", -1), ("right", 1)):
                self.assertEqual(cases[f"step-{percent}-{side}"], [(0, sign * percent / 100, 0, 0, 0)])
        self.assertEqual(cases["reversal"], [(0, 1, 0, 0, 0), (500_000, -1, 0, 0, 0)])
        self.assertEqual(cases["ramp"][9:11], [(90_000, 0.1, 0, 0, 0), (100_000, 0.11, 0, 0, 0)])
        self.assertEqual(cases["power"], [(0, 0.5, 0.525, 0, 0)])
        for name, rt in (("lever-coast", 0), ("lever-power", 0.525)):
            self.assertEqual(cases[name], [(0, 0.5, 0, 0, 1), (300_000, 0, rt, 0, 0)])

    def test_relative_to_first_raw_motion_even_in_dead_zone(self):
        rows = [state(0, 0), state(0.1, 0.05, 15, -3), state(0.3, 0.2),
                state(0.4, 0.5, 27, -7), state(0.7, -1), state(1.1, 0)]
        first, second, last = pad_suite.measure(rows)
        self.assertEqual((first["elapsed_ms"], second["elapsed_ms"], last["elapsed_ms"]), (300, 600, 1000))
        self.assertEqual((first["heading_deg"], first["beta_deg"], first["course_deg"]), (12, -7, 8))
        self.assertEqual((second["rack_deg"], second["yaw_deg_s"], second["speed_kmh"]), (-2, -10, 90))
        with self.assertRaisesRegex(ValueError, "1000 ms"):
            pad_suite.measure(rows[:-1])
        rows[3]["rack_rad"] = "nan"
        with self.assertRaisesRegex(ValueError, "Non-finite"):
            pad_suite.measure(rows)

    def test_all_profiles_and_mirror_check_before_summary(self):
        def replay(cmd, **kwargs):
            binary, car, source, dest, flag, speed, *options = cmd
            self.assertEqual((binary, flag, speed), ("lab", "--speed-mps", "25"))
            self.assertEqual(options, ["--progressive"] if progressive else [])
            with source.open() as f:
                inputs = list(csv.DictReader(f))
            self.assertEqual(inputs[-1]["t_us"], "1000000")
            x = float(inputs[0]["x"])
            if asymmetric and car == "suv":
                x = abs(x)
            with dest.open("x", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(state(0, x)))
                writer.writeheader()
                writer.writerows(state(t, x) for t in (0, 0.3, 0.6, 1))

        with TemporaryDirectory() as tmp, patch("pad_suite.subprocess.run", side_effect=replay):
            out = Path(tmp) / "suite"
            progressive = asymmetric = False
            with pad_suite.run(out, "lab").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 5 * 11 * 3)
            self.assertEqual({r["car"] for r in rows}, set(pad_suite.CARS))
            with self.assertRaises(FileExistsError):
                pad_suite.run(out, "lab")
            progressive = True
            pad_suite.run(Path(tmp) / "progressive", "lab", progressive=True)
            asymmetric = True
            failed = Path(tmp) / "failed"
            with self.assertRaisesRegex(ValueError, "suv step-25-left asymmetric"):
                pad_suite.run(failed, "lab", progressive=True)
            self.assertFalse((failed / "summary.csv").exists())


if __name__ == "__main__":
    unittest.main()
