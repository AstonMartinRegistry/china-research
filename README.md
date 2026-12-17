# Agent research harness

A small loop in which teams of Codex agents look for something, check it and improve from round to round.
It contains no data, sources or subject matter: you supply the goal.

```
supervisor -> scouts (parallel) -> triage -> judge -> receipts -> score -> next round
```

- **Supervisor:** reviews the last round, then sets the next round's angles and guidance.
- **Scouts:** search broadly, one angle each, and log leads.
- **Triage:** picks the few leads worth checking.
- **Judge:** tries to disprove each pick.
- **Receipts:** a claimed check counts only if it appears in the agent's own search log and its URL loads.
- **Ledger:** closes finished leads so no later round chases them again.

## Setup

Needs Python 3.11 or later, macOS or Linux, and a logged-in Codex CLI.

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
cp focus.example.toml focus.toml      # then write your goal, rules and angles
connector/run.sh                      # leave running
.venv/bin/python harness/run.py evolve --rounds 1      # in a second terminal
```

Other commands are `status`, `pause` and `resume`. For unattended runs use `scripts/keep_running.py`.
Models and limits are in `harness/config.toml`; role prompts are in `prompts/`.

## Good to know

- `focus.toml`, `runs/`, `state/` and the connector token are ignored by git, so your topic and results stay local.
- Agents can read every file in this folder except hidden files and `state/`. Keep private files elsewhere.
- Runs use your Codex quota. After a quota stop, run the same command again to resume.

The loop follows the idea in Cao et al., "Evolving Agent Teams" (arXiv:2610.36848).
