#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Estimate serial Tokyo processing from distinct 500 m survey windows."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import game_regions
from world_store import encode


SCHEMA = "jh.game_forecast.v1"
ASSUMPTIONS = [
    "Stress extrapolation by area. Each region repeats its observed mix of 500 m windows.",
    "Selected stations and junctions can dominate. The mountainous west includes large roadless areas.",
    "Road km count the core. Approach work and diagnoses can extend outside each selection.",
    "Seconds include local baseline builds and the observed serial Qwen calls. Cache reuse can change rates.",
    "Times exclude downloads, verification, packaging, manual work and device tests.",
    "Manual scenario assumes one 10 minute review of every open job. Jobs can cover multiple observations.",
    "Leave-one-out ranges show sensitivity to one site. They are not confidence intervals.",
]


def _number(row, field):
    value = row[field]
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        raise ValueError("Expected a finite nonnegative "+field)
    return value


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected a nonnegative integer count")
    return value


def _counter(row, name):
    data = row[name]
    if not isinstance(data, dict):
        raise ValueError("Expected a counter for "+name)
    return Counter({key: _count(n) for key, n in data.items()})


def _sample(rows):
    area = math.fsum(r["area_km2"] for r in rows)
    road = math.fsum(r["road_km"] for r in rows)
    build = math.fsum(r["build_seconds"] for r in rows)
    work = math.fsum(r["seconds"] for r in rows)
    model = math.fsum(r["inference_ms"] for r in rows)/1000
    calls = sum(r["calls"] for r in rows)
    after, before, jobs = Counter(), Counter(), Counter()
    for row in rows:
        after.update(row["remaining"])
        before.update(row["impact"])
        jobs.update(row["job_outcomes"])
    return dict(sites=len(rows), area_km2=area, road_km=road,
                observations=before.total(), impact=dict(before), remaining=dict(after),
                jobs=jobs.total(), job_outcomes=dict(jobs), calls=calls,
                build_seconds=build, work_seconds=work, inference_seconds=model,
                local_seconds=max(work-model, 0.)+build, serial_seconds=work+build,
                blockers_per_100_road_km=100*after["blocker"]/road,
                uncertain_per_100_road_km=100*after["uncertain"]/road,
                calls_per_100_road_km=100*calls/road,
                open_jobs_per_100_road_km=100*jobs["open"]/road,
                manual_hours_at_10_min=jobs["open"]/6)


def _forecast(sample, area):
    scale = area/sample["area_km2"]
    return dict(area_km2=area, scale=scale, calls=round(sample["calls"]*scale),
                road_km=sample["road_km"]*scale,
                serial_hours=sample["serial_seconds"]*scale/3600,
                local_hours=sample["local_seconds"]*scale/3600,
                qwen_hours=sample["inference_seconds"]*scale/3600,
                open_jobs=round(sample["job_outcomes"].get("open", 0)*scale),
                manual_hours_at_10_min=sample["manual_hours_at_10_min"]*scale,
                blockers=round(sample["remaining"].get("blocker", 0)*scale),
                uncertain=round(sample["remaining"].get("uncertain", 0)*scale))


def _region(rows, area):
    sample = _sample(rows)
    forecast = _forecast(sample, area)
    ranges = {}
    if len(rows) >= 2:
        points = []
        for i in range(len(rows)):
            subset = _sample(rows[:i]+rows[i+1:])
            projection = _forecast(subset, area)
            projection["blockers_per_100_road_km"] = subset["blockers_per_100_road_km"]
            points.append(projection)
        for key in ("serial_hours", "local_hours", "qwen_hours", "calls",
                    "manual_hours_at_10_min", "blockers_per_100_road_km"):
            values = [p[key] for p in points]
            ranges[key] = [min(values), max(values)]
    return dict(sample=sample, forecast=forecast, leave_one_out=ranges)


def estimate(rows):
    """Use distinct runs, with seconds inclusive of any model time inside the gameplay pass."""
    sites = {}
    for record in rows:
        row = dict(calls=0, inference_ms=0, impact={}, remaining={}, job_outcomes={})
        row.update(record)
        name = row["name"]
        if name not in game_regions.SITES or name in sites:
            raise ValueError("Unknown or duplicate site "+name)
        for key in ("seconds", "inference_ms", "road_km", "area_km2", "build_seconds"):
            _number(row, key)
        calls = _count(row["calls"])
        if (row["inference_ms"] > 1000*row["seconds"]+1 or
                (not calls and row["inference_ms"]) or not row["road_km"]
                or not math.isclose(row["area_km2"], .25, abs_tol=.0001)):
            raise ValueError("Inconsistent area, road length or inference timing for "+name)
        impact = _counter(row, "impact")
        jobs = _counter(row, "job_outcomes")
        remaining = _counter(row, "remaining")
        if (impact.total() != _count(row.get("total", impact.total()))
                or set(impact)-{"blocker", "uncertain", "visual", "acceptable"}
                or set(jobs)-{"optional", "solver", "qwen", "open"}
                or set(remaining)-{"blocker", "uncertain"}
                or remaining.total() > impact.total()):
            raise ValueError("Inconsistent observation or job counts for "+name)
        sites[name] = row
    if not sites:
        raise ValueError("Provide at least one regional gameplay result")
    regions = {}
    for region, area in game_regions.AREA_KM2.items():
        group = [sites[name] for name in sorted(sites)
                 if game_regions.SITES[name]["region"] == region]
        if group:
            regions[region] = _region(group, area)
    return dict(schema=SCHEMA, regions=regions, assumptions=ASSUMPTIONS,
                included=sorted(sites), missing=sorted(set(game_regions.SITES)-set(sites)))


def read(paths):
    for path in paths:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    yield json.loads(line)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+", help="One compact gameplay report per line")
    args = parser.parse_args(argv)
    try:
        print(encode(estimate(read(args.logs))))
    except (KeyError, OSError, ValueError, TypeError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
