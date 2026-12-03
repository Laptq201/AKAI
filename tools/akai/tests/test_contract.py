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
AOI_MINT = ROOT.parent / "AOI/skills/aoi/scripts/aoi_mint.py"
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
        for st in akai.TEXT_STATES:
            self.assertIn(f"`{st}`", text, f"text_state {st} is in the code, not in 13-formats.md")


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


class TestStore(unittest.TestCase):
    """A repo uses AKAI iff .akai/store.json exists and parses. Nothing else counts."""

    def make(self, d, **over):
        root = Path(d)
        (root / "notes").mkdir()
        (root / "docs").mkdir()
        (root / "docs" / "a.md").write_text("hello\n")
        (root / "notes" / "note_a.md").write_text(
            "---\nformat: 1\nid: note_a\nkey: a.b\ntype: fact\nstate: unverified\n"
            "authority: human\nvalid_from: 2026-12-01\ncreated_at: 2026-12-01T00:00:00Z\n"
            "sources: []\n---\nx\n")
        (root / ".akai").mkdir()
        data = {"format": 1, "project": "demo", "notes": "notes",
                "docs": ["docs"], "traces": ".akai/traces"}
        data.update(over)
        (root / ".akai" / "store.json").write_text(json.dumps(data))
        return root

    def test_status_walks_up(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.make(d)
            sub = root / "src" / "deep"
            sub.mkdir(parents=True)
            code, env = run("status", "--root", str(sub))
            self.assertEqual((code, env["verdict"]), (0, "ok"))
            self.assertEqual(env["store"]["project"], "demo")
            self.assertEqual(env["store"]["notes"], 1)
            self.assertEqual(env["store"]["docs"], 1)

    def test_lint_uses_the_store_when_given_no_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.make(d)
            code, env = run("lint", "--root", str(root))
            self.assertEqual(code, 0, env["findings"])
            self.assertEqual(env["summary"]["notes"], 1)

    def test_wrong_format_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.make(d, format=2)
            code, env = run("status", "--root", str(root))
            self.assertEqual((code, env["error"]["code"]), (3, "STORE_INVALID"))
            code, env = run("lint", "--root", str(root))
            self.assertEqual((code, env["error"]["code"]), (3, "STORE_INVALID"))

    def test_this_repository_has_a_valid_store(self):
        code, env = run("status", "--root", str(ROOT))
        self.assertEqual((code, env["verdict"]), (0, "ok"))
        self.assertEqual(env["store"]["project"], "akai")

    def test_no_store_is_not_a_store(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "notes").mkdir()
            (root / ".akai" / "traces").mkdir(parents=True)   # a stray .akai is not a marker
            (root / ".akai" / "traces" / "x.jsonl").write_text("")
            code, env = run("status", "--root", str(root))
            self.assertEqual((code, env["error"]["code"]), (3, "STORE_MISSING"))


SECRET = "postgres://admin:Hunter2Prod@db.internal:5432/shop"


def trace(tid="trc_aaaaaaaa", text="deploy lên CMC", state="live", **extra) -> dict:
    o = {"v": 1, "id": tid, "ts": "2026-12-01T10:00:00Z", "actor": "tqlap", "role": "human",
         "subject": "deploy.db", "text": text, "text_state": state}
    o.update(extra)
    return o


class TestSecrets(unittest.TestCase):
    """A secret is written verbatim, held, and resolved by a person. Never dropped silently."""

    def store(self, d, *traces, note=None):
        root = Path(d)
        (root / ".akai/traces").mkdir(parents=True)
        (root / "notes").mkdir()
        (root / ".akai/store.json").write_text(json.dumps(
            {"format": 1, "project": "demo", "notes": "notes", "traces": ".akai/traces"}))
        (root / ".akai/traces/2026-12-01.jsonl").write_text(
            "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in traces))
        if note:
            (root / "notes" / f"{note['id']}.md").write_text(note["text"])
        return root

    def test_find_and_redact(self):
        self.assertEqual(akai.find_secrets(f"dsn {SECRET} ok"), ["uri_credentials"])
        self.assertEqual(akai.find_secrets("https://example.com/a"), [])
        red = akai.redact_text(f"dsn {SECRET} ok")
        self.assertIn("«secret:uri_credentials»", red)
        self.assertNotIn("Hunter2Prod", red)
        self.assertIn("db.internal", red)              # the host survives, only the credential goes
        self.assertEqual(akai.find_secrets(red), [])   # redacting twice is a no-op

    def test_live_secret_without_review_is_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.store(d, trace(text=f"dsn {SECRET}"))
            code, env = run("lint", "--root", str(root))
            self.assertEqual(code, 2)
            self.assertIn("UNREDACTED", {f["signal"] for f in env["findings"]})

    def test_quarantined_is_blocked_and_named(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.store(d, trace(text=f"dsn {SECRET}", state="quarantined",
                                       secret=["uri_credentials"]))
            code, env = run("lint", "--root", str(root))
            self.assertEqual(code, 2)
            f = [x for x in env["findings"] if x["signal"] == "QUARANTINED"]
            self.assertIn("uri_credentials", f[0]["why"])
            code, env = run("quarantine", "--root", str(root))
            self.assertEqual((code, env["verdict"]), (2, "block"))

    def test_redact_write_clears_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.store(d, trace(text=f"dsn {SECRET}", state="quarantined",
                                       secret=["uri_credentials"]))
            code, env = run("quarantine", "--root", str(root), "--redact", "trc_aaaaaaaa",
                            "--by", "tqlap", "--write")
            self.assertEqual(code, 0, env)
            code, env = run("lint", "--root", str(root))
            self.assertEqual((code, env["verdict"]), (0, "ok"), env["findings"])
            stored = json.loads((root / ".akai/traces/2026-12-01.jsonl").read_text())
            self.assertNotIn("Hunter2Prod", stored["text"])
            self.assertEqual(stored["redactions"], ["uri_credentials"])
            self.assertTrue(stored["redacted"])
            self.assertEqual(stored["secret_review"]["by"], "tqlap")

    def test_keep_needs_a_name_and_then_passes(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.store(d, trace(text=f"dsn {SECRET}", state="quarantined",
                                       secret=["uri_credentials"]))
            code, env = run("quarantine", "--root", str(root), "--keep", "trc_aaaaaaaa")
            self.assertEqual((code, env["error"]["code"]), (3, "USAGE"))
            code, env = run("quarantine", "--root", str(root), "--keep", "trc_aaaaaaaa",
                            "--by", "tqlap", "--write")
            self.assertEqual(code, 0, env)
            code, env = run("lint", "--root", str(root))
            self.assertEqual((code, env["verdict"]), (0, "ok"), env["findings"])

    def test_a_note_may_not_cite_a_held_trace(self):
        with tempfile.TemporaryDirectory() as d:
            note = {"id": "note_a", "text":
                    "---\nformat: 1\nid: note_a\nkey: deploy.db\ntype: fact\nstate: unverified\n"
                    "authority: human\nvalid_from: 2026-12-01\ncreated_at: 2026-12-01T00:00:00Z\n"
                    "sources:\n  - trace:trc_aaaaaaaa\n---\n\nDb la gi.\n"}
            root = self.store(d, trace(text=f"dsn {SECRET}", state="quarantined",
                                       secret=["uri_credentials"]), note=note)
            code, env = run("lint", "--root", str(root))
            sigs = {f["signal"] for f in env["findings"]}
            self.assertIn("QUARANTINED", sigs)
            self.assertIn("cannot back a claim", " ".join(f["why"] for f in env["findings"]))


class TestPersonalMemory(unittest.TestCase):
    """D-26: traces are personal. A note citing one is not broken on another machine."""

    def test_a_trace_that_is_not_here_is_info_not_block(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".akai/traces").mkdir(parents=True)
            (root / "notes").mkdir()
            (root / ".akai/store.json").write_text(json.dumps(
                {"format": 1, "project": "demo", "notes": "notes", "traces": ".akai/traces"}))
            (root / "notes/note_a.md").write_text(
                "---\nformat: 1\nid: note_a\nkey: deploy.platform\ntype: fact\nstate: unverified\n"
                "authority: human\nvalid_from: 2026-12-01\ncreated_at: 2026-12-01T00:00:00Z\n"
                "sources:\n  - trace:trc_ffffffff\n---\n\nDeploy o CMC.\n")
            code, env = run("lint", "--root", str(root))
            self.assertEqual((code, env["verdict"]), (0, "ok"), env["findings"])
            f = [x for x in env["findings"] if x["signal"] == "TRACE-LOCAL"]
            self.assertEqual(len(f), 1)
            self.assertEqual(f[0]["severity"], "info")

    def test_this_store_does_not_commit_its_traces(self):
        ignores = (ROOT / ".akai/.gitignore").read_text()
        self.assertIn("traces/", ignores)


def build_ask_store(root: Path) -> None:
    """A store shaped like a real one: a decision, a fact, a conflict, a block, a warn."""
    notes, docs = root / "notes", root / "docs"
    notes.mkdir(parents=True)
    docs.mkdir()
    (docs / "deploy.md").write_text("Deploy: CMC Cloud, region HCM.\n")
    (docs / "retry.md").write_text("Retry: 3 lần.\n")
    (docs / "cache.md").write_text("Cache TTL: 60 giây.\n")
    (docs / "ci.md").write_text("CI: 4 job.\n")

    def sha(name: str) -> str:
        import hashlib
        return hashlib.sha256((docs / name).read_bytes()).hexdigest()[:12]

    def note(nid: str, key: str, kind: str, body: str, sources: list[str],
             state: str = "active", authority: str = "human") -> None:
        (notes / f"{nid}.md").write_text(
            "---\nformat: 1\n" f"id: {nid}\nkey: {key}\ntype: {kind}\nstate: {state}\n"
            "valid_from: 2026-12-02\ncreated_at: 2026-12-02T00:00:00Z\nvalid_to: null\n"
            "supersedes: []\nsuperseded_by: null\n" f"authority: {authority}\n"
            "sources:\n" + "".join(f"  - {x}\n" for x in sources) +
            "confidence: 1.0\nlast_verified: 2026-12-02\nverified_by: manual\n---\n" + body + "\n")

    note("note_10-deploy", "deploy.platform", "decision",
         "Deploy chạy trên CMC Cloud, không phải Fly.io, vì dữ liệu phải ở VN.",
         [f"doc:docs/deploy.md@sha256:{sha('deploy.md')}"])
    note("note_11-retry", "retry.policy", "fact",
         "CI retry 3 lần.", [f"doc:docs/retry.md@sha256:{sha('retry.md')}"])
    note("note_12-cache-60", "cache.ttl", "fact",
         "Cache TTL là 60 giây.", [f"doc:docs/cache.md@sha256:{sha('cache.md')}"])
    note("note_13-cache-300", "cache.ttl", "fact",
         "Cache TTL là 300 giây.", [f"doc:docs/cache.md@sha256:{sha('cache.md')}"])
    note("note_14-auth", "auth.token", "fact",
         "Token sống 15 phút.", ["doc:docs/missing.md@sha256:deadbeefdead"])
    note("note_15-ci", "ci.pipeline", "fact",
         "CI có 4 job.", ["doc:docs/ci.md@sha256:000000000000", "trace:trc_aaaaaaaa1111"])
    note("note_16-search", "search.engine", "fact",
         "Tìm kiếm dùng FTS5.", [], state="unverified", authority="chat")


class TestAsk(unittest.TestCase):
    """PLAN/14: the gate, the route, and the promise that no model is on the lookup path."""

    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.root = Path(self._d.name)
        build_ask_store(self.root)
        self.aliases = self.root / ".akai/aliases.jsonl"
        self.aliases.parent.mkdir()

    def tearDown(self):
        self._d.cleanup()

    def ask(self, q: str, *extra: str) -> tuple[int, dict]:
        return run("ask", q, "--root", str(self.root),
                   "--notes", str(self.root / "notes"), "--aliases", str(self.aliases), *extra)

    def alias(self, q: str, key: str) -> None:
        self.aliases.write_text(json.dumps({"h": akai.question_hash(q), "key": key}) + "\n")

    def test_tier0_copies_the_note(self):
        code, env = self.ask("deploy chạy ở đâu?")
        self.assertEqual((code, env["verdict"], env["ask"]["tier"]), (0, "ok", 0))
        body = (self.root / "notes/note_10-deploy.md").read_text()
        self.assertIn(env["answer"], body, "tier 0 must copy, not generate")
        self.assertEqual(env["citations"][0], "note:note_10-deploy")
        self.assertTrue(env["citations"][1].startswith("doc:docs/deploy.md@sha256:"))

    def test_tier0_is_byte_identical(self):
        _, a = self.ask("deploy chạy ở đâu?")
        _, b = self.ask("deploy chạy ở đâu?")
        for e in (a, b):
            e.pop("generated_at")
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_warn_serves_with_caveats(self):
        code, env = self.ask("CI có mấy job?")
        self.assertEqual((code, env["verdict"]), (1, "warn"))
        signals = {c.split(":", 1)[0] for c in env["caveats"]}
        self.assertIn("DOC-CHANGED", signals)
        self.assertIn("TRACE-LOCAL", signals, "a personal trace is a caveat, never a block")
        self.assertTrue(env["answer"])

    def test_alias_routes_a_paraphrase(self):
        q = "hệ thống chạy trên hạ tầng nào?"
        self.assertEqual(self.ask(q)[1]["ask"]["routed_by"], "none")
        self.alias(q, "deploy.platform")
        code, env = self.ask(q)
        self.assertEqual((code, env["ask"]["routed_by"], env["ask"]["tier"]), (0, "alias", 0))

    def test_ambiguous_route_refuses(self):
        code, env = self.ask("cache và ci chạy thế nào?")
        self.assertEqual((code, env["ask"]["tier"], env["verdict"]), (2, 2, "block"))
        self.assertIn("ROUTE-UNCONFIRMED", env["caveats"][0])
        self.assertEqual(env["withheld"], [], "a route refusal withholds no note")

    def test_no_key_refuses(self):
        code, env = self.ask("màu logo là gì?")
        self.assertEqual(code, 2)
        self.assertIn("ROUTE-UNCONFIRMED", env["caveats"][0])

    def test_no_active_note_refuses(self):
        code, env = self.ask("search dùng engine nào?")
        self.assertEqual((code, env["ask"]["key"]), (2, "search.engine"))
        self.assertIn("NO-EVIDENCE", env["caveats"][0])

    def test_conflict_withholds_every_contender(self):
        code, env = self.ask("cache TTL là bao nhiêu?")
        self.assertEqual(code, 2)
        self.assertIn("CONFLICT", env["caveats"][0])
        self.assertEqual({w["id"] for w in env["withheld"]},
                         {"note_12-cache-60", "note_13-cache-300"})

    def test_block_finding_withholds_the_note(self):
        code, env = self.ask("token sống bao lâu?")
        self.assertEqual(code, 2)
        self.assertIn("DOC-MISSING", env["caveats"][0])
        self.assertEqual([w["id"] for w in env["withheld"]], ["note_14-auth"])

    def test_judgement_is_tier1(self):
        code, env = self.ask("nên dùng retry 3 hay 5 lần?")
        self.assertEqual((code, env["ask"]["tier"]), (2, 1))
        self.assertIn("COMPOSE-NOT-IMPLEMENTED", env["caveats"][0])

    def test_why_on_a_fact_is_tier1(self):
        code, env = self.ask("tại sao retry 3 lần?")
        self.assertEqual((code, env["ask"]["tier"]), (2, 1))
        self.assertIsNone(env["answer"])

    def test_why_on_a_decision_is_tier0(self):
        code, env = self.ask("tại sao deploy ở CMC Cloud?")
        self.assertEqual((code, env["ask"]["tier"]), (0, 0))
        self.assertIn("vì", env["answer"])

    def test_every_caveat_starts_with_a_known_signal(self):
        for q in ("deploy chạy ở đâu?", "CI có mấy job?", "cache TTL là bao nhiêu?",
                  "token sống bao lâu?", "màu logo là gì?", "tại sao retry 3 lần?"):
            _, env = self.ask(q)
            for c in env["caveats"]:
                self.assertIn(c.split(":", 1)[0], akai.SEVERITY, f"{q}: {c}")


class TestRoute(unittest.TestCase):
    """PLAN/14 §3.2: a meta word reaches the project namespace, without an alias."""

    def test_meta_words_score_the_project_namespace(self):
        for q in ("Codebase này nói về cái gì vậy?",
                  "repo này làm gì?",
                  "dự án này là gì?",
                  "hệ thống này dùng để làm gì?"):
            self.assertEqual(akai.route(q, ["project.overview"], {}),
                             ("project.overview", "rule"), q)

    def test_two_overviews_tie_and_refuse(self):
        self.assertEqual(akai.route("codebase này là gì?",
                                    ["project.overview", "codebase.overview"], {}),
                         (None, "ambiguous"))

    def test_meta_does_not_steal_a_topic_question(self):
        self.assertEqual(akai.route("retry policy là gì?",
                                    ["project.overview", "retry.policy"], {}),
                         ("retry.policy", "rule"))


class TestInit(unittest.TestCase):
    """PLAN/13 §1.1: a store starts with the one note every project needs."""

    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.root = Path(self._d.name)
        (self.root / "README.md").write_text("# Shop API\n\nA small service.\n")

    def tearDown(self):
        self._d.cleanup()

    def init(self, *args: str) -> tuple[int, dict]:
        return run("init", "--root", str(self.root), *args)

    def test_init_creates_a_store_and_an_overview_note(self):
        code, env = self.init("--project", "shop-api", "--overview",
                              "shop-api is a small service that deploys to CMC Cloud.")
        self.assertEqual((code, env["verdict"]), (0, "ok"))
        self.assertTrue((self.root / ".akai/store.json").is_file())
        ignores = (self.root / ".akai/.gitignore").read_text()
        self.assertIn("traces/", ignores)
        self.assertIn("proposed/", ignores)
        text = (self.root / "notes/note_overview.md").read_text()
        self.assertIn("key: project.overview", text)
        self.assertIn("state: active", text)
        self.assertIn("authority: doc", text)
        self.assertIn("doc:README.md@sha256:", text)
        code, env = run("lint", "--root", str(self.root))
        self.assertEqual((code, env["verdict"]), (0, "ok"), env["findings"])

    def test_ask_answers_the_overview_question(self):
        body = "shop-api is a small service that deploys to CMC Cloud."
        self.init("--project", "shop-api", "--overview", body)
        code, env = run("ask", "Codebase này nói về cái gì vậy?", "--root", str(self.root))
        self.assertEqual((code, env["verdict"], env["ask"]["key"]), (0, "ok", "project.overview"))
        self.assertEqual(env["answer"], body)
        self.assertIn("note:note_overview", env["citations"])

    def test_init_refuses_to_overwrite_a_store(self):
        self.init("--project", "shop-api", "--overview", "one")
        code, env = self.init("--project", "shop-api", "--overview", "two")
        self.assertEqual((code, env["error"]["code"]), (3, "STORE_EXISTS"))

    def test_overview_without_a_source_is_unverified(self):
        (self.root / "README.md").unlink()
        code, env = self.init("--project", "bare", "--overview", "bare is a service.")
        self.assertEqual(code, 0)
        text = (self.root / "notes/note_overview.md").read_text()
        self.assertIn("state: unverified", text)
        self.assertIn("sources:", text)
        code, env = run("ask", "codebase là gì?", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("NO-EVIDENCE", env["caveats"][0])
        self.assertIn("approve", json.dumps(env["next_actions"]))

    def test_init_without_an_overview_points_at_the_note(self):
        code, env = self.init("--project", "bare")
        self.assertEqual(code, 0)
        self.assertFalse((self.root / "notes/note_overview.md").exists())
        code, env = run("ask", "codebase là gì?", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("project.overview", json.dumps(env["next_actions"]))


class TestWritePath(unittest.TestCase):
    """PLAN/14 §5, §7: close proposes, resolve applies, freeze pins, the tier-1 seam validates."""

    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.root = Path(self._d.name)
        build_ask_store(self.root)
        (self.root / ".akai").mkdir(exist_ok=True)
        (self.root / ".akai/store.json").write_text(json.dumps({
            "format": 1, "project": "t", "notes": "notes", "docs": ["docs"],
            "traces": ".akai/traces"}) + "\n")
        (self.root / ".akai/traces").mkdir()
        (self.root / ".akai/traces/2026-12-02.jsonl").write_text("\n".join([
            json.dumps({"v": 1, "id": "trc_aaaabbbb", "ts": "2026-12-02T09:00:00Z",
                        "actor": "t", "role": "human", "subject": "cache.mode",
                        "text": "Chốt: cache dùng Redis, bỏ in-memory.", "text_state": "live"}),
            json.dumps({"v": 1, "id": "trc_ccccdddd", "ts": "2026-12-02T09:01:00Z",
                        "actor": "t", "role": "human", "text": "ok", "text_state": "live"}),
        ]) + "\n")
        (self.root / "src").mkdir()
        (self.root / "src/config.py").write_text("RETRY = 3  # exponential backoff\n")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=self.root, check=True)

    def tearDown(self):
        self._d.cleanup()

    def run_at(self, *args: str) -> tuple[int, dict]:
        return run(*args, "--root", str(self.root))

    def batch(self) -> Path:
        dirs = sorted((self.root / ".akai/proposed").glob("*_plan"))
        self.assertTrue(dirs, "close wrote no batch")
        return dirs[-1]

    def test_close_writes_a_batch_and_no_note(self):
        before = {p.name for p in (self.root / "notes").glob("*.md")}
        code, env = self.run_at("close", "--phase", "plan")
        self.assertEqual((code, env["verdict"]), (0, "ok"))
        b = self.batch()
        batch = json.loads((b / "batch.json").read_text())
        self.assertEqual(batch["format"], 1)
        self.assertEqual(batch["phase"], "plan")
        self.assertIsNone(batch["sha"])
        self.assertEqual([n["key"] for n in batch["notes"]], ["cache.mode"])
        self.assertEqual(before, {p.name for p in (self.root / "notes").glob("*.md")})

    def test_close_is_idempotent(self):
        self.run_at("close", "--phase", "plan")
        code, env = self.run_at("close", "--phase", "plan")
        self.assertEqual(code, 0)
        self.assertEqual(env["summary"]["signals"], 0)
        self.assertNotIn("akai resolve", json.dumps(env["next_actions"]))

    def test_resolve_batch_applies_and_ask_serves(self):
        self.run_at("close", "--phase", "plan")
        b = self.batch()
        code, _ = self.run_at("resolve", "--batch", str(b), "--activate")
        self.assertEqual(code, 0)
        self.assertFalse(b.exists(), "an applied batch moves to .akai/applied")
        code, env = self.run_at("ask", "cache mode dùng gì?")
        self.assertEqual((code, env["ask"]["tier"]), (0, 0))
        self.assertIn("Redis", env["answer"])

    def test_a_chat_only_note_is_not_activated_by_approve(self):
        self.run_at("close", "--phase", "plan")
        (self.root / ".akai/traces/2026-12-02.jsonl").write_text(json.dumps(
            {"v": 1, "id": "trc_eeeeffff", "ts": "2026-12-02T10:00:00Z", "actor": "a",
             "role": "ai", "subject": "search.engine", "text": "Nên dùng FTS5 vì nó sẵn có.",
             "text_state": "live"}) + "\n")
        self.run_at("close", "--phase", "plan")
        b = self.batch()
        self.run_at("resolve", "--batch", str(b), "--activate")
        found = [p for p in (self.root / "notes").glob("*search-engine*.md")]
        self.assertTrue(found, "close wrote no note for search.engine")
        text = found[0].read_text()
        self.assertIn("state: unverified", text, "authority: chat may not be active")

    def test_batch_is_all_or_nothing(self):
        self.run_at("close", "--phase", "plan")
        b = self.batch()
        victim = next(b.glob("*.md.proposed"))
        victim.write_text(victim.read_text().replace("key: cache.mode", "key: "))
        code, env = self.run_at("resolve", "--batch", str(b))
        self.assertEqual((code, env["verdict"]), (2, "block"))
        self.assertIn("BATCH-INVALID", env["caveats"][0])
        self.assertFalse((self.root / "notes/note_2026-12-02_cache-mode.md").exists())

    def test_keep_needs_a_why(self):
        code, env = self.run_at("resolve", "--keep", "note_12-cache-60")
        self.assertEqual((code, env["error"]["code"]), (3, "USAGE"))
        code, _ = self.run_at("resolve", "--keep", "note_12-cache-60", "--why", "60s wins")
        self.assertEqual(code, 0)
        loser = (self.root / "notes/note_13-cache-300.md").read_text()
        self.assertIn("state: superseded", loser)
        self.assertIn("superseded_by: note_12-cache-60", loser)

    def test_key_recommends_and_changes_nothing(self):
        p = self.root / "notes/note_13-cache-300.md"
        p.write_text(p.read_text().replace("valid_from: 2026-12-02", "valid_from: 2026-12-01"))
        code, env = self.run_at("resolve", "--key", "cache.ttl")
        self.assertEqual(code, 0)
        self.assertIn("RECOMMEND: note_12-cache-60", env["caveats"][0])
        self.assertIn("state: active", (self.root / "notes/note_13-cache-300.md").read_text())

    def test_freeze_is_idempotent(self):
        self.assertEqual(self.run_at("freeze", "--feature", "deploy")[0], 0)
        self.assertEqual(self.run_at("freeze", "--feature", "deploy")[0], 0)
        lines = (self.root / ".akai/freezes.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["v"], 1)

    def test_add_source_merges_into_the_existing_note(self):
        b = self.root / ".akai/proposed/2026-12-02_plan"
        b.mkdir(parents=True)
        note = (self.root / "notes/note_11-retry.md")
        (b / "batch.json").write_text(json.dumps({
            "format": 1, "phase": "plan", "feature": "plan", "sha": None,
            "notes": [{"id": "note_11-retry", "file": "note_11-retry.md.proposed",
                       "action": "add_source",
                       "sources_added": ["doc:docs/retry.md@sha256:" + "0" * 12]}]}) + "\n")
        (b / "note_11-retry.md.proposed").write_text(note.read_text())
        code, _ = self.run_at("resolve", "--batch", str(b))
        self.assertEqual(code, 0)
        self.assertIn("0" * 12, note.read_text())

    def test_approve_refuses_authority_chat(self):
        p = self.root / "notes/note_16-search.md"
        p.write_text(p.read_text().replace("state: unverified", "state: unverified"))
        code, env = self.run_at("resolve", "--approve", "note_16-search")
        self.assertEqual((code, env["verdict"]), (2, "block"))
        self.assertIn("BAD-STATE", env["caveats"][0])

    def test_close_do_needs_a_freeze(self):
        code, env = self.run_at("close", "--phase", "do", "--feature", "deploy")
        self.assertEqual((code, env["error"]["code"]), (3, "FREEZE-MISSING"))

    def test_close_do_needs_aoi(self):
        self.run_at("freeze", "--feature", "deploy")
        code, env = self.run_at("close", "--phase", "do", "--feature", "deploy",
                                "--aoi", "/nonexistent/aoi_mint.py")
        self.assertEqual((code, env["error"]["code"]), (3, "AOI-MISSING"))

    def test_close_do_mints_a_code_citation_and_leaves_decisions_alone(self):
        self.run_at("freeze", "--feature", "deploy")
        sha = json.loads((self.root / ".akai/freezes.jsonl").read_text().splitlines()[-1])["sha"]
        code, env = self.run_at("close", "--phase", "do", "--feature", "deploy",
                                "--aoi", str(AOI_MINT))
        self.assertEqual((code, env["verdict"]), (0, "ok"), env)
        b = sorted((self.root / ".akai/proposed").glob("*_deploy"))[-1]
        batch = json.loads((b / "batch.json").read_text())
        self.assertEqual((batch["phase"], batch["feature"], batch["sha"]), ("do", "deploy", sha))
        ids = [n["id"] for n in batch["notes"]]
        self.assertIn("note_11-retry", ids)
        self.assertNotIn("note_10-deploy", ids, "a decision keeps authority: human")
        proposed = (b / "note_11-retry.md.proposed").read_text()
        self.assertIn(f"code:{sha}#src/config.py", proposed)
        self.assertIn("authority: code", proposed)
        self.assertIn(f"verified_by: aoi@{sha}", proposed)
        # close never writes notes/
        self.assertIn("authority: human", (self.root / "notes/note_11-retry.md").read_text())

    def test_close_do_batch_applies_and_changes_the_note(self):
        self.run_at("freeze", "--feature", "deploy")
        sha = json.loads((self.root / ".akai/freezes.jsonl").read_text().splitlines()[-1])["sha"]
        self.run_at("close", "--phase", "do", "--feature", "deploy", "--aoi", str(AOI_MINT))
        b = sorted((self.root / ".akai/proposed").glob("*_deploy"))[-1]
        code, _ = self.run_at("resolve", "--batch", str(b))
        self.assertEqual(code, 0)
        text = (self.root / "notes/note_11-retry.md").read_text()
        self.assertIn("authority: code", text)
        self.assertIn(f"verified_by: aoi@{sha}", text)
        self.assertIn(f"code:{sha}#src/config.py", text)
        self.assertIn(f"last_verified: {akai.today()}", text)

    def test_close_do_is_idempotent(self):
        self.run_at("freeze", "--feature", "deploy")
        first = self.run_at("close", "--phase", "do", "--feature", "deploy", "--aoi", str(AOI_MINT))
        second = self.run_at("close", "--phase", "do", "--feature", "deploy", "--aoi", str(AOI_MINT))
        self.assertEqual((first[0], second[0]), (0, 0))
        self.assertIn("already waiting", json.dumps(second[1]["next_actions"]))

    def test_close_do_refuses_a_mixed_claim(self):
        p = self.root / "notes/note_11-retry.md"
        p.write_text(p.read_text().replace("CI retry 3 lần.", "CI retry 3 lần, vì 2 lần không đủ."))
        self.run_at("freeze", "--feature", "deploy")
        code, env = self.run_at("close", "--phase", "do", "--feature", "deploy",
                                "--aoi", str(AOI_MINT))
        self.assertEqual((code, env["verdict"]), (1, "warn"))
        self.assertTrue(any(c.startswith("MIXED-NEEDS-SPLIT") for c in env["caveats"]))
        self.assertFalse(list((self.root / ".akai/proposed").glob("*_deploy")),
                         "a mixed note produces no batch")

    def test_tier1_context_then_check(self):
        code, env = self.run_at("ask", "tại sao retry 3 lần?", "--context")
        self.assertEqual((code, env["ask"]["tier"]), (0, 1))
        self.assertIn("note:note_11-retry", env["context"]["citations"])
        self.assertIn("retry", env["context"]["text"].lower())
        ans = self.root / "answer.json"
        ans.write_text(json.dumps({"answer": "CI retry 3 lần.",
                                   "citations": ["note:note_11-retry"]}))
        code, env = self.run_at("ask", "tại sao retry 3 lần?", "--check", str(ans))
        self.assertEqual((code, env["ask"]["tier"]), (0, 1))
        self.assertIn("COMPOSED", env["caveats"][0])

    def test_tier1_rejects_an_invented_number(self):
        ans = self.root / "answer.json"
        ans.write_text(json.dumps({"answer": "CI retry 5 lần.", "citations": ["note:note_11-retry"]}))
        code, env = self.run_at("ask", "tại sao retry 3 lần?", "--check", str(ans))
        self.assertEqual((code, env["verdict"]), (2, "block"))
        self.assertIn("number(s) not in the evidence: 5", env["caveats"][0])

    def test_tier1_rejects_a_widened_citation(self):
        ans = self.root / "answer.json"
        ans.write_text(json.dumps({"answer": "CI retry 3 lần.",
                                   "citations": ["note:note_11-retry",
                                                 "doc:docs/other.md@sha256:aaaaaaaaaaaa"]}))
        code, env = self.run_at("ask", "tại sao retry 3 lần?", "--check", str(ans))
        self.assertEqual((code, env["verdict"]), (2, "block"))
        self.assertIn("not in the note", env["caveats"][0])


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
