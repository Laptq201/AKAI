#!/usr/bin/env python3
"""PLAN/14, running: the three tiers of `akai ask`, against the real tool.

Nothing here is simulated. Every verdict, caveat, citation and exit code comes from
`AKAI/tools/akai/akai.py`. There is no model in this file and none in the tool: tier 0
copies a paragraph out of a note, tier 2 refuses, and tier 1 refuses because P1 has no
composer yet.

Run: python3 tools/akai/demo/ask.py [--workdir DIR]
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AKAI = Path(__file__).resolve().parents[1] / "akai.py"
sys.path.insert(0, str(AKAI.parent))
import akai as akai_tool  # noqa: E402  — the same normaliser the router uses

WORKDIR = Path(sys.argv[sys.argv.index("--workdir") + 1]) if "--workdir" in sys.argv else None
if WORKDIR is None:
    WORKDIR = Path(tempfile.mkdtemp(prefix="akai-ask-"))
PROJ = WORKDIR.resolve() / "shop-api"
NOTES, DOCS = PROJ / "notes", PROJ / "docs"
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


def note(nid: str, key: str, kind: str, body: str, sources: list[str],
         authority: str = "human") -> None:
    (NOTES / f"{nid}.md").write_text(
        "---\n"
        "format: 1\n"
        f"id: {nid}\n"
        f"key: {key}\n"
        f"type: {kind}\n"
        "state: active\n"
        "valid_from: 2026-12-02\n"
        "created_at: 2026-12-02T00:00:00Z\n"
        "valid_to: null\n"
        "supersedes: []\n"
        "superseded_by: null\n"
        f"authority: {authority}\n"
        "sources:\n" + "".join(f"  - {s}\n" for s in sources) +
        "confidence: 1.0\n"
        "last_verified: 2026-12-02\n"
        "verified_by: manual\n"
        "---\n" + body + "\n")


def ask(question: str, *extra: str, root: Path = PROJ) -> tuple[int, dict, str]:
    r = subprocess.run([sys.executable, str(AKAI), "ask", question, "--root", str(root), *extra],
                       capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout), r.stdout


def show(question: str, *extra: str, root: Path = PROJ) -> tuple[int, dict]:
    code, env, _ = ask(question, *extra, root=root)
    print(f"  $ akai ask \"{question}\"")
    r = subprocess.run([sys.executable, str(AKAI), "ask", question, "--root", str(root),
                        "--text", *extra], capture_output=True, text=True)
    for line in r.stdout.rstrip().splitlines():
        print("    " + line)
    print(f"    exit={code}")
    return code, env


def main() -> None:
    if PROJ.exists():
        shutil.rmtree(PROJ)
    NOTES.mkdir(parents=True)
    DOCS.mkdir(parents=True)

    rule("SETUP · một store nhỏ, sáu note, bốn doc")
    (DOCS / "deploy.md").write_text("Deploy: CMC Cloud, region HCM.\n")
    (DOCS / "retry.md").write_text("Retry: 3 lần, backoff 2s/4s/8s.\n")
    (DOCS / "cache.md").write_text("Cache TTL: 60 giây.\n")
    (DOCS / "ci.md").write_text("CI: GitHub Actions, 4 job.\n")

    note("note_10-deploy", "deploy.platform", "decision",
         "Deploy chạy trên CMC Cloud, không phải Fly.io, vì dữ liệu khách hàng phải nằm trong lãnh thổ VN.",
         [f"doc:docs/deploy.md@sha256:{sha(DOCS / 'deploy.md')}"])
    note("note_11-retry", "retry.policy", "fact",
         "CI retry 3 lần với backoff 2s, 4s, 8s; lỗi 4xx không retry.",
         [f"doc:docs/retry.md@sha256:{sha(DOCS / 'retry.md')}"])
    note("note_12-cache-60", "cache.ttl", "fact",
         "Cache TTL là 60 giây.", [f"doc:docs/cache.md@sha256:{sha(DOCS / 'cache.md')}"])
    note("note_13-cache-300", "cache.ttl", "fact",
         "Cache TTL là 300 giây.", [f"doc:docs/cache.md@sha256:{sha(DOCS / 'cache.md')}"])
    note("note_14-auth", "auth.token", "fact",
         "Token sống 15 phút.", ["doc:docs/missing.md@sha256:deadbeefdead"])
    note("note_15-ci", "ci.pipeline", "fact",
         "CI có 4 job: build, test, lint, deploy.",
         ["doc:docs/ci.md@sha256:000000000000", "trace:trc_aaaaaaaa1111"])
    # Not active: the question routes, the key exists, and there is still nothing to serve.
    note("note_16-search", "search.engine", "fact",
         "Tìm kiếm dùng Postgres FTS5.", [], authority="chat")
    fm = NOTES / "note_16-search.md"
    fm.write_text(fm.read_text().replace("state: active", "state: unverified"))

    (PROJ / ".akai").mkdir()
    (PROJ / ".akai/store.json").write_text(
        json.dumps({"format": 1, "project": "shop-api", "notes": "notes",
                    "docs": "docs", "traces": ".akai/traces"}, indent=2) + "\n")
    (PROJ / ".akai/aliases.jsonl").write_text(json.dumps({
        "h": akai_tool.question_hash("hệ thống chạy trên hạ tầng nào?"),
        "key": "deploy.platform",
        "decider": "llm:claude-x@2026-12-02",
        "approved_by": "tqlap",
        "at": "2026-12-02T18:00:00Z",
    }, ensure_ascii=False) + "\n")

    print("  7 note · 4 doc · 1 store · 1 alias. Không có model nào trong store, trong tool, hay trong demo.")

    rule("TIER 0 · câu hỏi tra cứu, route bằng rule, trả lời nguyên văn")
    print("  Từ khoá 'deploy' nằm trong namespace của key, nên rule route được mà không cần alias.")
    code, env = show("deploy chạy ở đâu?")
    note_text = (NOTES / "note_10-deploy.md").read_text()
    check("verdict ok, exit 0", code == 0 and env["verdict"] == "ok")
    check("tier 0 (không gọi model)", env["ask"]["tier"] == 0)
    check("answer là một đoạn NGUYÊN VĂN của note",
          env["answer"] in note_text)
    check("citation bắt đầu bằng note:<id>", env["citations"][0] == "note:note_10-deploy")
    check("doc được cite kèm sha256", env["citations"][1].startswith("doc:docs/deploy.md@sha256:"))

    sub("chạy lại đúng câu đó: hai lần, hai process, cùng byte")
    _, _, a = ask("deploy chạy ở đâu?")
    _, _, b = ask("deploy chạy ở đâu?")
    ja, jb = json.loads(a), json.loads(b)
    for j in (ja, jb):
        j.pop("generated_at")          # the only field that may differ, and it is not the answer
    check("JSON giống nhau từng byte (bỏ generated_at)",
          json.dumps(ja, sort_keys=True) == json.dumps(jb, sort_keys=True))

    rule("TIER 0 · warn vẫn trả lời, nhưng caveat phải đi kèm")
    print("  note_15 cite một doc đã đổi hash và một trace không có trên máy này:")
    code, env = show("CI có mấy job?")
    sig = [c.split(":", 1)[0] for c in env["caveats"]]
    check("verdict warn, exit 1", code == 1 and env["verdict"] == "warn")
    check("DOC-CHANGED là caveat", "DOC-CHANGED" in sig)
    check("TRACE-LOCAL là info, không block", "TRACE-LOCAL" in sig)
    check("vẫn trả lời", env["answer"].startswith("CI có 4 job"))

    rule("TIER 0 · alias: câu hỏi không chia sẻ token nào với key")
    print("  'hệ thống chạy trên hạ tầng nào?' không có 'deploy' hay 'platform'.")
    print("  Không alias thì block. Alias do LLM đề xuất lúc close, người duyệt, rồi commit.")
    code, env = show("hệ thống chạy trên hạ tầng nào?")
    check("routed_by = alias", env["ask"]["routed_by"] == "alias")
    check("vẫn là tier 0", env["ask"]["tier"] == 0 and code == 0)

    rule("TIER 0 · 'tại sao' trên note quyết định")
    print("  Đoạn đầu của note_10 đã chứa cả quyết định và lý do, nên copy nguyên đoạn là đủ.")
    print("  Đây là quy ước viết note: đoạn đầu phải trả lời đúng câu hỏi mà note tồn tại để trả lời.")
    code, env = show("tại sao deploy ở CMC Cloud?")
    check("tier 0", env["ask"]["tier"] == 0)
    check("câu trả lời có chữ 'vì'", "vì" in (env["answer"] or ""))

    rule("TIER 1 · 'tại sao' trên note fact: không đoán, nhưng có seam cho model")
    print("  note_11 chỉ nói retry là gì, không nói vì sao. Gọi trần thì từ chối:")
    code, env = show("tại sao retry 3 lần?")
    check("tier 1", env["ask"]["tier"] == 1)
    check("verdict block, exit 2", code == 2 and env["verdict"] == "block")
    check("caveat COMPOSE-NOT-IMPLEMENTED",
          any(c.startswith("COMPOSE-NOT-IMPLEMENTED") for c in env["caveats"]))
    check("không có answer", env["answer"] is None)

    sub("--context: gói bằng chứng, có ngân sách, không gọi model")
    code, ctx, _ = ask("tại sao retry 3 lần?", "--context")
    print(f"  tier {ctx['ask']['tier']} · budget {ctx['context']['budget_tokens']} token · "
          f"citations {ctx['context']['citations']}")
    check("context chỉ chứa note và nguồn của note",
          ctx["context"]["citations"][0] == "note:note_11-retry")

    sub("--check: code kiểm câu trả lời của model")
    good = PROJ / "answer-ok.json"
    good.write_text(json.dumps({"answer": "CI retry 3 lần, backoff 2s, 4s, 8s.",
                                "citations": ["note:note_11-retry"]}))
    code, env, _ = ask("tại sao retry 3 lần?", "--check", str(good))
    print(f"  answer: {env['answer']}")
    check("nhận, có caveat COMPOSED", code == 0 and env["caveats"][0].startswith("COMPOSED"))

    bad = PROJ / "answer-bad.json"
    bad.write_text(json.dumps({"answer": "CI retry 5 lần.", "citations": ["note:note_11-retry"]}))
    code, env, _ = ask("tại sao retry 3 lần?", "--check", str(bad))
    print(f"  caveat: {env['caveats'][0]}")
    check("chặn số bịa", code == 2 and "not in the evidence: 5" in env["caveats"][0])

    rule("TIER 1 · câu hỏi cần cân nhắc")
    print("  'nên chọn cái nào' không phải câu tra cứu, kể cả khi note có đủ dữ kiện để trả lời.")
    code, env = show("nên dùng retry 3 hay 5 lần?")
    check("tier 1, block", env["ask"]["tier"] == 1 and code == 2)

    rule("TIER 2 · route không xác định")
    sub("hai key khớp ngang nhau")
    code, env = show("cache và ci chạy thế nào?")
    check("ROUTE-UNCONFIRMED", any(c.startswith("ROUTE-UNCONFIRMED") for c in env["caveats"]))
    check("withheld rỗng, không đoán bừa", env["withheld"] == [])
    sub("không key nào khớp")
    code, env = show("màu chủ đạo của logo là gì?")
    check("ROUTE-UNCONFIRMED", any(c.startswith("ROUTE-UNCONFIRMED") for c in env["caveats"]))

    rule("TIER 2 · route đúng, key tồn tại, nhưng không có note active")
    print("  note_16-search là state 'unverified' và authority 'chat': nó chưa được phép phục vụ.")
    code, env = show("search dùng engine nào?")
    check("NO-EVIDENCE", any(c.startswith("NO-EVIDENCE") for c in env["caveats"]))
    check("không trả lời", env["answer"] is None)

    rule("TIER 2 · conflict: hai note active cùng key")
    code, env = show("cache TTL là bao nhiêu?")
    check("CONFLICT", any(c.startswith("CONFLICT") for c in env["caveats"]))
    check("withheld cả hai note", {w["id"] for w in env["withheld"]} ==
          {"note_12-cache-60", "note_13-cache-300"})
    check("exit 2", code == 2)

    rule("TIER 2 · note có finding block")
    code, env = show("token sống bao lâu?")
    check("DOC-MISSING", any(c.startswith("DOC-MISSING") for c in env["caveats"]))
    check("withheld note_14-auth", [w["id"] for w in env["withheld"]] == ["note_14-auth"])

    rule("SỔ TOKEN · cái gì thực sự vào context")
    code0, e0, _ = ask("deploy chạy ở đâu?")
    payload = json.dumps({k: e0[k] for k in ("answer", "citations", "caveats")}, ensure_ascii=False)
    served = len(payload) // 4
    chat = 40 * 60                     # 40 lượt chat, ~60 token một lượt (giả định ở PLAN/14 §7)
    print(f"  tier 0  context {served:>5} token   model 0 lần   sinh 0 token")
    print(f"  tier 1  context {ctx['context']['budget_tokens']:>5} token   model 1 lần, ngoài tool")
    print(f"  tier 2  context {0:>5} token   model 0 lần")
    print(f"  thay thế: đưa 40 lượt chat vào context = {chat} token, mỗi câu hỏi")
    print(f"  tỉ lệ: {chat / max(served, 1):.0f}× ít token hơn, và không có bước sinh nào để bịa")

    rule("KẾT")
    print(f"  workdir: {PROJ}")
    if FAILED:
        print(f"  {len(FAILED)} FAIL:")
        for f in FAILED:
            print(f"    - {f}")
        raise SystemExit(1)
    print("  tất cả PASS — tier 0/2 không cần model và cho cùng byte; tier 1 chỉ nhận câu trả lời")
    print("  mà code kiểm được: không citation mới, không con số mới.")


if __name__ == "__main__":
    main()
