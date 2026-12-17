"""Receipts: an agent's claimed check counts only if the engine can confirm it.

A check counts as performed when its query appears in the agent's own search log. Its URL must also load.
"""
from __future__ import annotations

import re
from pathlib import Path

SEARCH = re.compile(r"^web search:\s*(.+?)\s*$", re.M)


def words(s: str) -> set[str]:
    return {w for w in re.findall(r"\w+", str(s).lower()) if len(w) > 2}


def searches(log: str | Path) -> list[str]:
    try:
        return SEARCH.findall(Path(log).read_text(errors="replace"))
    except OSError:
        return []


def performed(query: str, done: list[str]) -> bool:
    """Most of the query's words occur together in one search the agent ran."""
    want = words(query)
    return bool(want) and any(len(want & words(q)) >= max(1, round(0.6 * len(want))) for q in done)


def receipt(row: dict, log: str | Path, loads, min_checks: int = 3, min_kinds: int = 2) -> dict:
    """`loads(url) -> bool` fetches a URL. Returns what was claimed, what was confirmed, and the result."""
    done = searches(log)
    claimed = [c for c in row.get("checks") or [] if isinstance(c, dict)]
    ran = [c for c in claimed if performed(c.get("query", ""), done)]
    kinds = {str(c.get("kind", "")).strip().lower() for c in ran} - {""}
    ok = sum(bool(loads(str(c.get("url") or ""))) for c in ran)
    return {"claimed": len(claimed), "performed": len(ran), "kinds": sorted(kinds), "urls_ok": ok,
            "verified": len(ran) >= min_checks and len(kinds) >= min_kinds and ok >= min(2, min_checks)}
