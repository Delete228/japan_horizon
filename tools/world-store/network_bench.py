#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Project serial Stage 9 time from a published full solve and a matching graph-only run.

This reads local checkpoints only. Durations describe the benchmark host and cached
source pipeline. They exclude data acquisition, manual corrections and game baking.
"""

import argparse
import math
import os
from pathlib import Path

import network
import production
from world_store import encode


TOKYO_KM2 = {"tokyo_23_wards": 627.51, "tokyo_metropolis": 2199.94}
JAPAN_ROAD_KM = 1_221_850
VARIABLE = ("graph", "fit", "cross", "junctions")


def _positive(value, field):
    if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"Expected a positive finite {field}")
    return value


def _pair(root, full, graph):
    if full["graph_only"] is not False or graph["graph_only"] is not True:
        raise ValueError("Pass a full run followed by a graph-only run")
    if any(full[k] != graph[k] for k in ("project", "source_revision")):
        raise ValueError("Use the same project and source revision")
    for k in ("area_km2", "road_km", "rail_km", "nodes", "core_edges", "edges", "movements"):
        if full["stats"][k] != graph["stats"][k]:
            raise ValueError(f"Incompatible network samples ({k})")
    # Equal areas may refer to different places or different restriction snapshots.
    inputs = []
    for run in (full, graph):
        item = production.read(network.base(root), run["input"])
        if (item["project"] != run["project"] or item["sources"] != run["source_revision"]
                or item["terrain"] != run["terrain"]):
            raise ValueError("Network pointer disagrees with pinned inputs")
        inputs.append({k: v for k, v in item.items() if k != "terrain"})
    if inputs[0] != inputs[1]:
        raise ValueError("Use identical windows, sources and restrictions")


def _local(run):
    seconds = _positive(run["seconds"], "elapsed time")
    review = run["review"]
    calls, spent = review["calls"], review["seconds"]
    if (type(calls) is not int or calls < 0 or not 0 <= spent < seconds
            or (calls == 0) != (spent == 0) or (run["graph_only"] and calls)):
        raise ValueError("Inconsistent request timing")
    local = seconds-spent
    phases = run["timings"]
    _positive(phases["graph"], "graph time")
    if (any(not math.isfinite(v) or v < 0 for v in phases.values())
            or sum(phases.values()) > local + .00001):
        raise ValueError("Inconsistent phase timing")
    return local


def _qwen(review, count, seconds_per_call):
    if type(count) is not int or count < 0:
        raise ValueError("Expected a nonnegative request count")
    calls = review["calls"]
    observed = review["seconds"]/calls if calls else None
    if seconds_per_call is not None:
        rate = _positive(seconds_per_call, "request time")
    else:
        rate = observed
    extra = 0
    if count:
        extra = round(count*rate, 3) if rate is not None else None
    return dict(measured=review, measured_seconds_per_call=observed,
                assumed_seconds_per_call=seconds_per_call, scenario_calls=count,
                serial_extra_seconds=extra)


def estimate(root, full_name, graph_name, *, density=(), qwen_calls=0, qwen_seconds_per_call=None):
    """Keep remote request scenarios separate. Cached answers are not live requests."""
    full, graph = network.read(root, full_name), network.read(root, graph_name)
    _pair(root, full, graph)
    area = _positive(full["stats"]["area_km2"], "sample area")
    length = _positive(graph["stats"]["road_km"], "sample length")
    full_local, graph_local = _local(full), _local(graph)
    variable = sum(full["timings"][phase] for phase in VARIABLE)
    # Change only geometry and graph work. Retain observed setup, local I/O and
    # residual overhead per unit area, even when testing a sparser road network.
    densities = {1.0}
    densities.update(_positive(d, "density ratio") for d in density)
    tokyo = []
    for place, target in TOKYO_KM2.items():
        for ratio in sorted(densities):
            seconds = (full_local+(ratio-1)*variable)*target/area
            tokyo.append(dict(place=place, area_km2=target, density_ratio=ratio,
                              local_seconds=round(seconds, 3), local_hours=round(seconds/3600, 4)))
    factor = JAPAN_ROAD_KM/length
    graph_phase = graph["timings"]["graph"]
    japan = dict(road_km=JAPAN_ROAD_KM, graph_phase_seconds=round(graph_phase*factor, 3),
                 graph_phase_hours=round(graph_phase*factor/3600, 4),
                 local_seconds=round(graph_local*factor, 3), local_hours=round(graph_local*factor/3600, 4))
    sample = dict(project=full["project"], source_revision=full["source_revision"],
                  area_km2=area, road_km=length, rail_km=full["stats"]["rail_km"],
                  full=full_name, full_result=full["result"], full_wall_seconds=full["seconds"],
                  full_phases_seconds=full["timings"], full_local_seconds=round(full_local, 6),
                  full_local_seconds_per_km2=round(full_local/area, 6),
                  graph_only=graph_name, graph_result=graph["result"],
                  graph_phases_seconds=graph["timings"], graph_local_seconds=graph_local,
                  graph_local_seconds_per_road_km=round(graph_local/length, 8))
    return dict(schema="jh.network_bench.v1", sample=sample, tokyo_full=tokyo,
                japan_graph_only=japan, qwen=_qwen(full["review"], qwen_calls, qwen_seconds_per_call),
                assumptions=["Serial batches like the sample on the benchmark host.",
                             "Tokyo scales graph, fit, cross and junctions by density. Other time scales by area.",
                             "Japan scales graph-only times by road length. Local time includes the graph phase.",
                             "Local time includes private store I/O and excludes live Qwen request time.",
                             "No source acquisition, manual fixes, baking or game runtime."])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"))
    parser.add_argument("full")
    parser.add_argument("graph")
    parser.add_argument("--density", type=float, action="append", default=[],
                        help="Additional Tokyo density ratio relative to the sample. Repeatable.")
    parser.add_argument("--qwen-calls", type=int, default=0, help="Hypothetical number of serial cache misses")
    parser.add_argument("--qwen-seconds-per-call", type=float, help="Scenario override for live request time")
    args = parser.parse_args(argv)
    if not args.store:
        parser.error("Set JH_WORLD_STORE or pass --store")
    try:
        print(encode(estimate(args.store.expanduser().resolve(), args.full, args.graph, density=args.density,
                              qwen_calls=args.qwen_calls, qwen_seconds_per_call=args.qwen_seconds_per_call)))
    except production.ERRORS + (KeyError, TypeError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
