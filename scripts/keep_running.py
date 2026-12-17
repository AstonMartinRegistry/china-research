"""Keep the loop going unattended: starts the connector if it is down and waits out quota stops.

    nohup .venv/bin/python -u scripts/keep_running.py >> state/keeper.log 2>&1 &
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
import run as H  # noqa: E402

CHECK, QUOTA_WAIT, ERROR_WAIT = 60, 30 * 60, 10 * 60


def main() -> None:
    while True:
        if H.PAUSE.exists():
            time.sleep(CHECK)
            continue
        if not H.connector_up():
            subprocess.Popen([str(ROOT / "connector" / "run.sh")], start_new_session=True)
            time.sleep(10)
        code = subprocess.run([sys.executable, str(ROOT / "harness" / "run.py"), "evolve"], cwd=ROOT).returncode
        time.sleep({0: 1, 75: QUOTA_WAIT}.get(code, ERROR_WAIT))


if __name__ == "__main__":
    main()
