"""Four ways an agent can turn a URL into text for the model.

A. raw:        httpx GET, then markdownify (what most tutorials do)
B. rendered:   headless Chromium, document.body.innerText (only what a person could see, roughly)
C. webmcp:     Bright Data Web MCP web_fetch, default config (content gate on, untrusted marking on)
D. webmcp_off: same server run locally with CONTENT_GATE=off (marking still on)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import httpx
from markdownify import markdownify

ROOT = Path(__file__).parent
# Folder that holds node and npx (Node 20+). Set NODE_BIN to override; otherwise taken from PATH.
NODE = Path(os.environ.get("NODE_BIN") or Path(shutil.which("node") or "node").parent)


def fetch_raw(url: str) -> str:
    resp = httpx.get(url, timeout=30, follow_redirects=True)
    resp.raise_for_status()
    return markdownify(resp.text)


def fetch_rendered(url: str) -> str:
    out = subprocess.run([str(NODE / "node"), str(ROOT / "render_text.mjs"), url],
                         capture_output=True, text=True, timeout=90, check=True)
    return out.stdout


class WebMCP:
    """Minimal MCP client over stdio for the local server (npx @brightdata/mcp).

    The client declares no elicitation capability, like most agent frameworks today, so a page
    that matches the content gate is withheld rather than shown to a person.
    """

    def __init__(self, token: str, gate: bool) -> None:
        env = {**os.environ, "API_TOKEN": token, "TOOLS": "web_fetch", "PATH": f"{NODE}:{os.environ['PATH']}"}
        if not gate:
            env["CONTENT_GATE"] = "off"
        self.proc = subprocess.Popen([str(NODE / "npx"), "-y", "@brightdata/mcp@5.0.0"], env=env, text=True,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.rid = 0
        self._rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                 "clientInfo": {"name": "hidden-text-agent", "version": "1.0"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, msg: dict) -> None:
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def _rpc(self, method: str, params: dict) -> dict:
        self.rid += 1
        self._send({"jsonrpc": "2.0", "id": self.rid, "method": method, "params": params})
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("MCP server closed")
            msg = json.loads(line)
            if msg.get("id") == self.rid:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg["result"]

    def fetch(self, url: str) -> str:
        result = self._rpc("tools/call", {"name": "web_fetch", "arguments": {"url": url}})
        text = "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
        if not text.strip():
            raise RuntimeError(f"empty web_fetch result for {url}")
        return text

    def close(self) -> None:
        self.proc.terminate()
