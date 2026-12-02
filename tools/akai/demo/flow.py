#!/usr/bin/env python3
"""A day-by-day walkthrough of AKAI's loop, run against the real `akai lint`.

Two things are real: every file on disk, and every verdict/signal, which comes from
`AKAI/tools/akai/akai.py`. Two things are a stand-in for P1: `close` and `ask`, which
the tool does not implement yet. They are ~60 lines here and print what the contract
says they must print.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AKAI = Path(__file__).resolve().parents[1] / "akai.py"
sys.path.insert(0, str(AKAI.parent))
import akai as akai_tool  # noqa: E402  — the same detector the checker uses
WORKDIR = Path(sys.argv[sys.argv.index("--workdir") + 1]) if "--workdir" in sys.argv else None
if WORKDIR is None:
    WORKDIR = Path(tempfile.mkdtemp(prefix="akai-flow-"))
PROJ = WORKDIR.resolve() / "shop-api"
NOTES = PROJ / "notes"
TRACES = PROJ / ".akai/traces"
DOCS = PROJ / "docs"

W = 78


def rule(title: str = "") -> None:
    print("\n" + "═" * W)
    if title:
        print(title)
        print("─" * W)


def sub(title: str) -> None:
    print(f"\n▸ {title}")


def run(*cmd: str, cwd: Path = PROJ) -> str:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def lint_text() -> str:
    return run("python3", str(AKAI), "lint", "--root", ".", "--text")


def lint_json() -> dict:
    out = run("python3", str(AKAI), "lint", "--root", ".")
    return json.loads(out)


def show_lint() -> dict:
    print(lint_text())
    return lint_json()


# ─────────────────────────────────────────────────────────── store primitives
def sha12(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def subject_of(text: str) -> str | None:
    low = text.lower()
    return next((k for k, ws in KEYWORDS.items() if any(w in low for w in ws)), None)


def trace(day: str, hhmm: str, actor: str, role: str, text: str) -> dict:
    TRACES.mkdir(parents=True, exist_ok=True)
    tid = "trc_" + hashlib.sha256(f"{day}{hhmm}{text}".encode()).hexdigest()[:8]
    obj = {"v": 1, "id": tid, "ts": f"{day}T{hhmm}:00Z", "actor": actor, "role": role,
           "subject": subject_of(text), "text": text, "text_state": "live"}
    kinds = akai_tool.find_secrets(text)
    if kinds:
        obj["text_state"] = "quarantined"       # verbatim on disk, not servable
        obj["secret"] = kinds
    f = TRACES / f"{day}.jsonl"
    with f.open("a") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + "\n")
    shown = akai_tool.redact_text(text) if kinds else text   # screen only; the file keeps the words
    tail = "   [HELD]" if kinds else ""
    print(f"  + {tid}  {obj['ts']}  {role:<11} subject={obj['subject']}  {shown[:44]}{tail}")
    return obj


def read_traces() -> list[dict]:
    out = []
    for f in sorted(TRACES.glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                out.append(json.loads(line))
    return out


def parse_note(p: Path) -> dict:
    text = p.read_text()
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    meta, body = {}, text
    if m:
        body = m.group(2).strip()
        cur = None
        for line in m.group(1).splitlines():
            if line.startswith("  - "):
                meta.setdefault(cur, []).append(line[4:].strip())
                continue
            k, _, v = line.partition(":")
            k, v = k.strip(), v.strip()
            if v == "":
                cur, meta[k] = k, []
            else:
                cur, meta[k] = None, (None if v == "null" else v)
    return {"_path": p, "meta": meta, "body": body}


def write_note(nid: str, key: str, body: str, sources: list[str], authority: str,
               state: str = "unverified", supersedes: str | None = None) -> Path:
    NOTES.mkdir(parents=True, exist_ok=True)
    p = NOTES / f"{nid}.md"
    sup = f"supersedes: [{supersedes}]" if supersedes else "supersedes: []"
    p.write_text(f"""---
format: 1
id: {nid}
key: {key}
type: decision
state: {state}
valid_from: {nid[5:15]}
created_at: {nid[5:15]}T23:00:00Z
valid_to: null
{sup}
superseded_by: null
authority: {authority}
sources:
""" + "".join(f"  - {s}\n" for s in sources) + f"""confidence: 1.0
last_verified: {nid[5:15]}
verified_by: manual
---

{body}
""")
    return p


# ─────────────────────────────────────────────────── stand-in for P1 `close`
KEYWORDS = {
    "deploy.platform": ("deploy", "cmc", "fly.io"),
    "retry.policy": ("retry", "exponential"),
    "ci.pipeline": ("ci", "pipeline"),
}
DECISION_WORDS = ("chốt", "nhớ", "đổi", "dùng", "bỏ")


def classify(text: str) -> tuple[str, str | None]:
    low = text.lower()
    key = next((k for k, ws in KEYWORDS.items() if any(w in low for w in ws)), None)
    if key and any(w in low for w in DECISION_WORDS):
        return "decision", key
    if key:
        return "explanation", key
    return "noise", None


def close(day: str) -> list[Path]:
    print(f"  đọc {len(read_traces())} trace, phân loại từng turn (rule, 0 token):")
    made = []
    for t in read_traces():
        if not t["ts"].startswith(day) or t.get("text_state") != "live":
            continue
        kind, key = classify(t["text"])
        key = t.get("subject") or key
        print(f"    {t['id']}  → {kind:<11} key={key}")
        if kind == "noise":
            continue
        srcs = [f"trace:{t['id']}"]
        for d in re.findall(r"docs/[\w./-]+\.md", t["text"]):
            srcs.append(f"doc:{d}@sha256:{sha12(PROJ / d)}")
        if key == "retry.policy":
            head = run("git", "rev-parse", "--short", "HEAD")
            srcs.append(f"code:{head}#src/config.py")
        nid = f"note_{day}_{key.replace('.', '_')}"
        body = t["text"].rstrip(".")
        write_note(nid, key, body + ".", srcs,
                   "human" if kind == "decision" else "chat")
        print(f"    → {nid}.md   state=unverified   cites {len(srcs)} source(s)")
        made.append(NOTES / f"{nid}.md")
    print(f"  {len(made)} note(s) chờ duyệt; 0 token đã dùng cho việc này")
    return made


# ───────────────────────────────────────────────────── stand-in for P1 `ask`
ROUTES = {"deploy.platform": ("deploy", "ở đâu", "triển khai", "chạy ở"),
          "retry.policy": ("retry", "thử lại"),
          "ci.pipeline": ("ci", "pipeline")}


def ask(question: str) -> dict:
    low = question.lower()
    key = next((k for k, ws in ROUTES.items() if any(w in low for w in ws)), None)
    print(f"  route: {question!r}  →  key={key}")
    env = lint_json()
    by_id = {f["id"]: f for f in env["findings"]}
    cands = [n for n in (parse_note(p) for p in NOTES.glob("*.md")) if n["meta"].get("key") == key]
    live = [n for n in cands if n["meta"].get("state") == "active"]
    blocks, warns = [], []
    for n in live:
        for f in env["findings"]:
            if f["path"].endswith(n["_path"].name):
                (blocks if f["severity"] == "block" else warns if f["severity"] == "warn" else []).append(f)
    if not live:
        verdict, answer, withheld = "block", None, blocks
        caveats = ["chưa có note active nào cho chủ đề này"] + [f"{f['signal']}: {f['why']}" for f in blocks]
    elif blocks:
        verdict, answer, withheld = "block", None, blocks
        caveats = [f"{f['signal']}: {f['why']}" for f in blocks]
    else:
        verdict = "warn" if warns else "ok"
        answer = live[0]["body"].split("\n")[0]
        withheld = []
        caveats = [f"{f['signal']}: {f['why']}" for f in warns]
        caveats += [f"{f['signal']}: {f['why']}" for f in env["findings"]
                    if f["path"].endswith(live[0]["_path"].name) and f["severity"] == "info"]
    cit = []
    for n in ([] if verdict == "block" else live):
        cit.append(f"note:{n['_path'].stem}")
        cit += n["meta"].get("sources", [])
    caveats = list(dict.fromkeys(caveats))
    out = {"contract": "akai/1", "command": "ask", "verdict": verdict,
           "answer": answer, "citations": cit, "caveats": caveats,
           "withheld": [{"id": w["id"], "why": w["signal"]} for w in withheld]}
    print("  " + json.dumps({k: out[k] for k in ("verdict", "answer", "caveats")}, ensure_ascii=False))
    for c in out["citations"]:
        print(f"    cite {c}")
    return out


def resolve(nid: str, **fields) -> None:
    p = NOTES / f"{nid}.md"
    s = p.read_text()
    for k, v in fields.items():
        s = re.sub(rf"^{k}: .*$", f"{k}: {v}", s, count=1, flags=re.M)
    p.write_text(s)
    print(f"  resolve {nid}: " + ", ".join(f"{k}={v}" for k, v in fields.items()))


def rehash(nid: str, doc: str) -> None:
    p = NOTES / f"{nid}.md"
    s = re.sub(rf"(doc:{re.escape(doc)}@sha256:)[0-9a-f]{{12}}", rf"\g<1>{sha12(PROJ / doc)}", p.read_text())
    p.write_text(s)
    print(f"  re-verify {nid}: re-read {doc}, new hash {sha12(PROJ / doc)}")


def recode(nid: str, path: str) -> None:
    p = NOTES / f"{nid}.md"
    head = run("git", "rev-parse", "--short", "HEAD")
    s = re.sub(rf"code:[0-9a-f]+#{re.escape(path)}", f"code:{head}#{path}", p.read_text())
    p.write_text(s)
    print(f"  re-derive {nid}: AOI re-read {path} at {head}")


def expire(tid: str, day: str) -> None:
    for f in TRACES.glob("*.jsonl"):
        lines = []
        for line in f.read_text().splitlines():
            o = json.loads(line)
            if o["id"] == tid:
                o["text"] = f"«verbatim expired {day}»"
                o["text_state"] = "expired"
                o["expired_at"] = day
            lines.append(json.dumps(o, ensure_ascii=False))
        f.write_text("\n".join(lines) + "\n")
    print(f"  expire {tid}: chữ gốc bị xoá, stub còn lại, id vẫn còn")


# ─────────────────────────────────────────────────────────────────── timeline
def setup() -> None:
    if PROJ.exists():
        shutil.rmtree(PROJ)
    (PROJ / "src").mkdir(parents=True)
    (PROJ / "docs").mkdir()
    (PROJ / "src/config.py").write_text('RETRY = {"max": 3, "backoff": "exponential"}\n')
    (PROJ / "docs/deploy.md").write_text("# Deploy\n\nHiện tại: Fly.io, region sin.\n")
    run("git", "init", "-q")
    run("git", "config", "user.email", "demo@akai")
    run("git", "config", "user.name", "demo")
    run("git", "add", "-A")
    run("git", "commit", "-qm", "init")
    (PROJ / ".akai").mkdir(exist_ok=True)
    (PROJ / ".akai/store.json").write_text(json.dumps({
        "format": 1, "project": PROJ.name, "notes": "notes", "docs": ["docs"],
        "traces": ".akai/traces", "freezes": ".akai/freezes.jsonl",
        "created_at": "2026-12-01T09:00:00Z"}, indent=2) + "\n")
    (PROJ / ".akai/.gitignore").write_text("traces/\nproposed/\n")   # D-26: memory stays local
    print(f"  repo {PROJ.name}: 2 file, HEAD {run('git', 'rev-parse', '--short', 'HEAD')}")
    print("  .akai/store.json đánh dấu repo này dùng AKAI (D-24)")
    print("  notes/ rỗng — chưa có note nào, đó là trạng thái hợp lệ")


def main() -> None:
    print("AKAI — một ngày làm việc, chạy thật trên đĩa")
    print(f"root: {PROJ}")

    rule("STEP 0 · day zero · 2026-12-01 09:00 — repo có code và doc, store rỗng")
    setup()

    rule("STEP 1 · 09:12 — chat diễn ra. Chỉ ghi trace, không tóm tắt")
    print("  (ingest = append một dòng JSONL; không LLM, không quyết định giữ/bỏ)")
    t1 = trace("2026-12-01", "09:12", "tqlap", "human",
               "Chốt: deploy lên CMC Cloud, bỏ Fly.io — dữ liệu phải ở VN; runbook là docs/deploy.md")
    t2 = trace("2026-12-01", "09:14", "assistant", "ai",
               "CI hiện chạy GitHub Actions, cache layer nằm ở ghcr.io")
    t3 = trace("2026-12-01", "09:20", "tqlap", "human",
               "Nhớ là retry 3 lần exponential, không phải linear")
    print(f"  → {TRACES / '2026-12-01.jsonl'}  ({len(read_traces())} dòng)")

    rule("STEP 2 · 18:00 — close: gọt cuối ngày")
    close("2026-12-01")

    rule("STEP 3 · 18:01 — lint. Note vừa sinh là 'unverified', chưa được phục vụ")
    show_lint()

    rule("STEP 4 · 18:05 — hỏi trước khi duyệt: cổng phải chặn")
    ask("deploy lên đâu?")

    rule("STEP 5 · 18:10 — người duyệt (đây là chỗ duy nhất state đổi)")
    for nid in ("note_2026-12-01_deploy_platform", "note_2026-12-01_retry_policy"):
        resolve(nid, state="active")
    print("  note CI (nguồn là lời AI, authority=chat) để nguyên unverified:"
          " một lời giải thích không đủ để thành fact")
    show_lint()

    rule("STEP 6 · 18:11 — cùng câu hỏi, giờ có câu trả lời")
    ask("deploy lên đâu?")
    ask("retry mấy lần?")

    rule("STEP 7 · 2026-12-02 10:00 — commit mới đụng docs/deploy.md và src/config.py")
    (DOCS / "deploy.md").write_text("# Deploy\n\nHiện tại: CMC Cloud, region HCM.\n")
    (PROJ / "src/config.py").write_text('RETRY = {"max": 3, "backoff": "exponential", "jitter": 0.2}\n')
    run("git", "add", "-A")
    run("git", "commit", "-qm", "move to CMC, add jitter")
    print(f"  HEAD {run('git', 'rev-parse', '--short', 'HEAD')}")
    print("  hai note cite file đã đổi → warn; note CI không cite gì đã đổi → im lặng")
    show_lint()

    rule("STEP 8 · 10:05 — hỏi trong lúc warn: trả lời được, nhưng phải kèm caveat")
    ask("deploy lên đâu?")
    print("  và CI ở MR: --strict biến warn thành chặn")
    r = subprocess.run(["python3", str(AKAI), "lint", "--root", ".", "--strict"],
                       cwd=PROJ, capture_output=True, text=True)
    print(f"    verdict={json.loads(r.stdout)['verdict']}  exit={r.returncode}")

    rule("STEP 9 · 10:10 — xác minh lại, không phải 'xoá warning'")
    rehash("note_2026-12-01_deploy_platform", "docs/deploy.md")
    recode("note_2026-12-01_retry_policy", "src/config.py")
    show_lint()

    rule("STEP 10 · 2026-12-03 08:00 — người khác nói ngược lại")
    t4 = trace("2026-12-03", "08:00", "teammate", "human",
               "Chốt lại: vẫn giữ Fly.io, chưa chuyển sang CMC")
    print("  chưa có note mới, nhưng trace này nói về deploy.platform sau note cũ:")
    show_lint()

    rule("STEP 11 · 18:00 — close đề xuất note thứ hai cùng key")
    close("2026-12-03")
    print("  người duyệt note mới (chưa supersede note cũ) → hai note active cùng key:")
    resolve("note_2026-12-03_deploy_platform", state="active")
    show_lint()

    rule("STEP 12 · 2026-12-03 18:05 — hỏi lúc có conflict: không được trả lời")
    ask("deploy lên đâu?")

    rule("STEP 13 · 2026-12-03 18:20 — người quyết: note mới thắng")
    resolve("note_2026-12-01_deploy_platform", state="superseded",
            superseded_by="note_2026-12-03_deploy_platform")
    show_lint()
    ask("deploy lên đâu?")

    rule("STEP 14 · 2026-12-04 — một secret vào chat: ghi, rồi cách ly")
    t5 = trace("2026-12-04", "10:02", "new-dev", "human",
               "cái này lấy từ dashboard của db: postgres://app:demo-not-a-real-password@db.internal:5432/shop")
    print("  ingest ghi nguyên văn rồi đánh dấu quarantined: không sửa chữ của người nói, không bỏ lượt nói.")
    show_lint()
    sub("dev review hàng chờ")
    print(run("python3", str(AKAI), "quarantine", "--root", ".", "--text"))
    sub("chọn redact — chữ bị cắt, nhưng có dấu và có người ký")
    print(run("python3", str(AKAI), "quarantine", "--root", ".", "--redact", t5["id"],
              "--by", "tqlap", "--write", "--text"))
    print("  secret_review.at là giờ thật của máy, không lấy từ ngày kịch bản — "
          "một audit mà người gọi tự đưa ngày vào thì không phải audit.")
    print("  lint lại:")
    show_lint()

    rule("STEP 15 · 2027-01-10 (day 40) — trace giải thích hết hạn, chữ gốc bị xoá")
    expire(t2["id"], "2027-01-10")
    print("  trace quyết định thì giữ vĩnh viễn; trace giải thích chỉ giữ khi còn được cite.")
    print("  note CI cite đúng trace đã hết hạn:")
    show_lint()

    rule("STEP 16 · CI — lần cuối: block thì merge bị chặn")
    r = subprocess.run(["python3", str(AKAI), "lint", "--root", ".", "--strict"],
                       cwd=PROJ, capture_output=True, text=True)
    env = json.loads(r.stdout)
    print(f"  verdict={env['verdict']}  exit={r.returncode}  (0 ok · 1 warn · 2 block)")

    rule("KẾT — số note và verdict cuối")
    env = lint_json()
    print(f"  {env['summary']}")
    print(f"  verdict={env['verdict']}")

    print("\n" + "═" * W)
    print("File cuối cùng trên đĩa:")
    for p in sorted(PROJ.rglob("*")):
        if p.is_file() and ".git" not in p.parts:
            print(f"  {p.relative_to(PROJ)}")
    print(f"\nworkdir: {PROJ}")


if __name__ == "__main__":
    main()
