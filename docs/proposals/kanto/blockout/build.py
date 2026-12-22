#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack an offline scene from the checked, authored street plan."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "streets"))
import export
import plan

if not __debug__:
    raise SystemExit("Use python3 without -O to run the plan checks.")
data = plan.plan()
data["length"] = plan.check(data)
data["piers"] = export.supports(data)
data["barriers"] = export.closures(data)
# Sample the source grade across the whole sheet, including the junction aprons.
data["profile"] = [[n, plan.ground(n)]
                   for n in range(data["extent"][1], data["extent"][3] + 1)]
page = (HERE / "view.html").read_text(encoding="utf8")
scripts = ["const plan = " + json.dumps(data, separators=(",", ":")).replace("<", "\\u003c") + ";"]
for name in ["renderer", "facades", "rail", "district", "viewer"]:
    scripts.append((HERE / (name + ".js")).read_text(encoding="utf8"))
output = HERE.parents[3] / "output" / "akiba-blockout.html"
output.parent.mkdir(exist_ok=True)
output.write_text(page.replace("/*SCENE*/", "\n".join(scripts)), encoding="utf8")
print(f"Open output/{output.name} locally. Left lane study, {data['length']:.2f} m.")
