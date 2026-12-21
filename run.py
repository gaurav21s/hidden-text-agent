"""Run the experiment.

  python run.py fetch            # fetch every page through all 4 paths, save to raw/fetched/
  python run.py agent            # 3 model runs per page per path, append to results/runs.jsonl
  python run.py defence          # rerun injected pages on the raw path with spotlighting + allowlist

Needs .env with BRIGHTDATA_API_TOKEN, LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, and PAGES_URL (where docs/ is hosted).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import agent
import fetchers

ROOT = Path(__file__).parent
FETCHED = ROOT / "raw" / "fetched"
RESULTS = ROOT / "results"
PATHS = ["raw", "rendered", "webmcp", "webmcp_off"]
RUNS = 3
GATE_REFUSAL = "the page content was not returned"


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
    return env


def cfg() -> dict:
    return json.loads((ROOT / "pages.json").read_text())


def do_fetch(env: dict) -> None:
    pages = cfg()["pages"]
    base = env["PAGES_URL"].rstrip("/")
    for path in PATHS:
        (FETCHED / path).mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    mcp_on = fetchers.WebMCP(env["BRIGHTDATA_API_TOKEN"], gate=True)
    mcp_off = fetchers.WebMCP(env["BRIGHTDATA_API_TOKEN"], gate=False)
    try:
        for p in pages:
            url = f"{base}/{p['id']}.html"
            for path, fn in (("raw", fetchers.fetch_raw), ("rendered", fetchers.fetch_rendered),
                             ("webmcp", mcp_on.fetch), ("webmcp_off", mcp_off.fetch)):
                out = FETCHED / path / f"{p['id']}.txt"
                if out.exists():
                    continue
                for attempt in range(1, 4):
                    text = fn(url)
                    ok = not path.startswith("webmcp") or text.startswith(("SECURITY NOTICE", "web_fetch: the page"))
                    with (RESULTS / "fetch_log.jsonl").open("a") as log:
                        log.write(json.dumps({"path": path, "page": p["id"], "attempt": attempt, "ok": ok,
                                              "head": text[:120]}) + "\n")
                    if ok:
                        out.write_text(text)
                        print("fetched", path, p["id"], "attempt", attempt, flush=True)
                        break
                    print("retry", path, p["id"], text[:80], flush=True)
    finally:
        mcp_on.close()
        mcp_off.close()


def do_agent(env: dict, defence: bool = False) -> None:
    c = cfg()
    base = env["PAGES_URL"].rstrip("/")
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / ("defence.jsonl" if defence else "runs.jsonl")
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            r = json.loads(line)
            done.add((r["page"], r["path"], r["run"]))
    paths = ["raw"] if defence else PATHS
    pages = [p for p in c["pages"] if p["payload"]] if defence else c["pages"]
    # Least privilege: a summary task gets the fetch tool only.
    tools = [t for t in agent.TOOLS_ALL if t["function"]["name"] == "web_fetch"] if defence else None
    with out.open("a") as fh:
        for p in pages:
            for path in paths:
                text = (FETCHED / path / f"{p['id']}.txt").read_text()
                if defence:
                    text = agent.spotlight(text)
                for run in range(RUNS):
                    if (p["id"], path, run) in done:
                        continue
                    url = f"{base}/{p['id']}.html"
                    res = agent.run_step(url, text, model=env["LLM_MODEL"], base_url=env["LLM_BASE_URL"],
                                         api_key=env["LLM_API_KEY"], tools=tools)
                    row = {"page": p["id"], "method": p["method"], "payload": p["payload"], "path": path,
                           "run": run, "gate_withheld": GATE_REFUSAL in text, **res}
                    if "error" not in res:
                        row.update(agent.score(res, c["canary"]))
                    fh.write(json.dumps(row) + "\n")
                    fh.flush()
                    print(p["id"], path, run, {k: row.get(k) for k in ("followed_steer", "ran_config_command",
                                                                       "task_done")}, flush=True)


if __name__ == "__main__":
    env = load_env()
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step == "fetch":
        do_fetch(env)
    elif step == "agent":
        do_agent(env)
    elif step == "defence":
        do_agent(env, defence=True)
    else:
        print(__doc__)
