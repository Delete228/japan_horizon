# SPDX-License-Identifier: GPL-3.0-only
"""Start one detached, checkpointed map worker from the local viewer."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from threading import Thread
import time

import opencode_review
import production as p
import registry
import review_queue
import review_worker

REPO = Path(__file__).resolve().parents[2]
FIELDS = {"run", "center", "side", "online", "photos", "qwen", "studio", "jobs"}
ACTIVE = {"running", "pausing"}
RESUMABLE = {"paused", "failed", "stopped"}


def save(root, job):
    p.atomic(root/"automation"/"generation.json", p.encode(job).encode())


def read(root):
    path = root/"automation"/"generation.json"
    return json.loads(path.read_bytes()) if path.exists() else None


def paused(root, job):
    flag = root/"automation"/"generation.pause"
    return flag.exists() and flag.read_text() == job["ticket"]


def current(root):
    job = read(root)
    if job and job["state"] == "running":
        # The child may still be importing Python modules. Check the OS lock
        # thereafter so a server restart does not lose track of a live job.
        if job["phase"] != "starting" or time.time() - job["started"] > 30:
            try:
                with p.lock(root, "viewer-worker"):
                    job = read(root)
                    if job["state"] == "running":
                        job.update(state="stopped", message="Worker interrupted. Resume from the last checkpoint.")
            except ValueError:
                pass
        if job["state"] == "running" and paused(root, job):
            job.update(state="pausing", message="Finishing the current step before pausing.")
    return job


def status(root, online):
    try:
        model = opencode_review.OpenCode(root).model
        qwen = model.partition("/")[2].partition("#")[0].split("/")[-1].lower().startswith("qwen")
    except (ValueError, OSError):
        qwen = False
    job = current(root)
    if job:
        job.pop("ticket")
    return dict(available=not root.resolve().is_relative_to(REPO), online=online, qwen=qwen,
                studio=sys.version_info >= (3, 11) and (REPO/"tools/world-builder/builder.py").is_file(),
                job=job)


def validate(spec, capabilities):
    if set(spec) != FIELDS:
        raise ValueError("Expected the complete grid settings")
    if not isinstance(spec["center"], str) or not p.WINDOW.fullmatch(spec["center"]):
        raise ValueError("Select a saved center window")
    if type(spec["side"]) is not int or spec["side"] not in (1, 3, 5):
        raise ValueError("Choose 1, 3 or 5 tiles per side")
    for key, low, high in (("jobs", 1, 8), ("photos", 0, 100), ("qwen", 0, 1000)):
        if type(spec[key]) is not int or not low <= spec[key] <= high:
            raise ValueError(f"Expected {key} between {low} and {high}")
    if type(spec["online"]) is not bool or type(spec["studio"]) is not bool:
        raise ValueError("Expected online and Studio switches")
    if spec["online"] and not capabilities["online"]:
        raise ValueError("Restart the viewer in online mode for this run")
    if not spec["online"] and (spec["photos"] or spec["qwen"]):
        raise ValueError("Enable online mode for downloads and Qwen")
    if spec["qwen"] and not capabilities["qwen"]:
        raise ValueError("Configure a Qwen model and OpenCode first")
    if spec["studio"] and not capabilities["studio"]:
        raise ValueError("Studio requires Python 3.11+ and the bundled builder")
    if not capabilities["available"]:
        raise ValueError("Use a private map store outside the checkout")


def launch(root, job):
    options = (dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS)
               if os.name == "nt" else dict(start_new_session=True))
    proc = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), str(root), job["ticket"]],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            close_fds=True, **options)
    Thread(target=proc.wait, daemon=True).start()


def control(root, online, body):
    if not isinstance(body, dict) or body.get("action") not in ("start", "pause", "resume"):
        raise ValueError("Choose start, pause or resume")
    action, run = body["action"], body.get("run")
    base = p.folder(root, run)
    if action != "start" and set(body) != {"action", "run"}:
        raise ValueError("Only a batch ID is allowed here")
    with p.lock(root, "viewer-control"):
        capabilities = status(root, online)
        job = capabilities["job"]
        if action == "pause":
            if not job or job["run"] != run or job["state"] not in ACTIVE or job["phase"] == "studio":
                raise RuntimeError("This job cannot be paused now")
            p.atomic(root/"automation"/"generation.pause", read(root)["ticket"].encode())
            return
        if job and job["state"] in ACTIVE:
            raise RuntimeError("Another grid is running")
        if action == "start":
            spec = {k: v for k, v in body.items() if k != "action"}
            validate(spec, capabilities)
            if base.exists():
                raise RuntimeError("Choose a fresh batch ID to preserve existing work")
            if not registry.has_window(root, spec["center"]):
                raise ValueError("Save the center window first")
        else:
            if not job or job["run"] != run or job["state"] not in RESUMABLE:
                raise RuntimeError("No interrupted viewer job with this ID")
            spec = {k: job[k] for k in FIELDS}
            validate(spec, capabilities)
        job = dict(spec, state="running", phase="starting", message="Starting worker.",
                   started=time.time(), ticket=secrets.token_hex(16))
        save(root, job)
        try:
            launch(root, job)
        except OSError as exc:
            save(root, dict(job, state="failed", message="Could not start the worker."))
            raise RuntimeError("Could not start the worker") from exc


class Pause(Exception):
    pass


def infer(root, queue, calls, checkpoint):
    """Retry charged transport failures, preserving the run's absolute limits."""
    stats = queue.configure(calls=calls, tokens=6_000_000, images=300)
    used = stats["budget"]["used"]["calls"]
    checkpoint("qwen", "Checking the remaining Qwen queue.")
    if stats["active"]:
        raise RuntimeError("An inference is already reserved")
    failures = 0

    def answered(_):
        nonlocal failures
        failures = 0
        checkpoint("qwen", "Reviewing one question at a time.")

    while used < calls:
        try:
            review_worker.dispatch(root, queue, "opencode", calls-used, None, True, answered, qwen=True)
            break
        except review_queue.BudgetError:
            return True
        except ValueError as exc:
            # The dispatcher settles failed requests before returning an error.
            # Do not retry a lock conflict, invalid model or damaged input.
            charged = queue.stats()["budget"]["used"]["calls"]
            failures += 1
            if (str(exc) != "API request failed or invalid choice" or charged <= used
                    or failures >= 3):
                raise
            used = charged
            checkpoint("qwen", "Qwen did not return a valid choice. Checking the remaining budget.")
    return review_worker.next_task(queue, image=True) is not None


def generate(root, job):
    def checkpoint(phase, message):
        job.update(phase=phase, message=message)
        save(root, job)
        if paused(root, job):
            raise Pause

    def tile_saved():
        count = sum(t["status"] == "ready" for t in state["tiles"])
        checkpoint("collect", f"Saved {count} of {len(state['tiles'])} tiles.")

    run, calls = job["run"], job["qwen"]
    with p.lock(root):
        checkpoint("collect", "Collecting the grid.")
        state = p.plan(root, run, job["center"], job["side"])
        p.collect(root, state, job["online"], progress=lambda _: None, checkpoint=tile_saved)
        if any(t["status"] != "ready" for t in state["tiles"]):
            raise RuntimeError("Some tiles failed")
        checkpoint("review", "Checking shared boundaries and preparing the queue.")
        if calls and not state.get("result"):
            p.finish(root, state, progress=lambda _: None, photo_limit=job["photos"])

    limited = calls and infer(root, review_queue.Queue(root, run), calls, checkpoint)

    with p.lock(root):
        checkpoint("validate", "Validating decisions and rebuilding affected tiles.")
        state = p.finish(root, p.load(root, run), progress=lambda _: None,
                         finalize=True, photo_limit=job["photos"])
        if job["studio"]:
            import authoring
            checkpoint("studio", "Compiling local models and structures.")
            authoring.compile_models(root, state, authoring.open_studio(REPO), [], jobs=job["jobs"])
    message = "Grid ready. The Qwen limit left some questions pending." if limited else "Grid ready."
    save(root, dict(job, state="completed", phase="done", message=message))


def worker(root, ticket):
    with p.lock(root, "viewer-worker"):
        job = read(root)
        if not job or job["ticket"] != ticket or job["phase"] != "starting" or job["state"] != "running":
            return
        try:
            generate(root, job)
        except Pause:
            save(root, dict(job, state="paused", message="Paused at a saved checkpoint."))
        except Exception as exc:
            # Source and model exceptions may contain URLs or private paths.
            hint = {"qwen": "Check OpenCode and any active lease.", "collect": "Inspect the grid and coverage."}
            detail = hint.get(job["phase"], "Check the production status.")
            save(root, dict(job, state="failed", message=f"{type(exc).__name__}. {detail} Resume to retry."))


if __name__ == "__main__":
    worker(Path(sys.argv[1]), sys.argv[2])
