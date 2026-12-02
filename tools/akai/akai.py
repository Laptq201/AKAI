#!/usr/bin/env python3
"""akai — governed memory runtime, P0: `lint` only.

Deterministic. No network, no model, stdlib only. Every command prints one JSON
object on stdout (see PLAN/09-json-contract.md, contract `akai/1`).

    akai lint --notes AKAI/PLAN --docs paper [--json|--text] [--strict]
    akai version

Exit codes: 0 ok · 1 warn · 2 block · 3 error · 4 store unavailable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.1.0"
CONTRACT = "akai/1"

SEVERITY = {
    "NO-FRONTMATTER": "block",
    "BAD-FORMAT": "block",
    "KEY-MISSING": "block",
    "UNVERIFIED": "block",
    "BAD-STATE": "block",
    "CONFLICT": "block",
    "BROKEN-CITE": "block",
    "DOC-MISSING": "block",
    "CITATION-GONE": "block",
    "QUARANTINED": "block",
    "TRACE-LOCAL": "info",
    "UNREDACTED": "block",
    "DOC-CHANGED": "warn",
    "CODE-CHANGED": "warn",
    "NEW-EVIDENCE": "warn",
    "UNROUTED": "warn",
    "UNTRACKED-VENDOR": "warn",
    "DANGLING": "warn",
    "ATTESTED": "info",
    "UNCLASSIFIED": "info",
    # Raised by `ask`, never by `lint`: the three reasons a question gets no answer (PLAN/14 §1).
    "ROUTE-UNCONFIRMED": "block",
    "NO-EVIDENCE": "block",
    "COMPOSE-NOT-IMPLEMENTED": "block",
}
STATES = {"active", "superseded", "archived", "deleted", "unverified"}
TYPES = {"decision", "fact", "preference", "reference", "proposal", "question"}
AUTHORITIES = {"code", "doc", "human", "human-attested", "chat"}
SOURCE_KINDS = {"code", "doc", "trace", "ext"}
# The citation grammar, frozen in 09 §5 and 13 §5. A citation that does not match its
# own shape cannot be checked, so it is BAD-FORMAT rather than a silent BROKEN-CITE.
CITE = {
    "code": re.compile(r"code:([0-9a-f]{4,40})#([^#\s]+)"),
    "doc": re.compile(r"doc:([^@\s]+)@sha256:([0-9a-f]{12})"),
    "trace": re.compile(r"trace:(trc_[0-9a-f]{8,})"),
    "ext": re.compile(r"ext:(https?://[^@\s]+)@sha256:([0-9a-f]{12})"),
}
CITE_SHAPE = {
    "code": "code:<commit>#<path>",
    "doc": "doc:<path>@sha256:<12 hex>",
    "trace": "trace:<trace_id>",
    "ext": "ext:<url>@sha256:<12 hex>",
}
KEY_RE = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_][a-z0-9_-]*)+")
ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]{2,63}")
STORE_FILE = ".akai/store.json"
STORE_REQUIRED = ("format", "project", "notes", "traces")
TRACE_ROLES = {"human", "ai", "tool", "system"}
TEXT_STATES = {"live", "cold", "expired", "quarantined"}
PLACEHOLDER = "\u00absecret:{kind}\u00bb"

# High precision only: a false positive blocks a real turn, and a check that cries wolf
# gets turned off. Ordered longest-first so a private key is not cut in the middle.
SECRETS = {
    "private_key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    # the user:pass part only, so the marker sits where the credential was and the URL stays readable
    "uri_credentials": r"(?<=://)[^\s/:@\u00ab]+:[^\s/@\u00ab]+(?=@)",
    "aws_access_key": r"\bAKIA[0-9A-Z]{16}\b",
    "github_token": r"\bgh[pousr]_[A-Za-z0-9]{36,}\b",
    "jwt": r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b",
    "bearer": r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}",
    "api_key": r"\b(?:sk|rk)-(?:proj-)?[A-Za-z0-9_-]{20,}\b",
    "password_param": r"[?&](?:password|passwd|pwd|api_key|apikey|token)=[^&\s]+",
}
COMBINED = re.compile("|".join(f"(?P<{k}>{v})" for k, v in SECRETS.items()), re.I)


def _secret_matches(text: str):
    """One pass over every pattern. A match that overlaps an existing marker is not a secret."""
    for m in COMBINED.finditer(text or ""):
        if "\u00ab" in m.group(0):
            continue
        yield m


def find_secrets(text: str) -> list[str]:
    """Which kinds of secret appear in `text`, in a stable order. Never returns duplicates."""
    out: list[str] = []
    for m in _secret_matches(text):
        if m.lastgroup not in out:
            out.append(m.lastgroup)
    return out


def redact_text(text: str) -> str:
    """Replace every secret with a visible marker: the turn survives, the secret does not."""
    text, out, pos = text or "", [], 0
    for m in _secret_matches(text):
        out.append(text[pos:m.start()])
        out.append(PLACEHOLDER.format(kind=m.lastgroup))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)


# ----------------------------------------------------------------- envelope
def envelope(command: str, **kw) -> dict:
    base = {
        "contract": CONTRACT,
        "command": command,
        "tool": {"name": "akai", "version": VERSION, "contract": CONTRACT},
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scope": [],
        "verdict": "ok",
        "summary": {"notes": 0, "docs": 0, "servable": 0, "warn": 0, "block": 0, "info": 0, "signals": 0},
        "findings": [],
        "answer": None,
        "citations": [],
        "caveats": [],
        "withheld": [],
        "store": None,
        "ask": None,
        "error": None,
        "next_actions": [],
    }
    base.update(kw)
    return base


def fail(command: str, code: str, message: str, fix: str = "") -> dict:
    return envelope(command, verdict="error", error={"code": code, "message": message, "fix": fix})


EXIT = {"ok": 0, "warn": 1, "block": 2, "error": 3}


# ----------------------------------------------------------------- notes
def parse_note(path: Path) -> dict:
    text = path.read_text(errors="replace")
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {"_frontmatter": False, "body": text}
    meta: dict = {"_frontmatter": True, "sources": []}
    cur = None
    for line in m.group(1).split("\n"):
        if not line.strip():
            continue
        if line.startswith("  - ") or line.startswith("- "):
            if cur:
                meta[cur].append(line.split("- ", 1)[1].strip())
            continue
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip()
        if v == "":
            cur, meta[k] = k, []
        elif v.startswith("[") and v.endswith("]"):
            cur = None
            meta[k] = [x.strip() for x in v[1:-1].split(",") if x.strip()]
        else:
            cur, meta[k] = None, (None if v == "null" else v)
    meta["body"] = m.group(2)
    return meta


def git_last_commit(top: Path | None, path: Path) -> str | None:
    if not top:
        return None
    try:
        out = subprocess.run(
            ["git", "-C", str(top), "log", "-1", "--format=%cs", "--", str(path.relative_to(top))],
            capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() or None
    except Exception:
        return None


def git_head(top: Path | None) -> str | None:
    if not top:
        return None
    try:
        return subprocess.run(
            ["git", "-C", str(top), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip() or None
    except Exception:
        return None


def finding(nid: str, path: str, signal: str, why: str, fix: str = "", **evidence) -> dict:
    sev = SEVERITY[signal]
    return {
        "id": nid,
        "path": path,
        "signal": signal,
        "severity": sev,
        "blocking": sev == "block",
        "why": why,
        "evidence": evidence,
        "fix": fix,
    }


class StoreError(Exception):
    """A .akai/store.json exists but cannot be trusted."""


def find_store(start: Path) -> tuple[Path, dict, Path] | None:
    """Walk up like git; the nearest .akai/store.json wins. Returns (root, data, file)."""
    for d in [start.resolve(), *start.resolve().parents]:
        f = d / STORE_FILE
        if not f.is_file():
            continue
        try:
            data = json.loads(f.read_text())
        except json.JSONDecodeError as e:
            raise StoreError(f"{f} is not JSON: {e}") from e
        if not isinstance(data, dict):
            raise StoreError(f"{f} is not an object")
        missing = [k for k in STORE_REQUIRED if k not in data]
        if missing:
            raise StoreError(f"{f} is missing {', '.join(missing)}")
        if str(data["format"]) != "1":
            raise StoreError(f"{f} says format {data['format']!r}; this tool reads format 1")
        return d, data, f
    return None


def store_counts(root: Path, data: dict) -> dict:
    def md(d):
        p = root / d
        return len(list(p.rglob("*.md"))) if p.is_dir() else 0

    def files(d):
        p = root / d
        return sum(1 for f in p.rglob("*") if f.is_file()) if p.is_dir() else 0

    traces = 0
    tp = root / data.get("traces", ".akai/traces")
    if tp.is_dir():
        for f in tp.rglob("*.jsonl"):
            traces += sum(1 for line in f.read_text().splitlines() if line.strip())
    fp = root / data.get("freezes", ".akai/freezes.jsonl")
    freezes = sum(1 for line in fp.read_text().splitlines() if line.strip()) if fp.is_file() else 0
    return {"notes": md(data.get("notes", "notes")),
            "docs": sum(files(d) for d in data.get("docs", []) or []),
            "traces": traces, "freezes": freezes}


TRACE_REQUIRED = ("v", "id", "ts", "actor", "role", "text", "text_state")


def load_traces(dirs: list[str], root: Path | None = None) -> tuple[dict, list[dict]]:
    """id -> trace object. A trace is the atom of evidence: immutable, append-only."""
    out: dict[str, dict] = {}
    findings: list[dict] = []
    for d in dirs:
        base = Path(d) if Path(d).is_absolute() else (root or Path.cwd()) / d
        for f in sorted(base.rglob("*.jsonl")):
            bad: list[str] = []
            for i, line in enumerate(f.read_text().splitlines(), 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    bad.append(f"line {i}: not JSON")
                    continue
                if not isinstance(obj, dict):
                    bad.append(f"line {i}: not an object")
                    continue
                missing = [k for k in TRACE_REQUIRED if k not in obj]
                if missing:
                    bad.append(f"line {i}: missing {', '.join(missing)}")
                elif obj["v"] != 1:
                    bad.append(f"line {i}: v={obj['v']!r}, this tool reads v=1")
                elif obj.get("role") not in TRACE_ROLES:
                    bad.append(f"line {i}: role={obj.get('role')!r}")
                elif obj.get("text_state") not in TEXT_STATES:
                    bad.append(f"line {i}: text_state={obj.get('text_state')!r}")
                else:
                    out[obj["id"]] = obj
                    rel = str(f.relative_to(root)) if root and f.is_relative_to(root) else str(f)
                    if obj["text_state"] == "quarantined":
                        kinds = ", ".join(obj.get("secret") or find_secrets(obj.get("text", ""))) or "unknown"
                        findings.append(finding(
                            obj["id"], rel, "QUARANTINED",
                            f"held for secret review since {obj['ts'][:10]} ({kinds}); not servable",
                            f"akai quarantine --redact {obj['id']} --write, or --keep {obj['id']} --by <you> --write"))
                    elif ((obj.get("secret_review") or {}).get("decision") != "keep"
                          and find_secrets(obj.get("text", ""))):
                        kinds = ", ".join(find_secrets(obj["text"]))
                        findings.append(finding(
                            obj["id"], rel, "UNREDACTED",
                            f"live trace still contains a secret ({kinds}) and no human signed off on keeping it",
                            f"akai quarantine --redact {obj['id']} --write"))
            if bad:
                rel = str(f.relative_to(root)) if root and f.is_relative_to(root) else str(f)
                shown = "; ".join(bad[:3]) + (f"; +{len(bad) - 3} more" if len(bad) > 3 else "")
                findings.append(finding(f.stem, rel, "BAD-FORMAT",
                                        f"trace line does not match format 1: {shown}",
                                        "see PLAN/13-formats.md §2", bytes=f.stat().st_size))
    return out, findings


def git_path_changed(top: Path | None, since: str, path: str, head: str | None) -> bool:
    """Did `path` change between `since` and HEAD? Unknown revision means yes (fail safe)."""
    if not top or not head:
        return True
    try:
        r = subprocess.run(["git", "-C", str(top), "diff", "--name-only", f"{since}..{head}", "--", path],
                           capture_output=True, text=True, timeout=5)
    except Exception:
        return True
    if r.returncode != 0:
        return True
    return bool(r.stdout.strip())


def lint_notes(root: Path, notes_dir: Path, traces: dict[str, dict] | None = None) -> tuple[list[dict], dict]:
    top = None
    try:
        r = subprocess.run(["git", "-C", str(notes_dir), "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            top = Path(r.stdout.strip())
    except Exception:
        pass
    head = git_head(top)

    files = sorted(notes_dir.rglob("*.md"))
    notes = []
    for f in files:
        n = parse_note(f)
        n["_path"] = f
        n["_id"] = f.stem
        n["_rel"] = str(f.relative_to(root)) if f.is_relative_to(root) else str(f)
        notes.append(n)

    by_id = {n["_id"]: n for n in notes}
    active_keys: dict[str, int] = {}
    for n in notes:
        if n.get("_frontmatter") and n.get("state") == "active":
            active_keys[n.get("key", n["_id"])] = active_keys.get(n.get("key", n["_id"]), 0) + 1

    out: list[dict] = []
    for n in notes:
        p = n["_path"]
        rel = n["_rel"]
        last = git_last_commit(top, p)
        ev = {"bytes": p.stat().st_size, "last_commit": last, "head": head}

        if not n.get("_frontmatter"):
            out.append(finding(n["_id"], rel, "NO-FRONTMATTER",
                               "cannot be verified or superseded: no state, no source, no valid_from",
                               "add frontmatter: state, key, sources, valid_from, authority", **ev))
            continue

        problems = []
        if str(n.get("format")) != "1":
            problems.append("format must be 1")
        if n.get("id") != p.stem:
            problems.append(f"id={n.get('id')!r} must equal the file stem {p.stem!r}")
        elif not ID_RE.fullmatch(str(n.get("id"))):
            problems.append("id does not match ^[a-z0-9][a-z0-9_-]{2,63}$")
        if n.get("key") and not KEY_RE.fullmatch(str(n.get("key"))):
            problems.append(f"key={n.get('key')!r} is not namespace.topic")
        if n.get("type") not in TYPES:
            problems.append(f"type={n.get('type')!r} is not one of {', '.join(sorted(TYPES))}")
        if n.get("authority") not in AUTHORITIES:
            problems.append(f"authority={n.get('authority')!r} is not one of {', '.join(sorted(AUTHORITIES))}")
        if not n.get("valid_from"):
            problems.append("valid_from is required")
        if not n.get("created_at"):
            problems.append("created_at is required")
        for s_ in n.get("sources") or []:
            kind = str(s_).split(":", 1)[0]
            if kind not in SOURCE_KINDS:
                problems.append(f"source {s_!r}: only code/doc/trace/ext may be cited here")
            elif not CITE[kind].fullmatch(str(s_)):
                problems.append(f"source {s_!r} does not match {CITE_SHAPE[kind]}")
        if problems:
            out.append(finding(n["_id"], rel, "BAD-FORMAT",
                               "frontmatter does not match format 1: " + "; ".join(problems),
                               "see PLAN/13-formats.md §3-5, then fix the field named above", **ev))

        state = n.get("state")
        if state not in STATES:
            out.append(finding(n["_id"], rel, "BAD-STATE", f"unknown state={state!r}",
                               "use one of: " + ", ".join(sorted(STATES)), **ev))
            continue
        if state == "active" and n.get("authority") == "chat":
            out.append(finding(n["_id"], rel, "BAD-STATE",
                               "active note whose only authority is chat; that is a belief, not a fact",
                               "attach a code/doc/human source, or leave it unverified", **ev))
        if state == "active" and n.get("valid_to"):
            out.append(finding(n["_id"], rel, "BAD-STATE", f"active but valid_to={n['valid_to']}",
                               "set state=superseded, or valid_to=null", **ev))
        srcs = n.get("sources") or []
        if state == "active" and (not srcs or all(x.startswith("human:") for x in srcs)):
            why = ("active with no source" if not srcs
                   else "source is a bare human: name; that is not evidence")
            out.append(finding(n["_id"], rel, "UNVERIFIED", why,
                               "add trace:/doc:/code:, or write the decision down so it becomes a trace",
                               **ev))
        if state == "active" and not n.get("key"):
            out.append(finding(n["_id"], rel, "KEY-MISSING", "active note without key; conflicts cannot be detected",
                               "add key: <topic.name>", **ev))
        if n.get("authority") == "human-attested":
            out.append(finding(n["_id"], rel, "ATTESTED",
                               "rests on a later recollection, not a contemporaneous record",
                               "none: always shown as a caveat", **ev))
        if state == "active" and active_keys.get(n.get("key", n["_id"]), 0) > 1:
            out.append(finding(n["_id"], rel, "CONFLICT",
                               f"{active_keys[n.get('key', n['_id'])]} active notes on key={n.get('key')}",
                               "human picks the survivor; mark the other superseded", **ev))
        sb = n.get("superseded_by")
        if state == "superseded" and not sb:
            out.append(finding(n["_id"], rel, "DANGLING", "superseded without superseded_by",
                               "point superseded_by at the surviving note", **ev))
        if sb and sb not in by_id:
            out.append(finding(n["_id"], rel, "DANGLING", f"superseded_by={sb} does not exist",
                               "fix the id, or add the note it points to", **ev))
        for s in n.get("sources") or []:
            kind, _, rest = s.partition(":")
            if kind == "doc":
                dpath, _, want = rest.partition("@sha256:")
                d = (root / dpath) if not Path(dpath).is_absolute() else Path(dpath)
                if not d.exists():
                    out.append(finding(n["_id"], rel, "DOC-MISSING", f"{dpath} not found",
                                       "restore the doc, or drop the citation", **ev))
                elif want and hashlib.sha256(d.read_bytes()).hexdigest()[:12] != want:
                    out.append(finding(n["_id"], rel, "DOC-CHANGED",
                                       f"{dpath} changed since the note cited sha256:{want}",
                                       "re-read the doc, then update the note and the hash", **ev))
            elif kind == "trace":
                t = (traces or {}).get(rest)
                if not t:
                    # A trace is a personal record (D-26): absence here is the normal case,
                    # not a broken citation. The note is what other machines get.
                    out.append(finding(n["_id"], rel, "TRACE-LOCAL",
                                       f"trace:{rest} is not in this machine's trace store; "
                                       "traces are personal and never committed",
                                       "none: the note stands on its own; the raw turn is on the author's machine",
                                       **ev))
                elif t.get("text_state") == "quarantined":
                    out.append(finding(n["_id"], rel, "QUARANTINED",
                                       f"trace:{rest} is held for secret review, so it cannot back a claim",
                                       "resolve the trace first: akai quarantine --redact " + rest,
                                       **ev))
                elif t.get("text_state") == "expired":
                    out.append(finding(n["_id"], rel, "CITATION-GONE",
                                       f"trace:{rest} expired on {t.get('expired_at', '?')}; verbatim text is gone",
                                       "re-verify the claim from a live source, then re-cite", **ev))
            elif kind == "code":
                sha, _, cpath = rest.partition("#")
                if head and not head.startswith(sha) and git_path_changed(top, sha, cpath, head):
                    out.append(finding(n["_id"], rel, "CODE-CHANGED",
                                       f"verified on {sha}, HEAD is {head}, and {cpath} changed since",
                                       "re-derive code facts (AOI) and update the citation", **ev))

        if state == "active" and (n.get("created_at") or n.get("valid_from")) and traces:
            own = {x.split(":", 1)[1] for x in (n.get("sources") or []) if x.startswith("trace:")}
            for tid, t in traces.items():
                if tid in own or t.get("text_state") == "expired":
                    continue
                since = n.get("created_at") or n["valid_from"]
                if t.get("subject") == n.get("key") and str(t.get("ts", "")) > str(since):
                    out.append(finding(n["_id"], rel, "NEW-EVIDENCE",
                                       f"trace:{tid} ({t.get('ts')}) speaks to {t.get('subject')} after this note",
                                       "review it, then supersede this note or confirm it", trace=tid, **ev))

    meta = {"files": len(files), "notes": len(notes),
            "active_paths": [n["_rel"] for n in notes
                             if n.get("_frontmatter") and n.get("state") == "active"]}
    return out, meta


def scan_docs(root: Path, docs_dir: Path) -> tuple[list[dict], dict]:
    files = sorted(f for f in docs_dir.rglob("*") if f.is_file())
    by_hash: dict[str, list[tuple[str, int]]] = {}
    total = 0
    for f in files:
        size = f.stat().st_size
        total += size
        h = hashlib.sha256(f.read_bytes()).hexdigest()[:12]
        rel = str(f.relative_to(root)) if f.is_relative_to(root) else str(f)
        by_hash.setdefault(h, []).append((rel, size))
    dups = []
    for h, group in by_hash.items():
        if len(group) < 2:
            continue
        first, size = group[0]
        for rel, _ in group[1:]:
            why = (f"empty file ({size} bytes), identical to {first}" if size == 0
                   else f"identical to {first} (sha256:{h})")
            dups.append(finding(Path(rel).stem, rel, "UNCLASSIFIED", why,
                                "keep one copy; identical content is the same evidence",
                                sha256=h, duplicate_of=first, bytes=size))
    return dups, {"files": len(files), "bytes": total, "unique": len(by_hash)}


def lint_vendor(root: Path) -> list[dict]:
    """Every file under vendor/ needs a line in PROVENANCE.md (D-21)."""
    v = root / "vendor"
    if not v.is_dir():
        return []
    prov = root / "PROVENANCE.md"
    text = prov.read_text() if prov.exists() else ""
    out = []
    for f in sorted(p for p in v.rglob("*") if p.is_file()):
        rel = str(f.relative_to(root))
        if rel in text:
            continue
        out.append(finding(Path(rel).stem, rel, "UNTRACKED-VENDOR",
                           "no line in PROVENANCE.md",
                           "add: <path> | <upstream> @ <commit> | <licence> | <what changed>",
                           bytes=f.stat().st_size))
    return out



# ----------------------------------------------------------------- secrets
def trace_files(dirs: list[str], root: Path) -> list[Path]:
    out: list[Path] = []
    for d in dirs:
        base = Path(d) if Path(d).is_absolute() else root / d
        if base.is_dir():
            out += sorted(base.rglob("*.jsonl"))
    return out


def iter_traces(paths: list[Path]):
    for f in paths:
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and obj.get("id"):
                yield f, obj


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_user(top: Path) -> str:
    try:
        r = subprocess.run(["git", "-C", str(top), "config", "user.name"],
                           capture_output=True, text=True, timeout=5)
        return r.stdout.strip()
    except Exception:
        return ""


def rewrite_trace(path: Path, tid: str, new: dict) -> None:
    """Replace exactly one line, leaving every other byte of the file alone."""
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                o = None
            if isinstance(o, dict) and o.get("id") == tid:
                out.append(json.dumps(new, ensure_ascii=False))
                continue
        out.append(line)
    path.write_text("\n".join(out) + "\n")


def cmd_quarantine(args) -> int:
    root = Path(args.root).resolve()
    store: dict = {}
    if not args.traces:
        try:
            found = find_store(root)
        except StoreError as e:
            print(json.dumps(fail("quarantine", "STORE_INVALID", str(e), "fix .akai/store.json"),
                             ensure_ascii=False))
            return 3
        if found:
            root, store, _ = found
    dirs = list(args.traces) or [store.get("traces", ".akai/traces")]
    paths = trace_files(dirs, root)
    if not paths:
        print(json.dumps(fail("quarantine", "NOT_FOUND", f"no *.jsonl under {', '.join(dirs)}",
                              "pass --traces <dir>, or create the store"), ensure_ascii=False))
        return 3

    all_traces = list(iter_traces(paths))
    pending = [(f, o) for f, o in all_traces if o.get("text_state") == "quarantined"]
    tid = args.redact or args.keep

    if not tid:
        findings = []
        for f, o in pending:
            kinds = ", ".join(o.get("secret") or find_secrets(o.get("text", ""))) or "unknown"
            findings.append(finding(o["id"], str(f), "QUARANTINED",
                                    f"held since {o['ts'][:10]} ({kinds}); not servable",
                                    f"akai quarantine --redact {o['id']} --write"))
        verdict = "block" if pending else "ok"
        env = envelope("quarantine", verdict=verdict, findings=findings,
                       summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0,
                                "block": len(pending), "info": 0, "signals": len(pending)},
                       next_actions=([{"command": "akai quarantine --redact <id> --write",
                                       "why": f"{len(pending)} trace(s) wait for a human"}]
                                     if pending else []))
        if args.text:
            print(f"akai quarantine ({CONTRACT}) — verdict: {verdict.upper()}")
            if not pending:
                print("  nothing held: no trace is waiting for secret review")
            for f_, o in pending:
                kinds = ", ".join(o.get("secret") or find_secrets(o.get("text", ""))) or "unknown"
                print(f"  HOLD {o['id']}  {o['ts'][:16]}  {o.get('actor')}  [{kinds}]")
                print(f"       {redact_text(o['text'])[:100]}")   # never echo the value itself
        else:
            print(json.dumps(env, ensure_ascii=False, indent=2))
        return EXIT[verdict]

    hit = [(f, o) for f, o in all_traces if o["id"] == tid]
    if not hit:
        print(json.dumps(fail("quarantine", "NOT_FOUND", f"no trace with id {tid}",
                              "akai quarantine  — lists the ids"), ensure_ascii=False))
        return 3
    f, obj = hit[0]
    if obj.get("text_state") != "quarantined":
        print(json.dumps(fail("quarantine", "NOT_QUARANTINED",
                              f"{tid} has text_state={obj.get('text_state')!r}, not quarantined",
                              "only a held trace can be resolved"), ensure_ascii=False))
        return 3

    by = args.by or git_user(root)
    decision = "redact" if args.redact else "keep"
    if decision == "keep" and not by:
        print(json.dumps(fail("quarantine", "USAGE", "keeping a secret needs a name in the record",
                              "pass --by <you>"), ensure_ascii=False))
        return 3

    new = dict(obj)
    new["secret_review"] = {"by": by or "unknown", "at": today(), "decision": decision}
    new["text_state"] = "live"
    if decision == "redact":
        kinds = obj.get("secret") or find_secrets(obj.get("text", ""))
        new["redacted"] = True
        new["redactions"] = kinds
        new["text"] = redact_text(obj.get("text", ""))

    if args.text or not args.write:
        print(f"akai quarantine ({CONTRACT}) — {decision} {tid}" + ("" if args.write else "  [dry run]"))
        print(f"  file    {f}")
        print(f"  kinds   {', '.join(obj.get('secret') or find_secrets(obj.get('text', '')))}")
        if decision == "redact":
            print(f"  after   {new['text']}")
        else:
            print("  after   (unchanged; verbatim, on the record)")
        print(f"  record  secret_review={new['secret_review']}")
    if not args.write:
        print("  (pass --write to apply)")
        return 0
    rewrite_trace(f, tid, new)
    if not args.text:
        print(json.dumps(envelope("quarantine", summary={
            "notes": 0, "docs": 0, "servable": 0, "warn": 0, "block": 0, "info": 0, "signals": 0},
            findings=[], next_actions=[{"command": "akai lint", "why": "confirm the store is clean"}]),
            ensure_ascii=False, indent=2))
    else:
        print("  applied")
    return 0



# ----------------------------------------------------------------- ask
# PLAN/14. Three tiers, and only one of them is allowed to call a model. Tier 0 copies a
# paragraph out of a note; tier 2 refuses; tier 1 (composition) is not in P1.
#
# Words are stored already normalised (no diacritics, lower case): every comparison below is
# against normalise(question), so the lists and the question live in the same shape.
WHY_WORDS = ("tai sao", "vi sao", "why", "ly do")
CHOICE_WORDS = ("nen chon", "so sanh", "hay hon", "tot hon", "which", "trade off", "tradeoff", "nen dung")


def normalise(text: str) -> str:
    """Case, diacritics and punctuation out. The shape both the hash and the word match want."""
    s = unicodedata.normalize("NFKD", text or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("\u0111", "d").replace("\u0110", "D")
    s = re.sub(r"[^\w\s]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def question_hash(text: str) -> str:
    return hashlib.sha256(normalise(text).encode()).hexdigest()[:16]


def load_aliases(path: Path) -> dict[str, str]:
    """h -> key. The table an LLM fills in at close and a human approves (PLAN/14 §2)."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(o, dict) and o.get("h") and o.get("key"):
            out[o["h"]] = o["key"]
    return out


def route(question: str, keys: list[str], aliases: dict[str, str]) -> tuple[str | None, str]:
    """A seam, not a policy: rules today, an LLM at close tomorrow, same return shape.

    Returns (key, how) with how in {alias, rule, ambiguous, none}. The rule scores a key by
    how many of its namespace segments appear in the question, and takes a unique maximum.
    A tie is a refusal, never a coin flip: two plausible keys mean the question is underspecified.
    """
    h = question_hash(question)
    if h in aliases and aliases[h] in keys:
        return aliases[h], "alias"
    words = set(normalise(question).split())
    score = {k: sum(1 for seg in k.split(".") if seg in words) for k in keys}
    best = max(score.values(), default=0)
    if best == 0:
        return None, "none"
    winners = sorted(k for k, v in score.items() if v == best)
    if len(winners) == 1:
        return winners[0], "rule"
    return None, "ambiguous"


def first_paragraph(body: str) -> str:
    """The claim, verbatim. No sentence is chosen, no word is changed: a slice, not a summary.

    The convention the notes already follow is that the first paragraph answers "what is it".
    Tier 0 may only copy; if the answer is not in this slice, the question goes to tier 1.
    """
    out: list[str] = []
    for line in (body or "").splitlines():
        if line.strip():
            out.append(line.rstrip())
        elif out:
            break
    return "\n".join(out).strip()


def cmd_ask(args) -> int:
    root = Path(args.root).resolve()
    store: dict = {}
    notes_dirs, trace_dirs = list(args.notes), list(args.traces)
    if not notes_dirs:
        try:
            found = find_store(root)
        except StoreError as e:
            print(json.dumps(fail("ask", "STORE_INVALID", str(e), "fix .akai/store.json"),
                             ensure_ascii=False))
            return 3
        if found:
            root, store, _ = found
            notes_dirs = [store.get("notes", "notes")]
            trace_dirs = trace_dirs or [store.get("traces", ".akai/traces")]
    if not notes_dirs:
        print(json.dumps(fail("ask", "USAGE", "no notes directory",
                              "pass --notes <dir>, or create a store"), ensure_ascii=False))
        return 3
    alias_path = Path(args.aliases) if args.aliases else root / store.get("aliases", ".akai/aliases.jsonl")

    notes: list[dict] = []
    findings: list[dict] = []
    scope: list[dict] = []
    traces, trace_findings = load_traces(trace_dirs, root)
    for d in notes_dirs:
        p = (root / d).resolve()
        if not p.exists():
            print(json.dumps(fail("ask", "NOT_FOUND", f"--notes {d} does not exist", "check the path"),
                             ensure_ascii=False))
            return 3
        fs, _ = lint_notes(root, p, traces)
        findings += fs
        files = sorted(p.rglob("*.md"))
        scope.append({"path": d, "kind": "notes", "files": len(files)})
        for f in files:
            n = parse_note(f)
            n["_path"], n["_id"] = f, f.stem
            n["_rel"] = str(f.relative_to(root)) if f.is_relative_to(root) else str(f)
            notes.append(n)
    findings += trace_findings

    keys = sorted({n["key"] for n in notes if n.get("key")})
    key, how = route(args.question, keys, load_aliases(alias_path))

    # The gate. Default is refusal: a tier is earned, never assumed.
    verdict, tier, answer = "block", 2, None
    citations: list[str] = []
    caveats: list[str] = []
    withheld: list[dict] = []
    actions: list[dict] = []

    if not key:
        why = ("two keys match equally; a human has to say which"
               if how == "ambiguous" else "no key matches the question")
        caveats.append(f"ROUTE-UNCONFIRMED: {why}")
        actions.append({"command": "akai close --phase plan",
                        "why": "an LLM may propose an alias at close; a human approves it"})
    else:
        active = [n for n in notes if n.get("key") == key and n.get("state") == "active"]
        if not active:
            caveats.append(f"NO-EVIDENCE: no active note on {key}")
            actions.append({"command": "akai close --phase plan",
                            "why": "distil a note from the traces before answering this"})
        elif len(active) > 1:
            caveats.append(f"CONFLICT: {len(active)} active notes on {key}; a human picks the survivor")
            withheld = [{"id": n["_id"], "why": "CONFLICT"} for n in active]
            actions.append({"command": "akai resolve --key " + key,
                            "why": "one key, one active note; the tool proposes, a human confirms"})
        else:
            n = active[0]
            nf = [f for f in findings if f["path"] == n["_rel"]]
            blocks = [f for f in nf if f["severity"] == "block"]
            body = first_paragraph(n.get("body") or "")
            if blocks:
                caveats += [f"{f['signal']}: {f['why']}" for f in blocks]
                withheld = [{"id": n["_id"], "why": f["signal"]} for f in blocks]
            elif not body:
                caveats.append(f"NO-EVIDENCE: {n['_id']} has no body to copy")
                withheld = [{"id": n["_id"], "why": "NO-EVIDENCE"}]
            else:
                q = normalise(args.question)
                judgement = [w for w in CHOICE_WORDS if w in q]
                reason = [w for w in WHY_WORDS if w in q]
                if judgement or (reason and n.get("type") != "decision"):
                    # Tier 1. The note is good; the question needs a sentence that is not in
                    # the note. P1 refuses instead of composing, so the refusal is honest.
                    tier = 1
                    caveats.append("COMPOSE-NOT-IMPLEMENTED: the note answers a different question "
                                   "than the one asked; P1 refuses rather than paraphrases")
                    actions.append({"command": "akai ask --compose (P2)",
                                    "why": "this needs one generated answer over the note, not a lookup"})
                else:
                    answer = body
                    citations = [f"note:{n['_id']}"] + list(n.get("sources") or [])
                    warns = [f for f in nf if f["severity"] == "warn"]
                    infos = [f for f in nf if f["severity"] == "info"]
                    caveats = [f"{f['signal']}: {f['why']}" for f in warns + infos]
                    verdict, tier = ("warn" if warns else "ok"), 0

    def count(sev: str) -> int:
        return sum(1 for c in caveats if SEVERITY.get(c.split(":", 1)[0]) == sev)

    env = envelope(
        "ask", verdict=verdict, scope=scope,
        answer=answer, citations=citations, caveats=caveats, withheld=withheld,
        ask={"tier": tier, "key": key, "routed_by": how, "question": args.question},
        summary={"notes": len(notes), "docs": 0, "servable": 1 if answer else 0,
                 "warn": count("warn"), "block": count("block"), "info": count("info"),
                 "signals": 0},
        next_actions=actions,
    )
    if args.text:
        print(render_ask(env, args.question))
    else:
        print(json.dumps(env, ensure_ascii=False, indent=2))
    return EXIT[verdict]


# ----------------------------------------------------------------- output

TIER_NAME = {0: "serve (0 tokens, no model)", 1: "compose (one model call)",
             2: "refuse (0 tokens, no model)"}


def render_ask(env: dict, question: str) -> str:
    a = env["ask"] or {}
    lines = [f"akai ask ({env['contract']}) — verdict: {env['verdict'].upper()}"
             f"   tier {a.get('tier')}: {TIER_NAME.get(a.get('tier'), '?')}"]
    lines.append(f"  question  {question}")
    lines.append(f"  route     {a.get('key') or '-'}   ({a.get('routed_by')})")
    if env["answer"]:
        for i, ln in enumerate(env["answer"].splitlines()):
            lines.append(("  answer    " if i == 0 else "            ") + ln)
    else:
        lines.append("  answer    (withheld)")
    for c in env["citations"]:
        lines.append(f"  cite      {c}")
    for w in env["withheld"]:
        lines.append(f"  withheld  {w['id']}  ({w['why']})")
    for c in env["caveats"]:
        lines.append(f"  caveat    {c}")
    for n in env["next_actions"]:
        lines.append(f"  next      {n['command']}")
        lines.append(f"            {n['why']}")
    return "\n".join(lines)


def render_text(env: dict, max_findings: int = 50) -> str:
    lines = []
    v = env["verdict"]
    lines.append(f"akai lint ({env['contract']}) — verdict: {v.upper()}")
    for s in env["scope"]:
        lines.append(f"  scope  {s['kind']:<6} {s['path']}  ({s['files']} {'traces' if s['kind'] == 'traces' else 'files'})")
    if env["error"]:
        lines.append(f"  error  {env['error']['code']}: {env['error']['message']}")
        return "\n".join(lines)
    ordered = sorted(env["findings"], key=lambda f: ({"block": 0, "warn": 1, "info": 2}[f["severity"]], f["path"]))
    lines.append("")
    for f in ordered[:max_findings]:
        last = f["evidence"].get("last_commit")
        tag = f"  (last commit {last})" if last else ""
        lines.append(f"  {f['severity'].upper():<5} {f['path']}  [{f['signal']}]{tag}")
        lines.append(f"        {f['why']}")
        if f["fix"]:
            lines.append(f"        fix: {f['fix']}")
    if len(ordered) > max_findings:
        lines.append(f"  … {len(ordered) - max_findings} more findings (raise --max-findings)")
    s = env["summary"]
    lines.append("")
    lines.append(f"summary: {s['notes']} notes · {s['docs']} docs · {s['servable']} servable · "
                 f"{s['warn']} warn · {s['block']} block · {s['info']} info")
    for na in env["next_actions"]:
        lines.append(f"next:    {na['command']}  — {na['why']}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="akai", add_help=True)
    ap.add_argument("--contract", default=CONTRACT)
    sub = ap.add_subparsers(dest="cmd")

    lp = sub.add_parser("lint", help="check notes and hash docs")
    lp.add_argument("--notes", action="append", default=[], help="directory of governed notes")
    lp.add_argument("--docs", action="append", default=[], help="directory of source documents")
    lp.add_argument("--traces", action="append", default=[], help="directory of *.jsonl trace stores")
    lp.add_argument("--root", default=".", help="project root used to resolve doc: paths")
    lp.add_argument("--strict", action="store_true", help="promote warn to block")
    lp.add_argument("--text", action="store_true", help="human output instead of JSON")
    lp.add_argument("--max-findings", type=int, default=50)

    sp = sub.add_parser("status", help="report the store found from here, without linting")
    sp.add_argument("--root", default=".", help="where to start looking upward")
    sp.add_argument("--text", action="store_true", help="human output instead of JSON")

    qp = sub.add_parser("quarantine", help="list, or resolve, traces held for secret review")
    qp.add_argument("--redact", metavar="TRACE_ID", help="replace secrets with a visible marker")
    qp.add_argument("--keep", metavar="TRACE_ID", help="keep the verbatim text, on the record")
    qp.add_argument("--by", default="", help="who made the call; defaults to git user.name")
    qp.add_argument("--write", action="store_true", help="apply; without it, a dry run")
    qp.add_argument("--traces", action="append", default=[])
    qp.add_argument("--root", default=".")
    qp.add_argument("--text", action="store_true")

    ap_ = sub.add_parser("ask", help="answer from the notes, or refuse")
    ap_.add_argument("question", help="the question, in quotes")
    ap_.add_argument("--root", default=".")
    ap_.add_argument("--notes", action="append", default=[])
    ap_.add_argument("--traces", action="append", default=[])
    ap_.add_argument("--aliases", default="", help="path to aliases.jsonl; default from the store")
    ap_.add_argument("--text", action="store_true")

    for name in ("close", "resolve"):
        sub.add_parser(name, help=f"not implemented in {VERSION}")
    sub.add_parser("version")

    args = ap.parse_args(argv)
    if not args.cmd:
        print(json.dumps(fail("usage", "USAGE", "no command given", "akai lint --notes <dir>"), ensure_ascii=False))
        return 3
    if args.contract != CONTRACT:
        print(json.dumps(fail(args.cmd, "CONTRACT_MISMATCH",
                              f"client expects {args.contract}, tool speaks {CONTRACT}",
                              f"pass --contract {CONTRACT} or upgrade the client"), ensure_ascii=False))
        return 3
    if args.cmd == "status":
        start = Path(args.root).resolve()
        try:
            found = find_store(start)
        except StoreError as e:
            print(json.dumps(fail("status", "STORE_INVALID", str(e),
                                  "fix .akai/store.json, or delete it if this repo does not use AKAI"),
                             ensure_ascii=False))
            return 3
        if not found:
            print(json.dumps(fail("status", "STORE_MISSING", f"no .akai/store.json from {start} upward",
                                  "create .akai/store.json (PLAN/13-formats.md §1.1) to mark this repo"),
                             ensure_ascii=False))
            return 3
        root, data, f = found
        info = {"root": str(root), "file": str(f.relative_to(root)), "format": data["format"],
                "project": data["project"], **store_counts(root, data)}
        env = envelope("status", scope=[{"path": str(f.relative_to(root)), "kind": "store", "files": 1}],
                       store=info, summary={"notes": info["notes"], "docs": info["docs"], "servable": 0,
                                            "warn": 0, "block": 0, "info": 0, "signals": 0})
        if args.text:
            print(f"akai status ({CONTRACT}) — verdict: OK")
            print(f"  store   {info['root']}/{info['file']}  · format {info['format']} · {info['project']}")
            print(f"  notes   {info['notes']}")
            print(f"  docs    {info['docs']}")
            print(f"  traces  {info['traces']}")
            print(f"  freezes {info['freezes']}")
        else:
            print(json.dumps(env, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "ask":
        return cmd_ask(args)

    if args.cmd == "quarantine":
        if args.redact and args.keep:
            print(json.dumps(fail("quarantine", "USAGE", "--redact and --keep are exclusive",
                                  "pick one"), ensure_ascii=False))
            return 3
        return cmd_quarantine(args)

    if args.cmd == "version":
        print(json.dumps(envelope("version"), ensure_ascii=False))
        return 0
    if args.cmd in ("ask", "close", "resolve"):
        print(json.dumps(fail(args.cmd, "NOT_IMPLEMENTED",
                              f"`{args.cmd}` is in the contract, not in the tool yet",
                              "P0 ships lint first; the contract is stable for adapters"),
                         ensure_ascii=False))
        return 3

    root = Path(args.root).resolve()
    notes_dirs, docs_dirs, trace_dirs = list(args.notes), list(args.docs), list(args.traces)
    if not notes_dirs and not docs_dirs and not trace_dirs:
        try:
            found = find_store(root)
        except StoreError as e:
            print(json.dumps(fail("lint", "STORE_INVALID", str(e),
                                  "fix .akai/store.json, or pass --notes/--docs explicitly"),
                             ensure_ascii=False))
            return 3
        if found:
            root, store, _ = found
            notes_dirs = [store.get("notes", "notes")]
            docs_dirs = list(store.get("docs", []) or [])
            trace_dirs = [store.get("traces", ".akai/traces")]

    if not notes_dirs and not docs_dirs:
        print(json.dumps(fail("lint", "USAGE", "nothing to lint", "add --notes <dir> and/or --docs <dir>"),
                         ensure_ascii=False))
        return 3

    scope, findings = [], []
    sum_notes = sum_docs = 0
    traces, trace_findings = load_traces(trace_dirs, root)
    active_paths: set[str] = set()
    for d in notes_dirs:
        p = (root / d).resolve()
        if not p.exists():
            print(json.dumps(fail("lint", "NOT_FOUND", f"--notes {d} does not exist", "check the path"),
                             ensure_ascii=False))
            return 3
        fs, meta = lint_notes(root, p, traces)
        findings += fs
        sum_notes += meta["notes"]
        active_paths.update(meta["active_paths"])
        scope.append({"path": d, "kind": "notes", "files": meta["files"]})
    for d in docs_dirs:
        p = (root / d).resolve()
        if not p.exists():
            print(json.dumps(fail("lint", "NOT_FOUND", f"--docs {d} does not exist", "check the path"),
                             ensure_ascii=False))
            return 3
        fs, meta = scan_docs(root, p)
        findings += fs
        sum_docs += meta["files"]
        scope.append({"path": d, "kind": "docs", "files": meta["files"]})

    if traces or trace_findings:
        findings += trace_findings
        scope.append({"path": ", ".join(trace_dirs), "kind": "traces", "files": len(traces)})

    vendor = lint_vendor(root)
    if vendor:
        findings += vendor
        scope.append({"path": "vendor", "kind": "vendor", "files": len(vendor)})

    blocked_paths = {f["path"] for f in findings if f["severity"] == "block"}
    servable = len(active_paths - blocked_paths)
    nblock = sum(1 for f in findings if f["severity"] == "block")
    nwarn = sum(1 for f in findings if f["severity"] == "warn")
    ninfo = sum(1 for f in findings if f["severity"] == "info")
    verdict = "block" if nblock else ("warn" if nwarn else "ok")
    if args.strict and nwarn:
        verdict = "block"

    withheld = [{"id": f["id"], "why": f["signal"]} for f in findings if f["severity"] == "block"]
    next_actions = []
    if nblock:
        next_actions.append({"command": "akai close --backfill",
                             "why": f"{nblock} blocking finding(s); those notes may not be served"})
    if nwarn:
        next_actions.append({"command": "akai lint --strict",
                             "why": "CI gate: the same findings, as a hard failure"})

    env = envelope(
        "lint", scope=scope, verdict=verdict,
        summary={"notes": sum_notes, "docs": sum_docs, "servable": servable,
                 "warn": nwarn, "block": nblock, "info": ninfo, "signals": len(findings)},
        findings=findings, withheld=withheld, next_actions=next_actions,
    )
    print(render_text(env, args.max_findings) if args.text else json.dumps(env, ensure_ascii=False, indent=2))
    return EXIT[verdict]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
