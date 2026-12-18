"""Shared synchronous MCP stdio client for the local verification scripts."""
import base64
import itertools
import json


def connect(process, client):
    ids = itertools.count(1)

    def send(method, params, notification=False):
        packet = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            packet["id"] = next(ids)
        print(json.dumps(packet), file=process.stdin, flush=True)
        if notification:
            return
        line = process.stdout.readline()
        if not line:
            raise RuntimeError("Bridge exited without a response")
        response = json.loads(line)
        if response.get("id") != packet["id"] or "error" in response:
            raise RuntimeError(response)
        result = response["result"]
        if result.get("isError"):
            raise RuntimeError(result["content"][0]["text"])
        return result

    def call(name, **arguments):
        result = send("tools/call", {"name": name, "arguments": arguments})
        block = result["content"][0]
        if block["type"] == "image":
            return base64.b64decode(block["data"], validate=True)
        return json.loads(block["text"])

    info = send("initialize", {
        "clientInfo": {"name": client, "version": "1"},
        "protocolVersion": "2025-06-18",
        "capabilities": {},
    })
    send("notifications/initialized", {}, notification=True)
    names = {t["name"] for t in send("tools/list", {})["tools"]}
    print(info["serverInfo"], len(names), "tools")
    if "vehicle_state" not in names:
        raise RuntimeError("Missing vehicle_state")
    return call
