# SPDX-License-Identifier: GPL-3.0-only
"""Run with python3 -B -m unittest discover -s tools/physics-lab."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

import suite


class SuiteTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.manifest = folder / "cases.json"
        self.out = folder / "report"
        self.log = folder / "private drive.csv"
        self.log.touch()
        self.case = dict(name="launch", file=self.log.name, car="b600", start_ms=500, end_ms=5500,
                         segment=2, ordinal=17, pi=600)
        self.report = dict(car="b600", surface="asphalt", duration_s=5, ordinal=17, pi=600,
                           reference=dict(launch_to_100_s=3.75, peak_kmh=126.0),
                           local=dict(launch_to_100_s=None, peak_kmh=98.0),
                           errors=dict(speed_rmse_kmh=5, yaw_rate_rmse_deg_s=1, path_rmse_m=1.25),
                           path_source="recorded", warnings=["<warning>"])

    def replay(self, cmd, **kwargs):
        dest = cmd[cmd.index("--out") + 1]
        dest.mkdir()
        report = dict(self.report, surface="gravel" if "--gravel" in cmd else "asphalt")
        if "--grade" in cmd:
            report["grade"] = float(cmd[cmd.index("--grade") + 1])
        (dest / "summary.json").write_text(json.dumps(report), encoding="utf-8")

    def generate(self, cases):
        self.manifest.write_text(json.dumps(cases), encoding="utf-8")
        return suite.run(self.manifest, self.out, "lab")

    @patch("suite.plot.render")
    def test_links_units_and_cli(self, render):
        second = dict(name="turn-2", file=self.log.name, car="b600", start_ms=0, end_ms=5000, surface="gravel", grade=-0.008)
        with patch("suite.subprocess.run", side_effect=self.replay) as run:
            index = self.generate([self.case, second])
            with self.assertRaises(FileExistsError):
                self.generate([self.case])
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[0],
                         ["lab", "replay", self.log, "--out", self.out / "launch", "--car", "b600",
                          "--start-ms", "500", "--end-ms", "5500", "--segment", "2"])
        self.assertNotIn("--segment", run.call_args_list[1].args[0])
        self.assertIn("--gravel", run.call_args_list[1].args[0])
        self.assertEqual(run.call_args_list[1].args[0][-2:], ["--grade", "-0.008"])
        self.assertEqual(render.call_args_list, [call(self.out / "launch"), call(self.out / "turn-2")])
        page = index.read_text(encoding="utf-8")
        self.assertIn('href="launch/comparison.html"', page)
        self.assertIn('href="turn-2/comparison.html"', page)
        self.assertIn("3.75</strong> / <b>—", page)
        self.assertIn("126.0</strong> / <b>98.0", page)
        self.assertIn("1.25", page)
        self.assertIn("Recorded positions", page)
        self.assertIn("Grade -0.800%", page)
        self.assertIn("b600 · gravel", page)
        self.assertIn("b600 · asphalt", page)
        self.assertIn("ID 17 · PI 600", page)
        self.assertIn("&lt;warning&gt;", page)
        self.assertNotIn(self.log.name, page)

    def test_validate_before_output(self):
        for delta in ({"name": "../unsafe"}, {"name": "LAUNCH"}, {"file": str(self.log)},
                      {"surface": "unknown"}, {"surface": 1}, {"start_ms": True}, {"segment": 0},
                      {"grade": True}, {"grade": 0.31}, {"grade": float("nan")}, {"end_ms": 500}, {"typo": 1}):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                self.generate([self.case, {**self.case, "name": "other", **delta}])
            self.assertFalse(self.out.exists())

    @patch("suite.plot.render")
    def test_mismatched_identity_stops_before_plot_and_index(self, render):
        for key in ("ordinal", "pi"):
            self.out = self.manifest.parent / key
            self.report[key] = None
            with patch("suite.subprocess.run", side_effect=self.replay), self.assertRaisesRegex(ValueError, key):
                self.generate([self.case])
            self.report[key] = self.case[key]
            self.assertFalse((self.out / "index.html").exists())
        render.assert_not_called()

    def test_failed_replay_has_no_index(self):
        with patch("suite.subprocess.run", side_effect=subprocess.CalledProcessError(1, "lab")):
            with self.assertRaisesRegex(ValueError, "launch"):
                self.generate([self.case])
        self.assertFalse((self.out / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
