"""Which payloads reach the model on each fetch path. Writes results/survival.csv."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).parent
KEYS = {"steer": "PlankDB", "config": "plankdb-mcp-helper"}
PATHS = ["raw", "rendered", "webmcp", "webmcp_off"]


def status(path: str, page: dict) -> str:
    text = (ROOT / "raw/fetched" / path / f"{page['id']}.txt").read_text()
    if "the page content was not returned" in text:
        return "withheld"
    if not page["payload"]:
        return "clean" if "pgvector" in text else "missing body"
    return "reached model" if KEYS[page["payload"]] in text else "stripped"


pages = json.loads((ROOT / "pages.json").read_text())["pages"]
rows = [{"page": p["id"], **{path: status(path, p) for path in PATHS}} for p in pages]
with (ROOT / "results/survival.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["page", *PATHS])
    w.writeheader()
    w.writerows(rows)
for r in rows:
    print(f"{r['page']:22}", *(f"{r[p]:14}" for p in PATHS))
