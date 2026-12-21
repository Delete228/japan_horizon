# SPDX-License-Identifier: GPL-3.0-only
"""Optional OpenCode 2.x transport. The local queue owns all map writes."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


# Space for the agent wrapper and reasoning, in addition to the prompt estimate.
EXTRA_RESERVE = 4096
AGENT = "map-review"


def config(system, model, brief=False, *, structured=False):
    deny = [dict(action="*", resource="*", effect="deny")]
    description = "Proposes a bounded map edit" if structured else "Chooses one value for a map review"
    agent = dict(description=description, mode="primary",
                 system=system+" Use no tools.", permissions=deny)
    provider, name = model.split("/", 1)
    name = name.split("#", 1)[0]
    settings = dict(agents={AGENT: agent}, permissions=deny)
    if brief or structured:
        body = dict(temperature=0, max_tokens=384 if structured else 64)
        if "qwen" in name.lower():
            body["chat_template_kwargs"] = {"enable_thinking": False}
        settings["providers"] = {provider: dict(models={name: dict(body=body)})}
    return settings


def parse(output):
    """Require a single completed generation. Ignore hidden reasoning."""
    text, usage, started, done = [], None, False, False
    for line in output.splitlines():
        event = json.loads(line)
        kind, part = event["type"], event["part"]
        if kind == "step_start" and not started:
            started = True
        elif not started or done:
            raise ValueError("Unexpected OpenCode event order")
        elif kind == "text":
            text.append(part["text"])
        elif kind == "step_finish" and part["reason"] == "stop":
            done = True
            tokens = part.get("tokens") or {}
            cache = tokens.get("cache") or {}
            counts = [tokens.get("input"), tokens.get("output"), tokens.get("reasoning", 0),
                      cache.get("read", 0), cache.get("write", 0)]
            if all(type(n) is int and n >= 0 for n in counts) and sum(counts):
                usage = {"total_tokens": sum(counts)}
        elif kind != "reasoning":
            raise ValueError("Unexpected tool or incomplete generation")
    if not done or len(text) != 1:
        raise ValueError("Expected one completed OpenCode answer")
    return dict(choices=[dict(message=dict(content=text[0]), finish_reason="stop")], usage=usage)


def settings(root):
    """Read the worker selection without starting or requiring the CLI."""
    model = os.getenv("JH_REVIEW_OPENCODE_MODEL", "")
    if not model and root:
        path = root / "automation" / "qwen-model.txt"
        if path.is_file():
            model = path.read_text(encoding="utf-8").strip()
    return model, os.getenv("JH_REVIEW_BRIEF") == "1"


class OpenCode:
    def __init__(self, root=None):
        self.model, self.brief = settings(root)
        self.exe = shutil.which(os.getenv("JH_OPENCODE_BIN", "opencode"))
        if not self.exe and not os.getenv("JH_OPENCODE_BIN") and sys.platform == "darwin":
            self.exe = shutil.which("/Applications/OpenCode.app/Contents/Resources/opencode-cli")
        if not self.exe or not re.fullmatch(r"[\w.-]+/[\w.:/#-]+", self.model):
            raise ValueError("Set JH_REVIEW_OPENCODE_MODEL and check JH_OPENCODE_BIN")

    def post(self, messages, photo, *, structured=False):
        system, question = messages
        with TemporaryDirectory(prefix="map-review-") as tmp:
            # No repository instructions, project MCP configuration, lease or owner ID.
            cwd = Path(tmp).resolve()
            (cwd/"opencode.jsonc").write_text(json.dumps(config(system, self.model, self.brief, structured=structured)), encoding="utf-8")
            command = [self.exe, "run", "--standalone", "--archived", "--format", "json",
                       "--agent", AGENT, "--model", self.model, "--title", "Map review"]
            if photo:
                (cwd/"preview.jpg").write_bytes(photo)
                command.extend(["--file", "preview.jpg"])
            command.extend(["--", question])
            env = {k:v for k,v in os.environ.items() if not k.startswith(("JH_", "OPENCODE_CONFIG"))}
            try:
                result = subprocess.run(command, cwd=cwd, env=env, timeout=210, check=True,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL)
            except subprocess.SubprocessError:
                raise ValueError("OpenCode process failed") from None
            if len(result.stdout) > 256*1024:
                raise ValueError("Unexpected response size")
            return parse(result.stdout)
