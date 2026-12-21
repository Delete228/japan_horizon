#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Review one map question at a time locally, over MCP stdio or with an opt-in API."""

import argparse
from base64 import b64encode
from contextlib import closing
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import urlsplit

import review_queue
from review_policy import IMAGE_ONLY, IMAGE_RULE, RULE, profile


OUTPUT_LIMIT = 24
IMAGE_RESERVE = 2048
RESPONSE_LIMIT = 64 * 1024
TIMEOUT = 45
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def compact(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fact(value):
    if isinstance(value, list):
        return all(fact(item) for item in value)
    return (value is None or type(value) in (int, float, bool)
            or isinstance(value, str) and re.fullmatch("[a-z0-9_-]{1,64}", value))


def prompt(task, image=False):
    """Send only a compiler-written question, bounded facts and discrete answers."""
    facts = compact(task["facts"])
    choices = task["choices"]
    question = task["question"]
    if (task.get("manual") or not 2 <= len(choices) <= 16 or "unknown" not in choices
            or not all(re.fullmatch("[a-z0-9_]{1,48}", s) for s in choices)
            or not question.isprintable() or len(question.encode()) > 192
            or len(facts.encode()) > 768 or not all(
                re.fullmatch("[a-z0-9_]{1,48}", key) and fact(value)
                for key, value in task["facts"].items())):
        raise ValueError("This question requires manual review")
    return RULE + (IMAGE_RULE if image else ""), question + "\n" + facts + "\n" + "|".join(choices)


def estimate(messages, image=False):
    # Byte allowance for prompt text plus chat framing, reply and thumbnail allowance.
    return sum(len(s.encode()) for s in messages) + 64 + OUTPUT_LIMIT + IMAGE_RESERVE * int(image)


def next_task(queue, task_id=None, image=False):
    if task_id is not None:
        task = queue.get(task_id)
        if task.get("manual") or task["status"] != "pending":
            raise ValueError("Worker needs a pending automatic question")
        return task
    offset = 0
    while True:
        rows = queue.list(status="pending", limit=32, offset=offset, manual=False)
        for task in rows:
            if image or task["code"] not in IMAGE_ONLY:
                return task
        if len(rows) < 32:
            return None
        offset += len(rows)


def read_photo(root, task):
    from review_tasks import photo_bytes
    return photo_bytes(root, task)


def reserve(queue, root, worker, task, image):
    """Compare revision at claim time so the prompt and photo match the reservation."""
    photo = read_photo(root, task) if image and task.get("photo") else None
    if task["code"] in IMAGE_ONLY and photo is None:
        raise ValueError("This task needs a verified image")
    if photo is not None and (len(photo) > 2 * 1024 * 1024 or not photo.startswith(b"\xff\xd8\xff")
                              or not photo.endswith(b"\xff\xd9")
                              or sha256(photo).hexdigest() != task["photo"].get("sha256")):
        raise ValueError("Unverified thumbnail")
    messages = prompt(task, bool(photo))
    cost = estimate(messages, bool(photo))
    if worker in ("opencode", "qwen"):
        from opencode_review import EXTRA_RESERVE
        cost += EXTRA_RESERVE
    held = queue.claim(worker, tokens=cost, images=int(bool(photo)),
                       task_id=task["id"], revision=task["revision"])
    if held is not None:
        return held, messages, photo


def claim(queue, root, worker, task_id=None, image=False):
    # Recheck another pending question if a concurrent worker took the first one.
    for _ in range(4):
        task = next_task(queue, task_id, image)
        if task is None:
            return
        try:
            item = reserve(queue, root, worker, task, image)
        except review_queue.BudgetError:
            # A high-priority photo may no longer fit. Preserve the same call and token limits.
            if task_id is not None or not image or not task.get("photo"):
                raise
            fallback = next_task(queue, image=False)
            if fallback is None:
                raise
            item = reserve(queue, root, worker, fallback, False)
        if item or task_id is not None:
            return item


def answer(value, choices):
    if not isinstance(value, str) or value.strip() not in choices:
        raise ValueError("Expected exactly one choice")
    return value.strip()


def receipt(task):
    return {"id": task["id"], "status": task["status"], "answer": task["answer"]}


def packet(task, messages):
    data = {"id": task["id"], "prompt": "\n".join(messages)}
    if "lease" in task:
        data["lease"] = task["lease"]
    return data


class Endpoint:
    """One fixed endpoint per process. http.client never follows redirects."""

    def __init__(self):
        base = os.environ.get("JH_REVIEW_BASE_URL", "")
        self.model = os.environ.get("JH_REVIEW_MODEL", "")
        self.key = os.environ.get("JH_REVIEW_API_KEY", "")
        url = urlsplit(base)
        if (not url.hostname or url.username is not None or url.query or url.fragment
                or not base.isascii() or not base.isprintable() or " " in base or "\\" in base
                or not self.model.strip() or not self.model.isprintable()
                or not re.fullmatch("[!-~]+", self.key)
                or not (url.scheme == "https" or (url.scheme == "http"
                        and url.hostname in ("localhost", "127.0.0.1", "::1")))):
            raise ValueError("Check endpoint settings")
        self.host = url.hostname
        self.port = url.port
        self.path = url.path.rstrip("/") + "/chat/completions"
        self.connect = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection

    def post(self, messages, photo):
        system, content = messages
        if photo:
            image_url = "data:image/jpeg;base64," + b64encode(photo).decode("ascii")
            content = [dict(type="text", text=content), dict(type="image_url", image_url={"url": image_url})]
        body = dict(model=self.model, temperature=0, max_tokens=OUTPUT_LIMIT, stream=False,
                    messages=[dict(role="system", content=system), dict(role="user", content=content)])
        headers = {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"}
        with closing(self.connect(self.host, self.port, timeout=TIMEOUT)) as conn:
            conn.request("POST", self.path, body=compact(body).encode(), headers=headers)
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError("Request failed")
            raw = response.read(RESPONSE_LIMIT + 1)
        if len(raw) > RESPONSE_LIMIT:
            raise ValueError("Unexpected response size")
        return json.loads(raw.decode("utf-8"))


def usage(data):
    if not isinstance(data, dict):
        return None
    total, sent, received = (data.get(k) for k in ("total_tokens", "prompt_tokens", "completion_tokens"))
    counts = [total] if type(total) is int and total > 0 else []
    if type(sent) is int and sent > 0 and type(received) is int and received >= 0:
        counts.append(sent+received)
    return max((n for n in counts if n <= 10**12), default=None)


def request_one(queue, endpoint, item):
    task, messages, photo = item
    tokens = None
    try:
        result = endpoint.post(messages, photo)
        tokens = usage(result.get("usage"))
        choice, = result["choices"]
        reply = choice["message"]
        if (choice.get("finish_reason", "stop") != "stop" or reply.get("tool_calls")
                or reply.get("function_call") or reply.get("refusal")):
            raise ValueError("Incomplete or unsupported answer")
        value = answer(reply["content"], task["choices"])
    except (ValueError, KeyError, TypeError, AttributeError, OSError, http.client.HTTPException, RecursionError):
        # Never store server text, rejected answers, request URLs or credentials.
        queue.fail(task["lease"], note="API request failed or invalid choice", tokens=tokens)
        raise ValueError("API request failed or invalid choice") from None
    revision = profile(getattr(endpoint, "model", ""), getattr(endpoint, "brief", False))
    return receipt(queue.submit(task["lease"], value, tokens=tokens, profile=revision))


def tool(name, description, properties, required=()):
    return dict(name=name, description=description,
                inputSchema=dict(type="object", properties=properties, required=list(required),
                                 additionalProperties=False))


class Session:
    """A client may hold one task. No configuration, approval, file or HTTP tools."""

    server_name = "jh-map-review"

    def __init__(self, root, queue, image):
        self.root, self.queue, self.image = root, queue, image
        self.phase, self.current = "new", None
        self.tools = [
            tool("review_claim", "Claim one question with facts. Reply via review_submit.",
                 {"image": {"type": "boolean", "description": "Include a cached photo if available."}}
                 if image else {}),
            tool("review_submit", "Propose one listed answer or unknown for the current lease.",
                 {"lease": {"type": "string"}, "answer": {"type": "string"}}, ("lease", "answer"))]

    def call(self, name, args):
        if not isinstance(args, dict):
            raise ValueError("Expected arguments")
        image = None
        if name == "review_claim":
            if self.current and self.current["expires"] <= time.time():
                self.current = None
            if (self.current or set(args) - ({"image"} if self.image else set())
                    or type(args.get("image", False)) is not bool):
                raise ValueError("Invalid claim")
            item = claim(self.queue, self.root, "mcp", image=args.get("image", False))
            if item:
                self.current, messages, image = item
                data = packet(self.current, messages)
            else:
                data = {"status": "empty"}
        elif name == "review_submit":
            if (not self.current or set(args) != {"lease", "answer"}
                    or args["lease"] != self.current["lease"]):
                raise ValueError("Invalid lease")
            value = answer(args["answer"], self.current["choices"])
            try:
                data = receipt(self.queue.submit(args["lease"], value))
            finally:
                self.current = None
        else:
            raise ValueError("Unknown tool")
        blocks = [dict(type="text", text=compact(data))]
        if image:
            blocks.append(dict(type="image", data=b64encode(image).decode("ascii"), mimeType="image/jpeg"))
        return {"content": blocks}

    def dispatch(self, request):
        rid = request.get("id") if isinstance(request, dict) else None

        def error(code, text):
            return dict(jsonrpc="2.0", id=rid, error=dict(code=code, message=text))

        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)):
            return error(-32600, "Invalid request")
        method, params = request["method"], request.get("params", {})
        if "id" not in request:
            if method == "notifications/initialized" and self.phase == "negotiated":
                self.phase = "ready"
            return
        if type(rid) not in (int, str) or not isinstance(params, dict):
            return error(-32600, "Invalid request")
        if method == "ping":
            result = {}
        elif method == "initialize" and self.phase == "new":
            version = params.get("protocolVersion")
            result = dict(protocolVersion=version if version in PROTOCOLS else PROTOCOLS[0],
                          capabilities={"tools": {"listChanged": False}},
                          serverInfo={"name": self.server_name, "version": "1.0"})
            self.phase = "negotiated"
        elif self.phase != "ready":
            return error(-32002, "Initialize the session first")
        elif method == "tools/list":
            result = {"tools": self.tools}
        elif method == "tools/call":
            if params.get("name") not in [t["name"] for t in self.tools]:
                return error(-32602, "Unknown review tool")
            try:
                result = self.call(params["name"], params.get("arguments", {}))
            except review_queue.BudgetError:
                result = dict(isError=True, content=[dict(type="text", text="Budget reached. Stop.")])
            except (ValueError, OSError, sqlite3.Error):
                result = dict(isError=True, content=[dict(type="text", text="Check arguments, lease or queue.")])
        else:
            return error(-32601, "Method not found")
        return dict(jsonrpc="2.0", id=rid, result=result)


def serve(session, source, sink):
    while True:
        raw = source.readline(RESPONSE_LIMIT+1)
        if not raw:
            return
        try:
            if len(raw) > RESPONSE_LIMIT:
                while raw and not raw.endswith(b"\n"):
                    raw = source.readline(RESPONSE_LIMIT+1)
                raise ValueError("Oversize message")
            result = session.dispatch(json.loads(raw.decode("utf-8")))
        except (ValueError, RecursionError):
            result = dict(jsonrpc="2.0", id=None, error=dict(code=-32700, message="Invalid JSON"))
        if result is not None:
            sink.write((json.dumps(result, separators=(",", ":")) + "\n").encode("ascii"))
            sink.flush()


def dispatch(root, queue, mode, limit, task_id, image, report, qwen=False):
    """Only one inference per store, including across different runs and transports."""
    from production import lock
    with lock(root, "inference"):
        if mode == "opencode":
            from opencode_review import OpenCode
            endpoint = OpenCode(root)
            model = endpoint.model.split("/", 1)[1].partition("#")[0].split("/")[-1].lower()
            if model.startswith("qwen"):
                mode = "qwen"
            elif qwen:
                raise ValueError("Select a Qwen model for this run")
        else:
            endpoint = Endpoint()
        for _ in range(limit):
            item = claim(queue, root, mode, task_id, image)
            if not item:
                report(compact({"status": "empty"}))
                return
            report(compact(request_one(queue, endpoint, item)))


def commands(args, root, queue):
    if args.mode == "mcp":
        serve(Session(root, queue, args.image), sys.stdin.buffer, sys.stdout.buffer)
        return
    if args.mode in ("api", "opencode"):
        if not args.send or not 1 <= args.limit <= 1000 or (args.id and args.limit != 1):
            raise ValueError("Specify --send with a finite limit")
        dispatch(root, queue, args.mode, args.limit, args.id, args.image, lambda s: print(s, flush=True))
        return
    if args.mode == "preview":
        task = next_task(queue, args.id)
        data = {"status": "empty"}
        if task:
            messages = prompt(task)
            data = packet(task, messages)
            data["reserve_tokens"] = estimate(messages)
            data["photo_available"] = bool(task.get("photo"))
    elif args.mode == "claim":
        item = claim(queue, root, "local", args.id, args.image)
        data = {"status": "empty"}
        if item:
            task, messages, image = item
            data = packet(task, messages)
            if image:
                folder = root / "previews"
                folder.mkdir(exist_ok=True)
                path = folder / (sha256(image).hexdigest() + ".jpg")
                path.write_bytes(image)
                path.with_suffix(".json").write_text(compact(task["photo"]), encoding="utf-8")
                data["preview_file"] = str(path)
    else:
        if args.tokens is not None and args.tokens <= 0:
            raise ValueError("Expected positive usage")
        data = receipt(queue.submit(args.lease, args.choice, tokens=args.tokens))
    print(compact(data))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"))
    parser.add_argument("--run", required=True)
    subs = parser.add_subparsers(dest="mode", required=True)
    for mode in ("preview", "claim", "api", "opencode", "mcp", "submit"):
        cmd = subs.add_parser(mode, allow_abbrev=False)
        if mode in ("preview", "claim", "api", "opencode"):
            cmd.add_argument("--id", help="Specific pending task")
        if mode in ("claim", "api", "opencode", "mcp"):
            cmd.add_argument("--image", action="store_true", help="Allow a verified cached thumbnail")
        if mode in ("api", "opencode"):
            cmd.add_argument("--send", required=True, action="store_true", help="Send to the configured service")
            cmd.add_argument("--limit", type=int, default=1, help="Maximum requests, 1 to 1000")
        if mode == "submit":
            cmd.add_argument("lease")
            cmd.add_argument("choice")
            cmd.add_argument("--tokens", type=int, help="Known total usage from a local review")
    args = parser.parse_args(argv)
    if not args.store:
        parser.error("Specify --store or set JH_WORLD_STORE")
    root = args.store.expanduser().resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Use a private store outside the repository")
    try:
        commands(args, root, review_queue.Queue(root, args.run))
    except review_queue.BudgetError:
        parser.exit(1, "Review budget reached. Check run statistics.\n")
    except (ValueError, OSError, sqlite3.Error):
        parser.exit(1, "Review stopped. Check task, lease, store and API configuration.\n")


if __name__ == "__main__":
    main()
