"""Which files the agents may read: inside the repository, and nothing hidden."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HIDDEN = {"__pycache__", "state"}


def hidden(name: str) -> bool:
    return name.startswith(".") or name in HIDDEN


def safe(rel: str, root: Path = ROOT) -> Path:
    root = root.resolve()
    p = (root / (rel or ".")).resolve()
    if p != root and root not in p.parents:
        raise ValueError("path is outside the repository")
    if any(hidden(x) for x in p.relative_to(root).parts):
        raise ValueError("path is not readable through this connector")
    return p
