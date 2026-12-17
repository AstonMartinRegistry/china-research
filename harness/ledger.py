"""Lead ledger: every lead a team worked on, so no lead is chased forever or proposed again once closed."""
from __future__ import annotations

import json
import re
from pathlib import Path


def key(s: str) -> str:
    return re.sub(r"\W+", " ", str(s).lower()).strip()


def load(path: Path) -> list[dict]:
    return json.loads(path.read_text()) if path.exists() else []


def save(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=1, ensure_ascii=False))


def find(rows: list[dict], lead: dict) -> dict | None:
    k, url = key(lead.get("lead", "")), str(lead.get("url") or "").rstrip("/")
    return next((r for r in rows if r["key"] == k or (url and r["url"] == url)), None)


def record(rows: list[dict], lead: dict, version: int, stage: str, receipt: dict, cap: int) -> dict:
    """Add this round's result. A lead closes when verified, when killed with a performed check, or at the cap."""
    r = find(rows, lead)
    if r is None:
        r = {"key": key(lead["lead"]), "lead": lead["lead"], "url": str(lead.get("url") or "").rstrip("/"),
             "visits": [], "status": "open", "reason": ""}
        rows.append(r)
    if version not in r["visits"]:
        r["visits"].append(version)
    if stage == "verified" and receipt.get("verified"):
        r["status"], r["reason"] = "closed", "verified"
    elif stage == "dead" and receipt.get("performed", 0) >= 1:
        r["status"], r["reason"] = "closed", str(lead.get("evidence") or "dead")[:300]
    elif len(r["visits"]) >= cap:
        r["status"], r["reason"] = "closed", f"{len(r['visits'])} rounds without a result"
    return r


def text(rows: list[dict], limit: int = 5000) -> str:
    out = "\n".join(f"- [{r['status']}] {r['lead'][:100]}: {r['reason'][:120]}" for r in reversed(rows))
    return out[:limit] or "(empty)"
