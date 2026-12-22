#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build offline transport tasks, run serial Qwen or serve a manual Codex session."""

import argparse
import os
from pathlib import Path
import sys

import network_dispatch
import production
import reconstruction as core
import reconstruction_mcp
import reconstruction_worker
import review_worker
from world_store import encode


def output(data):
    print(encode(data),flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store",type=Path,default=os.getenv("JH_WORLD_STORE"))
    sub = parser.add_subparsers(dest="action",required=True)
    for name in ("prepare","status","report","work","publish","mcp","queue","requeue"):
        cmd = sub.add_parser(name)
        cmd.add_argument("run",help="Repaired parent name or pilots for all areas (except mcp and requeue)")
        if name=="work":
            cmd.add_argument("--calls",required=True,type=int,help="Total live request budget across all areas")
            cmd.add_argument("--attempts",default=3,type=int)
            cmd.add_argument("--max-jobs",type=int)
            cmd.add_argument("--task")
            cmd.add_argument("--images",action="store_true",help="Attach local schematic by default")
        if name=="mcp":
            cmd.add_argument("--owner",required=True)
            cmd.add_argument("--lane",choices=network_dispatch.LANES,default="codex",
                             help="Expose exactly one lane to this stdio connection")
            cmd.add_argument("--photos",action="store_true",help="Allow checked local source previews")
        if name=="queue":
            cmd.add_argument("--state",choices=network_dispatch.STATES,default="codex")
            cmd.add_argument("--task")
        if name=="requeue":
            cmd.add_argument("task")
            cmd.add_argument("--lane",required=True,choices=network_dispatch.LANES)
    args = parser.parse_args(argv)
    if not args.store:
        parser.error("Use --store or JH_WORLD_STORE")
    root = args.store.expanduser().resolve()
    if not root.is_dir() or root.is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Choose a private store outside the repository")
    if args.run=="pilots" and (args.action in ("mcp","requeue") or getattr(args,"task",None)):
        parser.error("Select one parent run")
    try:
        queue = network_dispatch.Queue(root)
        if args.action=="work":
            if not 0<=args.calls<=10000 or not 1<=args.attempts<=8 or (
                    args.max_jobs is not None and args.max_jobs<1):
                parser.error("Use 0 to 10000 calls, 1 to 8 attempts and a positive job limit")
            calls = args.calls
            maximum = args.max_jobs
        for run in core.PILOTS if args.run=="pilots" else [args.run]:
            base = core.parent(root,run)
            if args.action=="work":
                output(core.prepare(root,run,queue))
                world = core.World(root,base)
                try:
                    world.warm(queue)
                    worker = reconstruction_worker.Worker(root,calls,args.attempts,images=args.images)
                    result = worker.run(world,queue,args.task,maximum,output)
                    output(result)
                finally:
                    world.close()
                calls -= worker.stats["calls"]
                if maximum is not None:
                    maximum -= result["handled"]
                if result["exhausted"] or maximum==0:
                    break
            elif args.action=="mcp":
                session = reconstruction_mcp.Session(root,queue,run,args.owner,args.photos,lane=args.lane)
                try:
                    review_worker.serve(session,sys.stdin.buffer,sys.stdout.buffer)
                finally:
                    session.close()
            elif args.action=="prepare":
                output(core.prepare(root,run,queue))
            elif args.action=="publish":
                output(core.snapshot(root,run,queue))
            elif args.action=="report":
                output(core.report(root,run))
            elif args.action=="status":
                output(dict(run=run,**core.progress(queue.list(run=run,revision=base["result"]))))
            elif args.task:
                row = queue.get(args.task)
                if row["revision"]!=base["result"] or row["run"]!=run:
                    raise ValueError("Wrong parent for task")
                if args.action=="requeue":
                    if row["state"]=="solved":
                        raise ValueError("A completed task cannot be reopened on this revision")
                    queue.requeue(args.task,args.lane)
                output(queue.get(args.task))
            else:
                for row in queue.list(run=run,revision=base["result"],state=args.state):
                    output(dict(run=run,id=row["id"],payload=row["payload"],state=row["state"],
                                last=row["history"][-1] if row["history"] else None))
    except production.ERRORS + (RuntimeError,KeyError,TypeError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
