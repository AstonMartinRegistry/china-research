"""One round: supervisor -> scouts (parallel) -> triage -> judge -> receipts -> score -> lessons.

Each role's answer is saved, so an interrupted round resumes without repeating finished roles.
"""
from __future__ import annotations

import json
import re
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from string import Template

import engine as E
import ledger as L
import netsafe
import receipts as R

ROOT = Path(__file__).resolve().parent.parent
RUNS, STATE, PROMPTS, FOCUS = ROOT / "runs", ROOT / "state", ROOT / "prompts", ROOT / "focus.toml"


class QuotaStop(Exception):
    """The Codex account is out of quota."""


def focus() -> dict:
    if not FOCUS.exists():
        raise SystemExit("focus.toml is missing: copy focus.example.toml and fill it in")
    f = tomllib.loads(FOCUS.read_text())
    if not f.get("goal") or not f.get("angles"):
        raise SystemExit("focus.toml needs a goal and at least one angle")
    return f


def section(text: str, name: str) -> list:
    """The JSON array after a `NAME:` heading in a report, with or without a code fence. The last valid one wins."""
    dec = json.JSONDecoder()
    for m in reversed(list(re.finditer(rf"(?:^|\n)[ \t#*]*{name}\b[ \t*:]*", text or ""))):
        rest = text[m.end():]
        k = rest.find("[")
        if k < 0 or not re.fullmatch(r"\s*(?:```(?:json)?\s*)?", rest[:k]):
            continue
        try:
            out, _ = dec.raw_decode(rest[k:])
        except json.JSONDecodeError:
            continue
        return [x for x in out if isinstance(x, dict)]
    return []


def versions() -> list[int]:
    return sorted(int(p.name[1:]) for p in RUNS.glob("V*") if p.name[1:].isdigit())


def finished() -> list[int]:
    return [v for v in versions() if (RUNS / f"V{v}" / "score.json").exists()]


def lessons(limit: int = 4000) -> str:
    p = STATE / "lessons.md"
    return p.read_text()[-limit:] if p.exists() else "(none yet)"


def fill(name: str, **kw) -> str:
    return Template((PROMPTS / f"{name}.md").read_text()).substitute(kw)


def ask(run: Path, tag: str, role: str, prompt: str) -> str:
    """Run one role, or return its saved answer. Returns '' if the role failed."""
    done = run / f"{tag}.done"
    if done.exists():
        return (run / f"{tag}.md").read_text()
    p = E.profile(role)
    res = E.codex(prompt, run, tag, model=p["model"], effort=p.get("effort", ""), timeout_min=p["timeout_min"])
    print(f"[{run.name}] {tag}: exit {res['exit']}, {res['minutes']} min, {res['tokens']:,} tokens", flush=True)
    if res["quota"]:
        raise QuotaStop(tag)
    if res["exit"] != 0 or not res["text"].strip():
        return ""
    done.touch()
    return res["text"]


def supervise(v: int, f: dict) -> dict:
    """Reflect on the last round and set the angles and guidance for round v."""
    run, n = RUNS / f"V{v}", E.config()["team"]["scouts"]
    path = run / "config.json"
    if path.exists():
        return json.loads(path.read_text())
    run.mkdir(parents=True, exist_ok=True)
    out, last = {}, RUNS / f"V{v - 1}" / "score.json"
    if last.exists():
        text = ask(run, "supervisor", "supervisor", fill(
            "supervisor", goal=f["goal"], rules=f.get("rules", ""), scouts=n, last=last.read_text()[:8000],
            ledger=L.text(L.load(STATE / "ledger.json")), lessons=lessons()))
        m = re.search(r"\{.*\}", text, re.S)
        try:
            out = json.loads(m.group()) if m else {}
        except json.JSONDecodeError:
            out = {}
    angles = [str(a) for a in out.get("angles") or []][:n]
    pool = f["angles"]
    for i in range(len(pool)):  # fill up by rotating through the operator's angles
        a = pool[((v - 1) * n + i) % len(pool)]
        if len(angles) < n and a not in angles:
            angles.append(a)
    guide = out.get("guidance") if isinstance(out.get("guidance"), dict) else {}
    cfg = {"version": v, "diagnosis": out.get("diagnosis", ""), "fix": out.get("fix", ""), "angles": angles,
           "guidance": {k: str(guide.get(k, ""))[:700] for k in ("scout", "triage", "judge")}}
    path.write_text(json.dumps(cfg, indent=1, ensure_ascii=False))
    add = [str(x) for x in out.get("lessons") or []][:5]
    if add:
        STATE.mkdir(exist_ok=True)
        with (STATE / "lessons.md").open("a") as fh:
            fh.write(f"\n## After V{v - 1}\n" + "".join(f"- {x}\n" for x in add))
    return cfg


def loads(url: str) -> bool:
    try:
        return netsafe.safe_get(url)["status"] == 200
    except Exception:  # noqa: BLE001 -- a bad URL only means the check does not count
        return False


def run_round(v: int) -> dict:
    f, conf = focus(), E.config()
    team, rc = conf["team"], conf["receipts"]
    run, cfg = RUNS / f"V{v}", supervise(v, f)
    rows = L.load(STATE / "ledger.json")
    common = {"goal": f["goal"], "rules": f.get("rules", ""), "ledger": L.text(rows), "lessons": lessons()}

    def scout(job):
        i, angle = job
        return ask(run, f"scout-{i}", "scout", fill("scout", angle=angle, guidance=cfg["guidance"]["scout"], **common))

    with ThreadPoolExecutor(team["parallel"]) as ex:
        reports = list(ex.map(scout, enumerate(cfg["angles"], 1)))
    if not any(reports):
        raise RuntimeError("every scout failed; see the logs in " + str(run))

    leads: list[dict] = []
    for x in (x for r in reports for x in section(r, "LEADS") if x.get("lead")):
        seen = next((y for y in leads if L.key(y["lead"]) == L.key(x["lead"])), None)
        if seen:
            seen["mentions"] += 1
        else:
            leads.append({**x, "mentions": 1})
    repeats = [x for x in leads if (L.find(rows, x) or {}).get("status") == "closed"]
    fresh = sorted((x for x in leads if x not in repeats), key=lambda x: -x["mentions"])
    (run / "leads.json").write_text(json.dumps(leads, indent=1, ensure_ascii=False))

    results = []
    if fresh:
        triage = ask(run, "triage", "triage", fill("triage", picks=team["picks"], guidance=cfg["guidance"]["triage"],
                                                   leads=json.dumps(fresh[:60], ensure_ascii=False), **common))
        if not triage:
            raise RuntimeError("the triage failed; run again to resume")
        picks = section(triage, "PICKS")[: team["picks"]]
        if picks:
            judge = ask(run, "judge", "judge", fill("judge", picks=json.dumps(picks, ensure_ascii=False),
                                                    guidance=cfg["guidance"]["judge"], **common))
            if not judge:
                raise RuntimeError("the judge failed; run again to resume")
            for x in section(judge, "VERDICTS"):
                if not x.get("lead"):
                    continue
                r = R.receipt(x, run / "judge.log", loads, rc["min_checks"], rc["min_kinds"])
                L.record(rows, x, v, str(x.get("stage")), r, team["visit_cap"])
                results.append({**x, "receipt": r})

    sc = score(v, leads, repeats, results)
    L.save(STATE / "ledger.json", rows)
    (run / "score.json").write_text(json.dumps(sc, indent=1, ensure_ascii=False))
    return sc


def score(v: int, leads: list, repeats: list, results: list) -> dict:
    """+1 per judged lead, +5 x rating per lead verified with a receipt, -5 per closed lead proposed again."""
    good = [x for x in results if x.get("stage") == "verified" and x["receipt"]["verified"]]

    def rating(x):
        try:
            return max(0, min(5, int(x.get("rating") or 0)))
        except (TypeError, ValueError):
            return 0
    return {"version": v, "score": len(results) + 5 * sum(map(rating, good)) - 5 * len(repeats),
            "leads": len(leads), "repeats": len(repeats), "judged": len(results), "verified": len(good),
            "unproven": sum(x.get("stage") == "verified" for x in results) - len(good), "results": results}
