# SPDX-License-Identifier: GPL-3.0-only
"""Timing and workload calculations for the two Tokyo sampling strata."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import game_forecast
import game_regions
from world_store import encode


def record(name, km=5):
    return dict(name=name, seconds=60, build_seconds=30, calls=4, inference_ms=40000,
                road_km=km, area_km2=.25, total=14,
                impact=dict(blocker=8, uncertain=2, visual=3, acceptable=1),
                remaining=dict(blocker=2, uncertain=1),
                job_outcomes=dict(solver=3, qwen=2, open=1, optional=2))


class RegionalForecast(unittest.TestCase):
    def test_total_time_already_contains_qwen_and_weights_distance(self):
        first = record("game_shibuya")
        second = dict(record("game_shinjuku", 15), seconds=120)
        rural = dict(record("game_ome", 2), seconds=70)
        results = game_forecast.estimate([first, second, rural])
        self.assertEqual(results, game_forecast.estimate([rural, first, second]))
        self.assertNotIn("game_shibuya", results["missing"])
        self.assertIn("game_machida", results["missing"])
        ward = results["regions"]["wards"]
        tama = results["regions"]["tama"]
        self.assertEqual(tama["sample"]["sites"], 1)
        self.assertEqual(ward["sample"]["sites"], 2)
        self.assertEqual(ward["sample"]["blockers_per_100_road_km"], 20)
        self.assertEqual(tama["sample"]["blockers_per_100_road_km"], 100)
        self.assertEqual(ward["sample"]["serial_seconds"], 240)
        self.assertEqual(ward["sample"]["local_seconds"], 160)
        self.assertEqual(ward["sample"]["inference_seconds"], 80)
        self.assertEqual(ward["sample"]["jobs"], 16)
        self.assertEqual(ward["sample"]["observations"], 28)
        scale = game_regions.AREA_KM2["wards"]/.5
        self.assertEqual(ward["forecast"]["calls"], round(8*scale))
        self.assertAlmostEqual(ward["forecast"]["serial_hours"], 240*scale/3600)
        self.assertAlmostEqual(ward["forecast"]["manual_hours_at_10_min"], scale/3)
        self.assertEqual(tama["leave_one_out"], {})
        low, high = ward["leave_one_out"]["serial_hours"]
        self.assertAlmostEqual(low, 90*scale*2/3600)
        self.assertAlmostEqual(high, 150*scale*2/3600)

    def test_zero_activity_can_omit_empty_counters(self):
        quiet = dict(name="game_chofu", seconds=2, build_seconds=3, area_km2=.25, road_km=1)
        area = game_forecast.estimate([quiet])["regions"]["tama"]
        self.assertEqual(area["forecast"]["calls"], 0)
        self.assertEqual(area["forecast"]["manual_hours_at_10_min"], 0)
        self.assertEqual(area["sample"]["blockers_per_100_road_km"], 0)
        self.assertEqual(area["sample"]["serial_seconds"], 5)

    def test_invalid_counts_areas_and_duplicate_inputs(self):
        base = record("game_ome")
        with self.assertRaises(ValueError):
            game_forecast.estimate([])
        with self.assertRaises(ValueError):
            game_forecast.estimate([base, base])
        for delta in (dict(seconds=-1), dict(seconds=float("nan")), dict(inference_ms=60002),
                      dict(calls=False), dict(name="other"), dict(total=13), dict(road_km=0),
                      dict(area_km2=1), dict(job_outcomes={"open": -1}), dict(remaining={"unknown": 1})):
            with self.subTest(change=delta), self.assertRaises(ValueError):
                game_forecast.estimate([dict(base, **delta)])

    def test_jsonl_cli_merges_distinct_areas(self):
        with TemporaryDirectory() as temp:
            first, last = [Path(temp)/file for file in ("a.jsonl", "b.jsonl")]
            first.write_text(encode(record("game_ueno"))+"\n\n")
            last.write_text(encode(record("game_mitaka")))
            out = StringIO()
            with redirect_stdout(out):
                game_forecast.main([str(first), str(last)])
            result = json.loads(out.getvalue())
            self.assertEqual(result["included"], ["game_mitaka", "game_ueno"])
            self.assertEqual(set(result["regions"]), {"wards", "tama"})


if __name__ == "__main__":
    unittest.main()
