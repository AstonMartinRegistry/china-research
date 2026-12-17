#!/usr/bin/env python3
"""Command line: evolve [--rounds N] | status | pause | resume. Exit code 75 means the Codex quota ran out."""
from __future__ import annotations

import argparse
import fcntl
import json
import socket
import sys

import engine as E
import team as T

PAUSE = T.STATE / "PAUSE"


def connector_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", E.config()["connector"]["port"]), timeout=5):
            return True
    except OSError:
        return False


def evolve(rounds: int) -> int:
    T.STATE.mkdir(exist_ok=True)
    lock = (T.STATE / "run.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("another run is already active")
    T.focus()
    for _ in range(rounds):
        if PAUSE.exists():
            print("paused")
            break
        if not connector_up():
            sys.exit("the connector is down: start connector/run.sh")
        v = max(T.finished(), default=0) + 1
        try:
            s = T.run_round(v)
        except T.QuotaStop as e:
            print(f"V{v} stopped at {e}: out of quota; run again later to resume")
            return 75
        print(f"V{v}: score {s['score']}, {s['leads']} leads, {s['judged']} judged, {s['verified']} verified")
    return 0


def status() -> int:
    for v in T.versions():
        p = T.RUNS / f"V{v}" / "score.json"
        s = json.loads(p.read_text()) if p.exists() else None
        print(f"V{v}: " + (f"score {s['score']}, verified {s['verified']}" if s else "unfinished"))
    print("paused" if PAUSE.exists() else "not paused", "| connector", "up" if connector_up() else "down")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("evolve").add_argument("--rounds", type=int, default=1)
    for c in ("status", "pause", "resume"):
        sub.add_parser(c)
    a = ap.parse_args()
    if a.cmd == "evolve":
        return evolve(a.rounds)
    if a.cmd == "status":
        return status()
    T.STATE.mkdir(exist_ok=True)
    PAUSE.touch() if a.cmd == "pause" else PAUSE.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
