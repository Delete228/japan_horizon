# SPDX-License-Identifier: GPL-3.0-only
"""Run with python3 -B -m unittest discover -s tools/physics-lab."""
import csv
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

import plot


class PlotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.output = self.folder / "comparison.html"
        headers = ["time_s", "steer", "gas", "brake", "handbrake", "unused"]
        for channel in ("speed_mps", "rpm", "yaw_rate_rad_s", "beta_rad", "right_m", "forward_m",
                        "heading_rad", "fl_rad_s", "fr_rad_s", "rl_rad_s", "rr_rad_s"):
            headers.extend(["ref_" + channel, "sim_" + channel])
        self.samples = [dict.fromkeys(headers, 0) for _ in range(4)]
        for i, row in enumerate(self.samples):
            row.update(time_s=i/120, sim_right_m=i, sim_forward_m=i, ref_forward_m=2*i,
                       ref_speed_mps=10, sim_yaw_rate_rad_s=math.pi, unused="<script>private</script>")

    def generate(self):
        with (self.folder / "trace.csv").open("w", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=self.samples[0])
            writer.writeheader()
            writer.writerows(self.samples)
        plot.render(self.folder)
        return self.output.read_text(encoding="utf-8")

    def test_local_contact_channels_are_labeled_and_do_not_require_reference_forces(self):
        for row in self.samples:
            row.update(sim_handbrake_pressure=0.5, sim_steering_rad=0.1)
            for pos in plot.POSITIONS:
                for key in plot.CONTACTS:
                    row[f"sim_{pos}_{key}"] = 0.2
        page = self.generate()
        self.assertIn("Local pressure", page)
        self.assertIn("Local rack angle", page)
        self.assertIn("Wheel load · simulation", page)
        self.assertIn("Lateral slip angle · simulation", page)

    def test_relative_equal_scale_and_units(self):
        (self.folder / "summary.json").write_text('{"path_source":"integrated"}')
        page = self.generate()
        self.assertIn("integrating velocity", page)
        self.assertNotIn("private", page)
        self.assertNotIn(str(self.folder), page)
        charts = [ElementTree.fromstring(s) for s in re.findall("<svg.*?</svg>", page)]
        self.assertEqual(len(charts), 11)
        path = charts[0].find("path[@class='line s0']").get("d")
        coords = re.findall(r"[ML]([.\d]+) ([.\d]+)", path)
        x0, y0 = map(float, coords[0])
        x1, y1 = map(float, coords[-1])
        self.assertGreater(x1, x0)
        self.assertAlmostEqual(x1-x0, y0-y1, delta=0.02)
        self.assertIn("36 to 36", charts[1].findtext("desc"))
        self.assertIn("180 to 180", charts[3].findtext("desc"))
        with self.assertRaises(FileExistsError):
            plot.render(self.folder)
        self.assertEqual(self.output.read_text(encoding="utf-8"), page)

    def test_signed_offset_unwrapped_heading_and_wheels(self):
        for i, row in enumerate(self.samples):
            row.update(ref_right_m=-2*i, ref_heading_rad=math.radians(-120*i),
                       sim_heading_rad=math.radians(135*i), sim_fl_rad_s=10+i, sim_fr_rad_s=20+i,
                       ref_fl_rad_s=30+i, ref_fr_rad_s=40+i, sim_rl_rad_s=50+i, sim_rr_rad_s=60+i,
                       ref_rl_rad_s=70+i, ref_rr_rad_s=80+i)
        self.samples[1]["ref_rr_rad_s"] = ""
        charts = {}
        for svg in re.findall("<svg.*?</svg>", self.generate()):
            chart = ElementTree.fromstring(svg)
            charts[chart.findtext("title")] = chart
        offset = charts["Offset from the initial straight, m by Time (s)"]
        self.assertIn("Simulation range 0 to 3. Reference range -6 to 0.", offset.findtext("desc"))
        heading = charts["Body heading change, ° by Time (s)"]
        self.assertIn("Simulation range 0 to 405. Reference range -360 to 0.", heading.findtext("desc"))
        for axle, base in (("Front", 10), ("Rear", 50)):
            wheel = charts[f"{axle} wheel speed, rad/s by Time (s)"]
            for label in ("Simulation left", "Simulation right", "Reference left", "Reference right"):
                self.assertIn(f"{label} range {base} to {base+3}.", wheel.findtext("desc"))
                base += 10
        self.assertEqual(wheel.find("path[@class='line s3']").get("d").count("M"), 2)

    def test_legacy_trace_without_reference_wheels(self):
        for row in self.samples:
            row.update(ref_fl_rad_s="", ref_fr_rad_s="", ref_rl_rad_s="", ref_rr_rad_s="")
        page = self.generate()
        self.assertNotIn("wheel speed", page)
        self.assertNotIn("nan", page.lower())
        self.assertIn("Body heading change", page)

    def test_undefined_slip_and_unknown_source(self):
        self.samples[1]["sim_beta_rad"] = ""
        for row in self.samples:
            row["ref_beta_rad"] = ""
        page = self.generate()
        self.assertIn("source unknown", page)
        self.assertNotIn("nan", page.lower())
        beta = ElementTree.fromstring(re.findall("<svg.*?</svg>", page)[4])
        self.assertIn("Reference unavailable", beta.findtext("desc"))
        self.assertEqual(beta.find("path[@class='line s0']").get("d").count("M"), 2)

    def test_recorded_source_and_stationary_path(self):
        (self.folder / "summary.json").write_text('{"path_source":"recorded"}')
        for row in self.samples:
            row.update(sim_right_m=0, sim_forward_m=0, ref_forward_m=0,
                       sim_beta_rad="", ref_beta_rad="")
        page = self.generate()
        self.assertIn("recorded positions", page)
        self.assertIn("No valid samples", page)

    def test_preserves_peaks_and_caps_series(self):
        xs = list(range(100_000))
        ys = [0.] * len(xs)
        ys[173], ys[234], ys[9000] = 1, -1, math.nan
        result = list(plot.reduced(xs, ys))
        self.assertLessEqual(len(result), plot.LIMIT)
        self.assertIn((173, 1), result)
        self.assertIn((234, -1), result)
        self.assertIn(None, result)
        self.assertEqual((result[0][0], result[-1][0]), (0, 99_999))

    def test_rejects_malformed_trace_without_output(self):
        for time in (0, -1, math.nan, math.inf):
            self.samples[1]["time_s"] = time
            with self.assertRaises(ValueError):
                self.generate()
            self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
