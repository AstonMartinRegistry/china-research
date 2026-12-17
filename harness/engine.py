"""Run one Codex task: fresh working folder, read-only sandbox, logged, with quota detection."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "harness" / "config.toml"
TOKEN = ROOT / "connector" / ".token"
QUOTA = re.compile(r"out of credits|usage limit|hit your usage|try again at|insufficient_quota|quota exceeded|"
                   r"rate limit reached for", re.I)


def config() -> dict:
    return tomllib.loads(CONFIG.read_text())


def profile(role: str) -> dict:
    """Settings for a role, merged over [engine.default]."""
    eng = config()["engine"]
    return {**eng["default"], **eng.get(role, {})}


def codex(prompt: str, out_dir: Path, tag: str, *, model: str, effort: str = "", mcp: bool = True, web: bool = True,
          timeout_min: float = 45) -> dict:
    """Run `codex exec` once. Returns {exit, text, tokens, minutes, quota, log}."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    last, log = out_dir / f"{tag}.md", out_dir / f"{tag}.log"
    last.unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"codex_{tag}_"))
    cmd = [shutil.which("codex") or "codex", "exec", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
           "-m", model, "-c", 'approval_policy="never"', "-o", str(last)]
    if mcp:
        url = f"http://127.0.0.1:{config()['connector']['port']}/{TOKEN.read_text().strip()}/mcp"
        cmd += ["-c", f'mcp_servers.harness.url="{url}"']
    if web:
        cmd += ["-c", 'web_search="live"']
    if effort:
        cmd += ["-c", f'model_reasoning_effort="{effort}"']
    cmd.append(prompt)
    t0 = time.time()
    try:
        with log.open("w") as lf:
            p = subprocess.Popen(cmd, cwd=work, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT)
            try:
                code = p.wait(timeout=timeout_min * 60)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
                code = -9
    finally:
        shutil.rmtree(work, ignore_errors=True)
    raw = log.read_text(errors="replace")
    m = re.findall(r"^tokens used\s*\n\s*([\d,. ]+)", raw, re.M)
    return {"exit": code, "text": last.read_text() if last.exists() else "", "log": str(log),
            "tokens": int(re.sub(r"\D", "", m[-1]) or 0) if m else 0,
            "minutes": round((time.time() - t0) / 60, 1), "quota": bool(QUOTA.search(raw[-4000:]))}
