#!/usr/bin/env python3
"""PLAN/12 §1.1 and PLAN/14 §7.3, running: `freeze` → `close --phase do` → `resolve` → `ask`.

Nothing here is simulated. `close --phase do` calls the real AOI mint at
`../AOI/skills/aoi/scripts/aoi_mint.py`; the citation is minted from `git grep` at the
frozen commit. The decision note is left alone, the fact note becomes `authority: code`,
and no note is written before a human applies the batch.

Run: python3 tools/akai/demo/close_do.py [--workdir DIR]
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
AKAI = HERE.parents[1] / "akai.py"
AOI_MINT = HERE.parents[4] / "AOI/skills/aoi/scripts/aoi_mint.py"

WORKDIR = Path(sys.argv[sys.argv.index("--workdir") + 1]) if "--workdir" in sys.argv else None
WORKDIR = (WORKDIR or Path(tempfile.mkdtemp(prefix="akai-close-do-"))).resolve()
PROJ = WORKDIR / "shop-api"
NOTES, DOCS, SRC = PROJ / "notes", PROJ / "docs", PROJ / "src"
W = 78
FAILED: list[str] = []


def rule(title: str = "") -> None:
    print("\n" + "═" * W)
    if title:
        print(title)
        print("─" * W)


def sub(title: str) -> None:
    print(f"\n▸ {title}")


def check(label: str, ok: bool) -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        FAILED.append(label)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def note(nid: str, key: str, kind: str, body: str, sources: list[str]) -> None:
    (NOTES / f"{nid}.md").write_text(
        "---\nformat: 1\n" f"id: {nid}\nkey: {key}\ntype: {kind}\nstate: active\n"
        "valid_from: 2026-12-02\ncreated_at: 2026-12-02T00:00:00Z\nvalid_to: null\n"
        "supersedes: []\nsuperseded_by: null\nauthority: human\n"
        "sources:\n" + "".join(f"  - {s}\n" for s in sources) +
        "confidence: 1.0\nlast_verified: 2026-12-02\nverified_by: manual\n---\n" + body + "\n")


def run(*args: str) -> tuple[int, dict, str]:
    r = subprocess.run([sys.executable, str(AKAI), *args, "--root", str(PROJ)],
                       capture_output=True, text=True)
    try:
        return r.returncode, json.loads(r.stdout), r.stdout
    except json.JSONDecodeError:
        return r.returncode, {}, r.stdout + r.stderr


def git(*args: str) -> None:
    subprocess.run(["git", "-C", str(PROJ), *args], check=True, capture_output=True, text=True)


def main() -> int:
    NOTES.mkdir(parents=True)
    DOCS.mkdir()
    SRC.mkdir()
    (PROJ / ".akai/traces").mkdir(parents=True)
    (PROJ / ".akai/store.json").write_text(json.dumps({
        "format": 1, "project": "shop-api", "notes": "notes", "docs": ["docs"],
        "traces": ".akai/traces"}) + "\n")
    (DOCS / "retry.md").write_text("Retry: 3 lần, exponential backoff.\n")
    (DOCS / "deploy.md").write_text("Deploy: CMC Cloud, region HCM.\n")
    (SRC / "config.py").write_text("RETRY = 3  # exponential backoff\n")
    note("note_retry", "retry.policy", "fact", "CI retry 3 lần, exponential backoff.",
         [f"doc:docs/retry.md@sha256:{sha(DOCS / 'retry.md')}"])
    note("note_deploy", "deploy.platform", "decision",
         "Deploy chạy trên CMC Cloud, không phải Fly.io, vì dữ liệu phải ở VN.",
         [f"doc:docs/deploy.md@sha256:{sha(DOCS / 'deploy.md')}"])
    git("init", "-q")
    git("config", "user.name", "tqlap")
    git("config", "user.email", "t@example.com")
    git("add", "-A")
    git("commit", "-qm", "initial")

    rule("1. Freeze: one feature, one commit")
    code, env, _ = run("freeze", "--feature", "demo", "--text")
    print(_)
    freeze = json.loads((PROJ / ".akai/freezes.jsonl").read_text().splitlines()[-1])
    sha_ = freeze["sha"]
    check("freeze records {feature, sha}", freeze["feature"] == "demo" and bool(sha_))

    rule("2. close --phase do: AOI mints a code citation, no note is written")
    print(f"AOI mint: {AOI_MINT}")
    code, env, raw = run("close", "--phase", "do", "--feature", "demo",
                         "--aoi", str(AOI_MINT), "--text")
    print(raw)
    batch_dir = sorted((PROJ / ".akai/proposed").glob("*_demo"))[-1]
    batch = json.loads((batch_dir / "batch.json").read_text())
    check("the batch is phase=do at the frozen sha",
          batch["phase"] == "do" and batch["sha"] == sha_)
    check("the fact note is proposed", [n["id"] for n in batch["notes"]] == ["note_retry"])
    check("the decision note is untouched", "note_deploy" not in [n["id"] for n in batch["notes"]])
    check("notes/ is still authority: human",
          "authority: human" in (NOTES / "note_retry.md").read_text())

    rule("3. The proposed diff: a code citation, code authority, the AOI checker")
    print((batch_dir / "note_retry.md.proposed").read_text())
    proposed = (batch_dir / "note_retry.md.proposed").read_text()
    check(f"citation is code:{sha_}#src/config.py", f"code:{sha_}#src/config.py" in proposed)
    check("authority becomes code", "authority: code" in proposed)
    check(f"verified_by becomes aoi@{sha_}", f"verified_by: aoi@{sha_}" in proposed)

    rule("4. resolve --batch: the human step; all or nothing")
    code, env, raw = run("resolve", "--batch", str(batch_dir), "--text")
    print(raw)
    applied = (NOTES / "note_retry.md").read_text()
    check("the note is now verified by AOI", f"verified_by: aoi@{sha_}" in applied)
    check("the batch moved to .akai/applied", not batch_dir.exists())

    rule("5. lint and ask: the note is served, with the code citation")
    code, env, raw = run("lint", "--text")
    print(raw)
    check("lint is clean", code == 0)
    code, env, raw = run("ask", "retry policy là gì?")
    print(json.dumps({k: env.get(k) for k in ("answer", "citations", "ask", "verdict")},
                     ensure_ascii=False, indent=2))
    check("ask is tier 0", env["ask"]["tier"] == 0)
    check("ask cites the note", "note:note_retry" in env["citations"])
    check("ask cites the code file", f"code:{sha_}#src/config.py" in env["citations"])

    rule("Result")
    if FAILED:
        print(f"{len(FAILED)} check(s) failed:")
        for f in FAILED:
            print(f"  - {f}")
        return 1
    print("All checks passed. Decision unchanged; fact verified; the human applied the batch.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
