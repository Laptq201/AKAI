#!/usr/bin/env python3
"""Contract tests: the three files must agree, and the exit code must follow the verdict.

Run: python3 tools/akai/tests/test_contract.py
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
AKAI = HERE.parent / "akai.py"
ROOT = HERE.parents[2]                          # .../AKAI
FIXTURES = HERE / "fixtures/repo"
PLAN = ROOT / "PLAN"
EXIT = {"ok": 0, "warn": 1, "block": 2, "error": 3}

spec = importlib.util.spec_from_file_location("akai_tool", AKAI)
akai = importlib.util.module_from_spec(spec)
spec.loader.exec_module(akai)


def run(*args: str, cwd: Path | None = None) -> tuple[int, dict]:
    r = subprocess.run([sys.executable, str(AKAI), *args], capture_output=True, text=True,
                       cwd=str(cwd or ROOT))
    return r.returncode, json.loads(r.stdout)


def table(path: Path) -> dict[str, str]:
    """signal -> severity, from a markdown table whose first cell is a backticked signal."""
    out = {}
    for line in path.read_text().splitlines():
        m = re.match(r"^\| `([A-Z][A-Z-]+)` \| (block|warn|info) \|", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


class TestAgreement(unittest.TestCase):
    def test_code_and_invariants_agree(self):
        doc = table(PLAN / "10-invariants.md")
        self.assertEqual(set(doc), set(akai.SEVERITY),
                         "10-invariants.md and akai.py list different signals")
        for sig, sev in akai.SEVERITY.items():
            self.assertEqual(doc[sig], sev, f"{sig}: invariants say {doc[sig]}, code says {sev}")

    def test_code_and_contract_agree(self):
        doc = table(PLAN / "09-json-contract.md")
        self.assertEqual(set(doc), set(akai.SEVERITY))
        for sig, sev in akai.SEVERITY.items():
            self.assertEqual(doc[sig], sev, f"{sig}: contract says {doc[sig]}, code says {sev}")

    def test_state_and_enum_vocabulary(self):
        text = (PLAN / "13-formats.md").read_text()
        for state in akai.STATES:
            self.assertIn(f"`{state}`", text, f"state {state} is in the code, not in 13-formats.md")
        for authority in akai.AUTHORITIES:
            self.assertIn(f"`{authority}`", text)
        for kind in akai.TYPES:
            self.assertIn(f"`{kind}`", text)


class TestExitFollowsVerdict(unittest.TestCase):
    def test_fixtures_are_clean(self):
        code, env = run("lint", "--root", ".", "--notes", "notes", "--docs", "docs",
                        "--traces", ".akai/traces", cwd=FIXTURES)
        self.assertEqual(env["verdict"], "ok", env["findings"])
        self.assertEqual(code, EXIT[env["verdict"]])
        self.assertEqual(env["summary"]["servable"], 1)   # one active, one unverified

    def test_block_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            notes = Path(d) / "notes"
            notes.mkdir()
            (notes / "bad.md").write_text("---\nid: bad\nstate: active\n---\nx\n")
            code, env = run("lint", "--notes", str(notes))
            self.assertEqual(env["verdict"], "block")
            self.assertEqual(code, 2)
            self.assertIn("BAD-FORMAT", {f["signal"] for f in env["findings"]})

    def test_warn_exit_1(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs").mkdir()
            (root / "docs" / "a.md").write_text("hello\n")
            (root / "notes").mkdir()
            (root / "notes" / "note_n.md").write_text(
                "---\nformat: 1\nid: note_n\nkey: a.b\ntype: fact\nstate: active\nauthority: human\n"
                "valid_from: 2026-12-01\ncreated_at: 2026-12-01T00:00:00Z\n"
                "sources:\n  - doc:docs/a.md@sha256:deadbeefdead\n---\nx\n")
            code, env = run("lint", "--root", str(root), "--notes", str(root / "notes"),
                            "--docs", str(root / "docs"))
            self.assertEqual(env["verdict"], "warn", env["findings"])
            self.assertEqual(code, 1)
            self.assertIn("DOC-CHANGED", {f["signal"] for f in env["findings"]})

    def test_error_exit_3(self):
        code, env = run("lint", "--notes", "/nonexistent/notes")
        self.assertEqual((code, env["verdict"], env["error"]["code"]), (3, "error", "NOT_FOUND"))

    def test_contract_mismatch(self):
        code, env = run("--contract", "akai/2", "lint", "--notes", str(FIXTURES / "notes"))
        self.assertEqual((code, env["verdict"], env["error"]["code"]), (3, "error", "CONTRACT_MISMATCH"))

    def test_strict_promotes_warn(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs").mkdir()
            (root / "docs" / "a.md").write_text("hello\n")
            (root / "notes").mkdir()
            (root / "notes" / "note_n.md").write_text(
                "---\nformat: 1\nid: note_n\nkey: a.b\ntype: fact\nstate: active\nauthority: human\n"
                "valid_from: 2026-12-01\ncreated_at: 2026-12-01T00:00:00Z\n"
                "sources:\n  - doc:docs/a.md@sha256:deadbeefdead\n---\nx\n")
            code, env = run("lint", "--root", str(root), "--notes", str(root / "notes"),
                            "--docs", str(root / "docs"), "--strict")
            self.assertEqual(env["verdict"], "block")
            self.assertEqual(code, 2)


class TestArtifacts(unittest.TestCase):
    def test_traces_match_format_1(self):
        for f in (FIXTURES / ".akai/traces").glob("*.jsonl"):
            for line in f.read_text().splitlines():
                o = json.loads(line)
                for k in ("v", "id", "ts", "actor", "role", "text", "text_state"):
                    self.assertIn(k, o, f"{f.name}: missing {k}")
                self.assertEqual(o["v"], 1)

    def test_freeze_record(self):
        f = FIXTURES / ".akai/freezes.jsonl"
        for line in f.read_text().splitlines():
            o = json.loads(line)
            self.assertEqual(o["v"], 1)
            for k in ("feature", "sha", "at", "by"):
                self.assertIn(k, o)

    def test_batch_is_complete(self):
        for batch in (FIXTURES / ".akai/proposed").glob("*/batch.json"):
            o = json.loads(batch.read_text())
            self.assertEqual(o["format"], 1)
            self.assertTrue(o["notes"])
            for n in o["notes"]:
                self.assertIn(n["action"], {"add_source", "supersede", "new", "split"})
                self.assertTrue((batch.parent / n["file"]).exists(), n["file"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
