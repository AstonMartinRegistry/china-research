import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "connector")]
import ledger as L  # noqa: E402
import netsafe  # noqa: E402
import paths  # noqa: E402
import receipts as R  # noqa: E402
import team as T  # noqa: E402

CHECKS = [{"kind": k, "query": f"alpha {k} query", "url": f"https://example.org/{k}"} for k in ("one", "two", "three")]


class Parts(unittest.TestCase):
    def test_section(self):
        self.assertEqual(T.section('x\n## LEADS:\n```json\n[{"lead": "a"}]\n```\nEND: [1]', "LEADS"), [{"lead": "a"}])
        self.assertEqual(T.section("LEADS: none [x]", "LEADS"), [])

    def test_receipt_needs_performed_checks(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "log"
            log.write_text("".join(f"web search: {c['query']}\n" for c in CHECKS))
            self.assertTrue(R.receipt({"checks": CHECKS}, log, lambda u: True)["verified"])
            self.assertFalse(R.receipt({"checks": CHECKS}, log, lambda u: False)["verified"])
            log.write_text("web search: something else\n")
            self.assertEqual(R.receipt({"checks": CHECKS}, log, lambda u: True)["performed"], 0)

    def test_ledger_closing(self):
        rows = []
        x = {"lead": "Lead A", "url": "https://example.org/a/"}
        self.assertEqual(L.record(rows, x, 1, "dead", {"performed": 0}, 2)["status"], "open")
        self.assertEqual(L.record(rows, {"lead": "lead a"}, 2, "follow-up", {}, 2)["status"], "closed")
        self.assertEqual(len(rows), 1)

    def test_connector_paths(self):
        self.assertEqual(paths.safe("README.md"), ROOT / "README.md")
        for bad in ("../x", "/etc/passwd", "state/ledger.json", "connector/.token", ".git/config"):
            with self.assertRaises(ValueError):
                paths.safe(bad)

    def test_local_urls_refused(self):
        with self.assertRaises(netsafe.UnsafeURL):
            netsafe.safe_get("http://127.0.0.1:3917/x")


class Loop(unittest.TestCase):
    """Two full rounds with a stand-in for Codex."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "focus.toml").write_text('goal = "g"\nangles = ["a1", "a2"]\n')
        self.calls = []
        for p in (mock.patch.multiple(T, RUNS=d / "runs", STATE=d / "state", FOCUS=d / "focus.toml"),
                  mock.patch.object(T.E, "codex", self.codex), mock.patch.object(T, "loads", lambda u: True),
                  mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.quota_at = None

    def codex(self, prompt, out, tag, **kw):
        self.calls.append((out.name, tag))
        row = {"lead": "Lead A", "url": "https://example.org/a"}
        text = {"scout": "LEADS: " + json.dumps([row]), "triage": "PICKS: " + json.dumps([row]),
                "judge": "VERDICTS: " + json.dumps([{**row, "stage": "verified", "rating": 4, "checks": CHECKS}]),
                "supervisor": json.dumps({"angles": ["new"], "guidance": {"scout": "wider"}, "lessons": ["l1"]}),
                }[tag.split("-")[0]]
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{tag}.md").write_text(text)
        (out / f"{tag}.log").write_text("".join(f"web search: {c['query']}\n" for c in CHECKS))
        return {"exit": 0, "text": text, "tokens": 1, "minutes": 0, "quota": tag == self.quota_at, "log": ""}

    def test_rounds(self):
        one = T.run_round(1)
        self.assertEqual((one["score"], one["verified"]), (21, 1))
        two = T.run_round(2)  # the same lead is now closed, so proposing it again only costs points
        self.assertEqual((two["score"], two["repeats"], two["judged"]), (-5, 1, 0))
        cfg = json.loads((T.RUNS / "V2" / "config.json").read_text())
        self.assertEqual((cfg["angles"][0], cfg["guidance"]["scout"]), ("new", "wider"))
        self.assertIn("l1", T.lessons())

    def test_quota_stop_resumes(self):
        self.quota_at = "judge"
        with self.assertRaises(T.QuotaStop):
            T.run_round(1)
        self.assertEqual(T.finished(), [])
        self.quota_at, self.calls = None, []
        T.run_round(1)
        self.assertEqual(self.calls, [("V1", "judge")])


if __name__ == "__main__":
    unittest.main()
