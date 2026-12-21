# SPDX-License-Identifier: GPL-3.0-only
"""Check timing units and scope using synthetic local checkpoints."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import network
import network_bench
import production


class NetworkBench(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.full = self.sample("full", False)
        self.graph = self.sample("logical", True)

    def sample(self, name, graph_only, window="same"):
        inputs = dict(project="pilot", sources="rev", terrain=None if graph_only else "terrain",
                      shots=[dict(window=window)])
        phases = dict(sources=1, graph=1, publish=1)
        if not graph_only:
            phases.update(fit=1, cross=1, junctions=1, setup=1)
        record = dict(schema=network.SCHEMA, name=name, project="pilot", source_revision="rev",
                      input=production.pin(network.base(self.root), inputs), result="published",
                      terrain=inputs["terrain"], graph_only=graph_only, timings=phases,
                      stats=dict(area_km2=2, road_km=10, rail_km=5, nodes=3, core_edges=2, edges=2, movements=1),
                      seconds=4 if graph_only else 14,
                      review=dict(calls=0, seconds=0) if graph_only else dict(calls=2, cached=3, seconds=6))
        self.publish(record)
        return record

    def publish(self, run):
        production.atomic(network.pointer(self.root, run["name"]), json.dumps(run).encode())

    def estimate(self, **options):
        return network_bench.estimate(self.root, "full", "logical", **options)

    def test_area_and_length_projection(self):
        result = self.estimate(density=[.5, .5, 1], qwen_calls=5)
        self.assertEqual(result["sample"]["full_local_seconds"], 8)
        self.assertEqual(result["qwen"]["serial_extra_seconds"], 15)
        self.assertEqual(result["qwen"]["measured_seconds_per_call"], 3)
        self.assertEqual(len(result["tokyo_full"]), 4)
        for row in result["tokyo_full"]:
            area = 627.51 if row["place"] == "tokyo_23_wards" else 2199.94
            self.assertAlmostEqual(row["local_seconds"], area*(3 if row["density_ratio"] == .5 else 4))
        logical = result["japan_graph_only"]
        self.assertEqual(logical["graph_phase_seconds"], 122185)
        self.assertEqual(logical["local_seconds"], 488740)
        self.assertAlmostEqual(logical["local_hours"], 488740/3600, places=4)

    def test_cached_only_has_no_measured_rate(self):
        self.full.update(review=dict(calls=0, seconds=0, cached=4), seconds=8)
        self.publish(self.full)
        self.assertIsNone(self.estimate(qwen_calls=2)["qwen"]["serial_extra_seconds"])
        result = self.estimate(qwen_calls=2, qwen_seconds_per_call=1.5)
        self.assertIsNone(result["qwen"]["measured_seconds_per_call"])
        self.assertEqual(result["qwen"]["serial_extra_seconds"], 3)
        self.assertEqual(result["tokyo_full"], self.estimate()["tokyo_full"])

    def test_require_compatible_runs(self):
        with self.assertRaises(ValueError):
            network_bench.estimate(self.root, "full", "full")
        self.graph["source_revision"] = "another"
        self.publish(self.graph)
        with self.assertRaisesRegex(ValueError, "revision"):
            self.estimate()
        self.sample("logical", True, window="elsewhere")
        with self.assertRaisesRegex(ValueError, "windows"):
            self.estimate()

    def test_bad_measurements(self):
        for options in (dict(density=[float("nan")]), dict(qwen_calls=-1), dict(qwen_seconds_per_call=0)):
            with self.assertRaises(ValueError):
                self.estimate(**options)
        self.full["seconds"] = 6
        self.publish(self.full)
        with self.assertRaises(ValueError):
            self.estimate()

    def test_cli_reads_without_publishing(self):
        def snapshot():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        before = snapshot()
        with redirect_stdout(StringIO()) as out:
            network_bench.main(["--store", str(self.root), "full", "logical", "--density", ".2",
                                "--qwen-calls", "100", "--qwen-seconds-per-call", "2.5"])
        report = json.loads(out.getvalue())
        self.assertEqual(report["qwen"]["serial_extra_seconds"], 250)
        self.assertEqual(snapshot(), before)


if __name__ == "__main__":
    unittest.main()
