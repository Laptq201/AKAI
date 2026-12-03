#!/usr/bin/env python3
"""akai — governed memory runtime.

Deterministic. No network, no model, stdlib only. Every command prints one JSON
object on stdout (see PLAN/09-json-contract.md, contract `akai/1`).

    akai init --project <name> [--overview TEXT] [--source README.md]
    akai lint --notes notes --docs PLAN [--strict] [--text]
    akai ask "question" [--context|--check FILE]
    akai close --phase plan
    akai close --phase do --feature <name> [--aoi <path>]
    akai resolve --batch DIR [--activate] | --approve ID | --keep ID --why TEXT | --key KEY
    akai freeze --feature <name>
    akai quarantine | status | version

Exit codes: 0 ok · 1 warn · 2 block · 3 error · 4 store unavailable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.4.0"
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
    "COMPOSED": "info",
    "BATCH-INVALID": "block",
    "COMPOSE-INVALID": "block",
    "RECOMMEND": "info",
    "DECIDED": "info",
    # Raised by `close --phase do`: the code cannot confirm the claim, or the note is two claims.
    "CODE-UNMATCHED": "info",
    "MIXED-NEEDS-SPLIT": "warn",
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
        "context": None,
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
# Questions about the project itself rarely name a topic. These words count as the
# `project` namespace, so an overview note is reachable without an alias (PLAN/14 §3.2).
META_PHRASES = ("codebase", "project", "repo", "repository", "du an", "he thong")


def is_meta_question(text: str) -> bool:
    q = normalise(text)
    return any(re.search(rf"\b{re.escape(p)}\b", q) for p in META_PHRASES)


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
    q = normalise(question)
    words = set(q.split())
    if is_meta_question(question):
        words.add("project")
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



def build_context(root: Path, note: dict, traces: dict) -> dict:
    """Tier 1's whole input, bounded and explicit. The model gets this and nothing else."""
    docs, used = [], 0
    for s in note.get("sources") or []:
        if not s.startswith("doc:"):
            continue
        path, _, _ = s[4:].partition("@sha256:")
        f = root / path
        if not f.is_file():
            continue
        text = f.read_text(errors="replace")
        room = max(0, 12000 - used)
        docs.append({"path": path, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()[:12],
                     "excerpt": text[:min(2000, room)]})
        used += len(docs[-1]["excerpt"])
    trace_text = []
    for s in note.get("sources") or []:
        if s.startswith("trace:"):
            t = traces.get(s[6:])
            if t and t.get("text_state") == "live" and used < 12000:
                trace_text.append({"id": s[6:], "text": (t.get("text") or "")[:800]})
                used += len(trace_text[-1]["text"])
    body = note.get("body") or ""
    lead = first_paragraph(body)
    text = "\n".join([body or lead] + [d["excerpt"] for d in docs] + [t["text"] for t in trace_text])
    return {
        "note": note["_id"], "key": note.get("key"), "lead": lead, "body": body,
        "citations": [f"note:{note['_id']}"] + list(note.get("sources") or []),
        "docs": docs, "traces": trace_text,
        "budget_tokens": len(text) // 4, "text": text[:12000],
        "instructions": ("Answer only from `text`. Cite only ids from `citations`. "
                         "No new number may appear in the answer. Return {\"answer\", \"citations\"}."),
    }


def check_composed(got, note: dict, ctx: dict) -> tuple[bool, str]:
    """Code validates, so the model cannot widen the evidence or invent a number."""
    if not isinstance(got, dict) or not isinstance(got.get("answer"), str) or not got["answer"].strip():
        return False, "answer must be a non-empty string"
    if len(got["answer"]) > 6000:
        return False, "answer is longer than the note it came from"
    cites = got.get("citations")
    if not isinstance(cites, list) or not cites:
        return False, "citations must be a non-empty list"
    extra = [c for c in cites if c not in ctx["citations"]]
    if extra:
        return False, f"citation(s) not in the note: {', '.join(map(str, extra))}"
    if f"note:{note['_id']}" not in cites:
        return False, "the note itself must be cited"
    allowed = set(re.findall(r"\d+(?:[.,]\d+)*", ctx["text"]))
    invented = [x for x in re.findall(r"\d+(?:[.,]\d+)*", got["answer"]) if x not in allowed]
    if invented:
        return False, f"number(s) not in the evidence: {', '.join(invented)}"
    return True, ""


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
    served: dict | None = None
    citations: list[str] = []
    caveats: list[str] = []
    withheld: list[dict] = []
    actions: list[dict] = []

    if not key:
        why = ("two keys match equally; a human has to say which"
               if how == "ambiguous" else "no key matches the question")
        caveats.append(f"ROUTE-UNCONFIRMED: {why}")
        if how == "ambiguous":
            actions.append({"command": "add one line to .akai/aliases.jsonl",
                            "why": "two keys score equally; an alias is a human decision, not a coin flip"})
        elif not keys and not store:
            actions.append({"command": "akai init --project <name> --overview \"<one paragraph>\"",
                            "why": "the store has no notes yet; create it with an overview note"})
        elif is_meta_question(args.question):
            actions.append({"command": "write notes/note_overview.md with key: project.overview",
                            "why": "the question is about the project itself; no note covers it yet"})
        else:
            actions.append({"command": "akai close --phase plan",
                            "why": "no note covers this question; write one. An alias can only point "
                                   "at a key that already exists"})
    else:
        active = [n for n in notes if n.get("key") == key and n.get("state") == "active"]
        if not active:
            waiting = [n for n in notes if n.get("key") == key and n.get("state") == "unverified"]
            if waiting:
                ids = ", ".join(n["_id"] for n in waiting)
                caveats.append(f"NO-EVIDENCE: {key} has an unverified note ({ids}); it cannot be served")
                actions.append({"command": f"add a doc:/trace:/code: source to {waiting[0]['_id']}, "
                                           f"then akai resolve --approve {waiting[0]['_id']}",
                                "why": "unverified is not evidence; approve only after a source is attached"})
            else:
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
            served = n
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
                    # the note. Refusing is honest; --context/--check is the seam.
                    tier = 1
                    caveats.append("COMPOSE-NOT-IMPLEMENTED: the note answers a different question "
                                   "than the one asked; no composed answer was given")
                    actions.append({"command": "akai ask \"<question>\" --context",
                                    "why": "hand the bounded context to a model, then validate with --check"})
                else:
                    answer = body
                    citations = [f"note:{n['_id']}"] + list(n.get("sources") or [])
                    warns = [f for f in nf if f["severity"] == "warn"]
                    infos = [f for f in nf if f["severity"] == "info"]
                    caveats = [f"{f['signal']}: {f['why']}" for f in warns + infos]
                    verdict, tier = ("warn" if warns else "ok"), 0

    if args.context or args.check:
        if args.context and args.check:
            print(json.dumps(fail("ask", "USAGE", "--context and --check are exclusive", "pick one"),
                             ensure_ascii=False))
            return 3
        if tier != 1 or served is None:
            print(json.dumps(fail("ask", "USAGE",
                                  f"tier {tier} has no context to build: it is served or refused without a model",
                                  "ask a question that needs composition"), ensure_ascii=False))
            return 3
        ctx = build_context(root, served, traces)
        if args.context:
            env = envelope(
                "ask", verdict="ok", ask={"tier": 1, "key": key, "routed_by": how,
                                          "question": args.question},
                context=ctx,
                next_actions=[{"command": "akai ask --check <file>",
                               "why": "hand `context` to a model, then let code validate its answer"}],
            )
            print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
                  else f"akai ask --context ({CONTRACT}) — tier 1, {ctx['budget_tokens']} token budget")
            return 0
        try:
            got = json.loads(Path(args.check).read_text())
        except (OSError, json.JSONDecodeError) as e:
            print(json.dumps(fail("ask", "USAGE", f"cannot read {args.check}: {e}",
                                  "pass a JSON file with {answer, citations}"), ensure_ascii=False))
            return 3
        ok, why = check_composed(got, served, ctx)
        if not ok:
            env = envelope("ask", verdict="block", ask={"tier": 1, "key": key, "routed_by": how,
                                                        "question": args.question},
                           caveats=[f"COMPOSE-INVALID: {why}"],
                           withheld=[{"id": served["_id"], "why": "COMPOSE-INVALID"}],
                           summary={"notes": len(notes), "docs": 0, "servable": 0, "warn": 0,
                                    "block": 1, "info": 0, "signals": 0})
            print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
                  else f"akai ask --check ({CONTRACT}) — BLOCK\n  caveat    COMPOSE-INVALID: {why}")
            return 2
        nf = [f for f in findings if f["path"] == served["_rel"]]
        caveats = [f"COMPOSED: {len(got['answer'])} chars from {served['_id']}"]
        caveats += [f"{f['signal']}: {f['why']}" for f in nf if f["severity"] in ("warn", "info")]
        verdict = "warn" if any(f["severity"] == "warn" for f in nf) else "ok"
        env = envelope(
            "ask", verdict=verdict, ask={"tier": 1, "key": key, "routed_by": how,
                                         "question": args.question},
            answer=got["answer"], citations=list(got["citations"]), caveats=caveats,
            summary={"notes": len(notes), "docs": 0, "servable": 1,
                     "warn": sum(1 for c in caveats if SEVERITY.get(c.split(":", 1)[0]) == "warn"),
                     "block": 0,
                     "info": sum(1 for c in caveats if SEVERITY.get(c.split(":", 1)[0]) == "info"),
                     "signals": 0},
        )
        print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
              else f"akai ask --check ({CONTRACT}) — {verdict.upper()} tier 1\n  answer    {got['answer']}")
        return EXIT[verdict]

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



# ----------------------------------------------------------------- write path
# PLAN/14 §7. close proposes, resolve applies, freeze pins a commit. The model is not here:
# classification is a word list, and nothing this section writes is a note in `notes/` until
# a human runs `resolve`.
DECISION_WORDS = ("chot", "quyet dinh", "se dung", "bo ", "chuyen sang", "thay bang",
                  "khong dung", "decided", "we will", "instead of")
PREF_WORDS = ("thich", "uu tien", "prefer", "muon dung", "rather")
NOISE_WORDS = ("cam on", "thanks", "ok", "oke", "uh", "vang", "hihi", "lol")


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slug(text: str) -> str:
    s = normalise(text).replace(" ", "-")
    return re.sub(r"[^a-z0-9-]", "", s)[:40].strip("-") or "note"


def git_name(root: Path) -> str:
    try:
        r = subprocess.run(["git", "-C", str(root), "config", "user.name"],
                           capture_output=True, text=True, timeout=5)
        return r.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def classify_trace(t: dict) -> str:
    """decision · preference · fact · explanation · noise. A word list, 0 tokens (D-23)."""
    text = normalise(t.get("text", ""))
    if t.get("role") == "ai":
        return "explanation"
    if any(w in text for w in NOISE_WORDS) and len(text.split()) < 8:
        return "noise"
    if any(w in text for w in DECISION_WORDS):
        return "decision"
    if any(w in text for w in PREF_WORDS):
        return "preference"
    return "fact" if len(text.split()) >= 4 else "noise"


def render_note(meta: dict, body: str) -> str:
    order = ("format", "id", "key", "type", "state", "valid_from", "created_at", "valid_to",
             "supersedes", "superseded_by", "authority", "sources", "confidence",
             "last_verified", "verified_by")
    out = ["---"]
    for k in order:
        v = meta.get(k)
        if k == "sources":
            out.append("sources:")
            out += [f"  - {x}" for x in (v or [])]
        elif isinstance(v, list):
            out.append(f"{k}: [{', '.join(v)}]" if v else f"{k}: []")
        elif v is None:
            out.append(f"{k}: null")
        else:
            out.append(f"{k}: {v}")
    out.append("---")
    return "\n".join(out) + "\n" + body.rstrip() + "\n"


def open_store(cmd: str, root_arg: str, need_notes: bool = True):
    """(root, store, notes_dir) or None after printing the failure."""
    root = Path(root_arg).resolve()
    try:
        found = find_store(root)
    except StoreError as e:
        print(json.dumps(fail(cmd, "STORE_INVALID", str(e), "fix .akai/store.json"), ensure_ascii=False))
        return None
    if not found:
        print(json.dumps(fail(cmd, "STORE_MISSING", f"no .akai/store.json from {root} upward",
                              "create one (PLAN/13-formats.md §1.1)"), ensure_ascii=False))
        return None
    root, store, _ = found
    notes = (root / store.get("notes", "notes")).resolve()
    if need_notes and not notes.is_dir():
        print(json.dumps(fail(cmd, "NOT_FOUND", f"{store.get('notes', 'notes')} is not a directory",
                              "fix the store's notes path"), ensure_ascii=False))
        return None
    return root, store, notes


def all_notes(notes_dir: Path) -> list[dict]:
    out = []
    for f in sorted(notes_dir.rglob("*.md")):
        n = parse_note(f)
        n["_path"], n["_id"] = f, f.stem
        out.append(n)
    return out


def cmd_init(args) -> int:
    root = Path(args.root).resolve()
    store_path = root / STORE_FILE
    if store_path.exists():
        print(json.dumps(fail("init", "STORE_EXISTS", f"{STORE_FILE} already exists",
                              "edit the store, or choose another --root"), ensure_ascii=False))
        return 3
    project = (args.project or "").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", project):
        print(json.dumps(fail("init", "USAGE", "--project must be lower-case a-z0-9._-",
                              'akai init --project shop-api --overview "..."'), ensure_ascii=False))
        return 3
    overview = (args.overview or "").strip()
    if args.overview and not overview:
        print(json.dumps(fail("init", "USAGE", "--overview cannot be empty",
                              'pass one paragraph, or omit the flag'), ensure_ascii=False))
        return 3

    def rel(value: str, what: str) -> str | None:
        p = Path(value)
        if p.is_absolute() or ".." in p.parts:
            print(json.dumps(fail("init", "USAGE", f"{what} must be relative to --root",
                                  f"use a path like notes or docs"), ensure_ascii=False))
            return None
        return str(p)

    notes_rel = rel(args.notes or "notes", "--notes")
    traces_rel = rel(args.traces or ".akai/traces", "--traces")
    docs_rel = args.docs or (["docs"] if (root / "docs").is_dir() else [])
    if notes_rel is None or traces_rel is None:
        return 3
    for d in docs_rel:
        if rel(d, "--docs") is None:
            return 3

    (root / notes_rel).mkdir(parents=True, exist_ok=True)
    (root / traces_rel).mkdir(parents=True, exist_ok=True)
    store_path.parent.mkdir(parents=True, exist_ok=True)
    store = {"format": 1, "project": project, "notes": notes_rel, "docs": docs_rel,
             "traces": traces_rel, "freezes": ".akai/freezes.jsonl",
             "aliases": ".akai/aliases.jsonl", "created_at": now()}
    store_path.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n")
    ignores = store_path.parent / ".gitignore"
    if not ignores.exists():
        ignores.write_text("# memory is personal (D-26): the conversation never goes into git\n"
                           "traces/\n# batches are working state, not history\nproposed/\n")

    note_path = root / notes_rel / "note_overview.md"
    source = ""
    if overview:
        if args.source:
            src_rel = rel(args.source, "--source")
            if src_rel is None:
                return 3
            candidate = root / src_rel
            if not candidate.is_file():
                print(json.dumps(fail("init", "NOT_FOUND", f"--source {args.source} is not a file",
                                      "pass a doc that exists, or omit --source"), ensure_ascii=False))
                return 3
            source = src_rel
        else:
            for c in ("README.md", "ARCHITECTURE.md", "docs/README.md"):
                if (root / c).is_file():
                    source = c
                    break
        meta = {
            "format": 1, "id": "note_overview", "key": "project.overview", "type": "fact",
            "state": "active" if source else "unverified",
            "valid_from": today(), "created_at": now(), "valid_to": None,
            "supersedes": [], "superseded_by": None,
            "authority": "doc" if source else "human",
            "sources": [f"doc:{source}@sha256:{hashlib.sha256((root / source).read_bytes()).hexdigest()[:12]}"]
                       if source else [],
            "confidence": 1.0 if source else 0.5,
            "last_verified": today() if source else None,
            "verified_by": "init" if source else None,
        }
        note_path.write_text(render_note(meta, overview))

    caveats = []
    if overview and not source:
        caveats.append("the overview note is unverified: no README/ARCHITECTURE was found; "
                       "add a doc: source, then akai resolve --approve note_overview")
    actions = []
    if overview:
        actions.append({"command": "akai lint", "why": "confirm the new store and note are clean"})
    else:
        actions.append({"command": "write notes/note_overview.md with key: project.overview",
                        "why": "the first question is usually what this project is; give it one note"})
    env = envelope("init", verdict="ok", caveats=caveats, next_actions=actions,
                   scope=[{"path": str(store_path.relative_to(root)), "kind": "store", "files": 1}]
                         + ([{"path": str(note_path.relative_to(root)), "kind": "notes", "files": 1}]
                            if overview else []),
                   summary={"notes": 1 if overview else 0, "docs": 0,
                            "servable": 1 if overview and source else 0,
                            "warn": 0, "block": 0, "info": 0, "signals": 0})
    if args.text:
        print(f"akai init ({CONTRACT}) — {project}: store created")
        print(f"  store  {store_path.relative_to(root)}")
        if overview:
            label = "active" if source else "unverified"
            src = f", doc:{source}" if source else ", no source"
            print(f"  note   {note_path.relative_to(root)}  ({label}{src})")
        else:
            print("  note   none; add --overview, or write notes/note_overview.md")
        for c in caveats:
            print(f"  caveat {c}")
        for a in actions:
            print(f"  next   {a['command']}  — {a['why']}")
    else:
        print(json.dumps(env, ensure_ascii=False, indent=2))
    return 0


def cmd_freeze(args) -> int:
    got = open_store("freeze", args.root)
    if not got:
        return 3
    root, store, _ = got
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", args.feature or ""):
        print(json.dumps(fail("freeze", "USAGE", "--feature must be lower-case a-z0-9-",
                              "akai freeze --feature deploy-v2"), ensure_ascii=False))
        return 3
    sha = git_head(root)
    if not sha:
        print(json.dumps(fail("freeze", "NOT_FOUND", f"{root} is not a git repository with a commit",
                              "freeze a commit, not a working tree"), ensure_ascii=False))
        return 3
    path = root / store.get("freezes", ".akai/freezes.jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        if o.get("feature") == args.feature and o.get("sha") == sha:
            env = envelope("freeze", verdict="ok",
                           scope=[{"path": str(path.relative_to(root)), "kind": "freezes", "files": 1}],
                           summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0, "block": 0,
                                    "info": 0, "signals": 0})
            print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
                  else f"akai freeze ({CONTRACT}) — already frozen: {args.feature} @ {sha}")
            return 0
    rec = {"v": 1, "feature": args.feature, "sha": sha, "at": now(),
           "by": args.by or git_name(root)}
    with path.open("a") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    env = envelope("freeze", verdict="ok",
                   scope=[{"path": str(path.relative_to(root)), "kind": "freezes", "files": 1}],
                   summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0, "block": 0,
                            "info": 0, "signals": 0})
    print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
          else f"akai freeze ({CONTRACT}) — frozen: {args.feature} @ {sha} by {rec['by']}")
    return 0


# ----------------------------------------------------------------- close --phase do
# D-23: DO closes once, at a freeze. A decision is left alone; a fact gets a code citation
# minted by AOI at the frozen commit; a mixed claim is refused rather than guessed.
DECISION_PHRASES = (" vi ", " because ", " chot ", " quyet dinh", " nen dung", " nen chon",
                    " chon ", " thay vi")
FACT_FIELDS = ("format", "id", "key", "type", "state", "valid_from", "created_at", "valid_to",
               "supersedes", "superseded_by", "authority", "sources", "confidence",
               "last_verified", "verified_by")


def latest_freeze(root: Path, store: dict, feature: str) -> dict | None:
    """The latest record for a feature wins (13 §6)."""
    path = root / store.get("freezes", ".akai/freezes.jsonl")
    if not path.is_file():
        return None
    found = None
    for line in path.read_text().splitlines():
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(o, dict) and o.get("feature") == feature:
            found = o
    return found


def resolve_commit(root: Path, sha: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", f"{sha}^{{commit}}"],
                           capture_output=True, text=True, timeout=5)
    except Exception:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def find_aoi_mint(root: Path, store: dict, explicit: str) -> Path | None:
    """The seam, not a dependency: any path that runs `aoi_mint.py` works."""
    if explicit:
        p = Path(explicit)
        for c in (p, p / "aoi_mint.py", p / "scripts/aoi_mint.py"):
            if c.is_file():
                return c.resolve()
        return None
    cands: list[Path] = []
    aoi = store.get("aoi") or {}
    if isinstance(aoi, dict) and aoi.get("mint"):
        cands.append(root / aoi["mint"])
    env = os.environ.get("AKAI_AOI_MINT")
    if env:
        cands.append(Path(env))
    cands.append(Path(__file__).resolve().parents[3] / "AOI/skills/aoi/scripts/aoi_mint.py")
    for c in cands:
        if c.is_file():
            return c.resolve()
    return None


def aoi_mint(mint: Path, root: Path, sha: str, claim: str, key: str, facts: str) -> dict:
    cmd = [sys.executable, str(mint), "--root", str(root), "--sha", sha,
           "--claim", claim, "--key", key]
    if facts:
        cmd += ["--facts", facts]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except Exception as e:
        return {"ok": False, "signal": "MINT-ERROR", "why": f"{type(e).__name__}: {e}"}
    try:
        got = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "signal": "MINT-ERROR",
                "why": (r.stderr or r.stdout).strip()[:300] or "aoi mint printed no JSON"}
    return got if isinstance(got, dict) else {"ok": False, "signal": "MINT-ERROR", "why": "not an object"}


def looks_mixed(lead: str) -> bool:
    """A fact note that also gives a reason is two claims; code may not own the decision half."""
    text = " " + normalise(lead) + " "
    return any(p in text for p in DECISION_PHRASES)


def close_do(args, root: Path, store: dict, notes_dir: Path) -> int:
    feature = (args.feature or "").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", feature) or feature == "plan":
        print(json.dumps(fail("close", "USAGE", "--phase do needs --feature <name>, and not `plan`",
                              "akai close --phase do --feature deploy"), ensure_ascii=False))
        return 3
    freeze = latest_freeze(root, store, feature)
    if not freeze:
        print(json.dumps(fail("close", "FREEZE-MISSING", f"no freeze record for {feature}",
                              f"akai freeze --feature {feature} first"), ensure_ascii=False))
        return 3
    sha = str(freeze.get("sha") or "")
    if not sha or not resolve_commit(root, sha):
        print(json.dumps(fail("close", "BAD-SHA",
                              f"freeze {feature} pins {sha!r}, which does not resolve",
                              "freeze a commit that exists; never fall back to HEAD"), ensure_ascii=False))
        return 3
    mint = find_aoi_mint(root, store, args.aoi)
    if not mint:
        print(json.dumps(fail("close", "AOI-MISSING",
                              "close --phase do needs AOI to mint code citations",
                              "pass --aoi <path>, set AKAI_AOI_MINT, or add aoi.mint to .akai/store.json"),
                         ensure_ascii=False))
        return 3

    date = today()
    name = f"{date}_{feature}"
    batch_dir = root / ".akai/proposed" / name
    applied = root / ".akai/applied" / name
    if applied.is_dir():
        try:
            old = json.loads((applied / "batch.json").read_text())
        except (OSError, json.JSONDecodeError):
            old = {}
        if old.get("sha") != sha:
            print(json.dumps(fail("close", "ALREADY-CLOSED",
                                  f"{feature} was already closed at {old.get('sha')}, not {sha}",
                                  "freeze a new feature name for a new closure"), ensure_ascii=False))
            return 3
        env = envelope("close", verdict="ok",
                       scope=[{"path": str(applied.relative_to(root)), "kind": "applied", "files": 1}],
                       summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0, "block": 0,
                                "info": 0, "signals": 0})
        print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
              else f"akai close --phase do ({CONTRACT}) — {feature} already applied")
        return 0
    if batch_dir.is_dir():
        try:
            old = json.loads((batch_dir / "batch.json").read_text())
        except (OSError, json.JSONDecodeError):
            old = {}
        if old.get("sha") != sha:
            print(json.dumps(fail("close", "ALREADY-CLOSED",
                                  f"{batch_dir.relative_to(root)} is a pending batch for {old.get('sha')}",
                                  "resolve it before closing a new freeze for this feature"),
                             ensure_ascii=False))
            return 3
        env = envelope("close", verdict="ok",
                       scope=[{"path": str(batch_dir.relative_to(root)), "kind": "proposed", "files": 1}],
                       next_actions=[{"command": f"akai resolve --batch {batch_dir.relative_to(root)}",
                                      "why": "the batch is already waiting for a human"}],
                       summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0, "block": 0,
                                "info": 0, "signals": 0})
        print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
              else f"akai close --phase do ({CONTRACT}) — {feature} batch already pending")
        return 0

    notes = all_notes(notes_dir)
    entries, written, caveats = [], {}, []
    for n in sorted(notes, key=lambda x: x["_id"]):
        if n.get("state") != "active" or n.get("type") != "fact":
            continue
        lead = first_paragraph(n.get("body") or "")
        if not lead:
            continue
        if looks_mixed(lead):
            caveats.append(f"MIXED-NEEDS-SPLIT: {n['_id']} states a fact and a decision; "
                           "split it before close(do)")
            continue
        own_code = {s for s in (n.get("sources") or []) if s.startswith("code:")}
        if any(s[5:].split("#", 1)[0] == sha for s in own_code):
            continue
        got = aoi_mint(mint, root, sha, lead, n.get("key") or "", args.aoi_facts)
        if not got.get("ok"):
            caveats.append(f"CODE-UNMATCHED: {n['_id']} — {got.get('why', 'AOI found no unique file')}")
            continue
        citation = str(got.get("citation") or "")
        if not CITE["code"].fullmatch(citation):
            caveats.append(f"CODE-UNMATCHED: {n['_id']} — AOI returned {citation!r}")
            continue
        meta = {k: n.get(k) for k in FACT_FIELDS}
        meta["sources"] = [s for s in (n.get("sources") or []) if not s.startswith("code:")] + [citation]
        meta["authority"] = "code"
        meta["verified_by"] = f"aoi@{sha}"
        meta["last_verified"] = date
        meta["state"] = "active"
        file = f"{n['_id']}.md.proposed"
        written[n["_id"]] = render_note(meta, n.get("body") or "")
        entries.append({"id": n["_id"], "file": file, "action": "add_source",
                        "sources_added": [citation], "authority": "code",
                        "verified_by": f"aoi@{sha}", "last_verified": date,
                        "why": f"{got.get('evidence')} at {got.get('path')}:{got.get('line')}"})

    if entries:
        batch_dir.mkdir(parents=True, exist_ok=True)
        for e in entries:
            (batch_dir / e["file"]).write_text(written[e["id"]])
        (batch_dir / "batch.json").write_text(json.dumps(
            {"format": 1, "phase": "do", "feature": feature, "sha": sha,
             "created_at": now(), "by": git_name(root), "notes": entries},
            ensure_ascii=False, indent=2) + "\n")

    warn = sum(1 for c in caveats if c.startswith("MIXED-NEEDS-SPLIT"))
    info = sum(1 for c in caveats if c.startswith("CODE-UNMATCHED"))
    verdict = "warn" if warn else "ok"
    next_actions = []
    if entries:
        next_actions.append({"command": f"akai resolve --batch {batch_dir.relative_to(root)}",
                             "why": f"{len(entries)} fact(s) verified at {sha}; review the diff, then apply"})
    if warn:
        next_actions.append({"command": "split the note at close --phase plan",
                             "why": "a fact note that also states a decision may not become authority: code"})
    env = envelope("close", verdict=verdict,
                   scope=[{"path": str(batch_dir.relative_to(root)) if entries
                           else str(notes_dir.relative_to(root)),
                           "kind": "proposed" if entries else "notes",
                           "files": len(entries) + (1 if entries else 0)}],
                   caveats=caveats, next_actions=next_actions,
                   summary={"notes": len(notes), "docs": 0, "servable": 0, "warn": warn,
                            "block": 0, "info": info, "signals": len(caveats)})
    if args.text:
        print(f"akai close --phase do ({CONTRACT}) — {feature} @ {sha} — {len(entries)} proposal(s)")
        for e in entries:
            print(f"  verify    {e['id']}  {e['sources_added'][0]}  ({e['why']})")
        for c in caveats:
            print(f"  {c}")
        if entries:
            print(f"  batch     {batch_dir.relative_to(root)}")
            print(f"  next      akai resolve --batch {batch_dir.relative_to(root)}")
    else:
        print(json.dumps(env, ensure_ascii=False, indent=2))
    return EXIT[verdict]


def cmd_close(args) -> int:
    got = open_store("close", args.root)
    if not got:
        return 3
    root, store, notes_dir = got
    if args.phase == "do":
        return close_do(args, root, store, notes_dir)
    notes = all_notes(notes_dir)
    active = {n.get("key"): n for n in notes if n.get("state") == "active" and n.get("key")}
    cited = {s.split(":", 1)[1] for n in notes for s in (n.get("sources") or [])
             if s.startswith("trace:")}
    # A trace already sitting in a pending batch is not proposed again: close is idempotent
    # until a human resolves the batch.
    for bj in (root / ".akai/proposed").glob("*/batch.json"):
        try:
            for e in json.loads(bj.read_text()).get("notes", []):
                if e.get("trace"):
                    cited.add(e["trace"])
        except (OSError, json.JSONDecodeError):
            continue
    traces, tf = load_traces([store.get("traces", ".akai/traces")], root)

    date = today()
    batch_dir = root / ".akai/proposed" / f"{date}_plan"
    entries, written = [], {}
    for t in sorted(traces.values(), key=lambda x: (x.get("ts", ""), x["id"])):
        if t.get("text_state") != "live" or t["id"] in cited:
            continue
        kind = classify_trace(t)
        if kind == "noise":
            continue
        key = t.get("subject") or "inbox"
        old = active.get(key)
        nid = f"note_{date}_{slug(key)}"
        if nid in written or (notes_dir / f"{nid}.md").exists():
            nid = f"{nid}-{t['id'][4:8]}"
        body = t.get("text", "").strip()
        meta = {"format": 1, "id": nid, "key": key, "type": kind, "state": "unverified",
                "valid_from": date, "created_at": now(), "valid_to": None,
                "supersedes": [old["_id"]] if old else [],
                "superseded_by": None, "authority": "human" if t.get("role") == "human" else "chat",
                "sources": [f"trace:{t['id']}"], "confidence": 0.5,
                "last_verified": None, "verified_by": None}
        written[nid] = render_note(meta, body)
        entries.append({"id": nid, "file": f"{nid}.md.proposed",
                        "action": "supersede" if old else "new", "key": key,
                        "trace": t["id"], "why": f"{kind} from {t.get('role')} at {t.get('ts')}"})

    if entries:
        batch_dir.mkdir(parents=True, exist_ok=True)
        for e in entries:
            (batch_dir / e["file"]).write_text(written[e["id"]])
        (batch_dir / "batch.json").write_text(json.dumps(
            {"format": 1, "phase": "plan", "feature": "plan", "sha": None,
             "created_at": now(), "by": git_name(root), "notes": entries},
            ensure_ascii=False, indent=2) + "\n")

    env = envelope(
        "close", verdict="ok",
        scope=[{"path": ".akai/proposed", "kind": "proposed", "files": len(entries) + (1 if entries else 0)}],
        summary={"notes": len(notes), "docs": 0, "servable": 0, "warn": 0, "block": 0,
                 "info": 0, "signals": len(tf)},
        next_actions=([{"command": f"akai resolve --batch .akai/proposed/{date}_plan",
                        "why": f"{len(entries)} proposal(s); review the diff, then apply"}]
                      if entries else []),
    )
    if args.text:
        print(f"akai close --phase plan ({CONTRACT}) — {len(entries)} proposal(s), 0 note written")
        for e in entries:
            print(f"  {e['action']:<9} {e['id']}  key={e['key']}  from {e['trace']}")
        if entries:
            print(f"  batch     {batch_dir.relative_to(root)}")
            print(f"  next      akai resolve --batch {batch_dir.relative_to(root)}")
    else:
        print(json.dumps(env, ensure_ascii=False, indent=2))
    return 0


def apply_batch(root: Path, notes_dir: Path, batch_dir: Path, approve: bool) -> tuple[bool, str]:
    """All or nothing: validate every proposed note before writing any of them."""
    try:
        batch = json.loads((batch_dir / "batch.json").read_text())
    except (OSError, json.JSONDecodeError) as e:
        return False, f"batch.json: {e}"
    if batch.get("format") != 1 or not isinstance(batch.get("notes"), list):
        return False, "batch.json is not format 1"
    staged = []
    for e in batch["notes"]:
        if e.get("action") not in ("new", "supersede", "add_source"):
            return False, f"{e.get('id')}: action {e.get('action')!r} is not implemented"
        f = batch_dir / str(e.get("file", ""))
        if not f.is_file() or f.parent != batch_dir:
            return False, f"{e.get('id')}: file escapes the batch"
        n = parse_note(f)
        if not n.get("_frontmatter") or not n.get("key") or not n.get("id"):
            return False, f"{e.get('id')}: not a valid note"
        if n["id"] != f.name.removesuffix(".md.proposed"):
            return False, f"{e.get('id')}: id does not match the file name"
        if not n.get("sources"):
            return False, f"{e.get('id')}: no source"
        if n.get("authority") and n["authority"] not in AUTHORITIES:
            return False, f"{e.get('id')}: authority {n['authority']!r} is not in the enum"
        if n.get("authority") == "code" and not n.get("verified_by"):
            return False, f"{e.get('id')}: authority: code needs verified_by"
        for s in e.get("sources_added") or []:
            kind, _, _ = str(s).partition(":")
            if kind not in SOURCE_KINDS or not CITE[kind].fullmatch(str(s)):
                return False, f"{e.get('id')}: {s!r} is not a citation"
            if kind == "code":
                sha, _, path = str(s)[5:].partition("#")
                r = subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{sha}:{path}"],
                                   capture_output=True, text=True, timeout=5)
                if r.returncode != 0:
                    return False, f"{e.get('id')}: {s!r} does not resolve at that commit"
        staged.append((e, n, f))
    for e, n, f in staged:
        target = notes_dir / f"{n['id']}.md"
        if e.get("action") == "supersede":
            for old_id in n.get("supersedes") or []:
                old = notes_dir / f"{old_id}.md"
                if not old.is_file():
                    return False, f"{e.get('id')}: supersedes {old_id}, which does not exist"
        if e.get("action") == "new" and target.exists():
            return False, f"{e.get('id')}: {target.name} already exists"
        if e.get("action") == "add_source" and not target.exists():
            return False, f"{e.get('id')}: add_source needs {target.name} to exist"
    for e, n, f in staged:
        if e.get("action") == "add_source":
            target = notes_dir / f"{n['id']}.md"
            old = parse_note(target)
            old["sources"] = sorted({*(old.get("sources") or []),
                                     *(e.get("sources_added") or [])})
            # A `close(do)` batch also verifies the claim: the proposed note carries the new
            # authority and the checker. A plain source addition leaves them alone.
            for field in ("authority", "verified_by", "last_verified"):
                if n.get(field):
                    old[field] = n[field]
            target.write_text(render_note(old, old.get("body") or ""))
            continue
        meta = {k: n.get(k) for k in ("format", "id", "key", "type", "state", "valid_from",
                                      "created_at", "valid_to", "supersedes", "superseded_by",
                                      "authority", "sources", "confidence", "last_verified",
                                      "verified_by")}
        # A claim whose only source is a conversation may not be active (BAD-STATE, 10 §3):
        # the batch is applied, but that one note waits for a real source.
        meta["state"] = ("active" if approve and meta.get("authority") != "chat"
                         else "unverified")
        (notes_dir / f"{n['id']}.md").write_text(render_note(meta, n.get("body") or ""))
        for old_id in ((n.get("supersedes") or [])
                       if e.get("action") == "supersede" and approve else []):
            old_p = notes_dir / f"{old_id}.md"
            om = parse_note(old_p)
            om["state"], om["valid_to"], om["superseded_by"] = "superseded", today(), n["id"]
            (old_p).write_text(render_note(om, om.get("body") or ""))
    dest = root / ".akai/applied" / batch_dir.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.move(str(batch_dir), str(dest))
    return True, f"{len(staged)} note(s) applied"


AUTH_RANK = {"code": 4, "human": 3, "human-attested": 2, "chat": 1}


def recommend(notes: list[dict]) -> tuple[dict | None, list[dict]]:
    """A fixed lexicographic order, so two runs recommend the same note (PLAN/14 §7.2)."""
    def rank(n: dict) -> tuple:
        sources = {str(x).split("@")[0] for x in (n.get("sources") or [])}
        return (AUTH_RANK.get(n.get("authority"), 0), n.get("valid_from") or "",
                len(sources), n.get("last_verified") or "")

    ranked = sorted(notes, key=rank, reverse=True)
    if len(ranked) > 1 and rank(ranked[0]) == rank(ranked[1]):
        return None, ranked
    return ranked[0], ranked


def cmd_resolve(args) -> int:
    got = open_store("resolve", args.root)
    if not got:
        return 3
    root, store, notes_dir = got
    if args.batch:
        b = (root / args.batch).resolve()
        if not b.is_dir():
            print(json.dumps(fail("resolve", "NOT_FOUND", f"{args.batch} is not a directory",
                                  "pass the batch directory close wrote"), ensure_ascii=False))
            return 3
        ok, msg = apply_batch(root, notes_dir, b, args.activate)
        if not ok:
            print(json.dumps(envelope("resolve", verdict="block",
                                      caveats=[f"BATCH-INVALID: {msg}"], withheld=[],
                                      summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0,
                                               "block": 1, "info": 0, "signals": 1}),
                             ensure_ascii=False))
            return 2
        env = envelope("resolve", verdict="ok", caveats=[],
                       summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0, "block": 0,
                                "info": 0, "signals": 0})
        print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text else f"akai resolve — {msg}")
        return 0

    if args.approve:
        p = notes_dir / f"{args.approve}.md"
        if not p.is_file():
            print(json.dumps(fail("resolve", "NOT_FOUND", f"{p.name} does not exist",
                                  "check the note id"), ensure_ascii=False))
            return 3
        n = parse_note(p)
        if n.get("authority") == "chat":
            print(json.dumps(envelope("resolve", verdict="block",
                                      caveats=["BAD-STATE: a note whose only authority is chat cannot be active"],
                                      summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0,
                                               "block": 1, "info": 0, "signals": 1}),
                             ensure_ascii=False))
            return 2
        if not n.get("key") or not n.get("sources"):
            print(json.dumps(envelope("resolve", verdict="block",
                                      caveats=["UNVERIFIED: a note needs a key and a source before it is active"],
                                      summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0,
                                               "block": 1, "info": 0, "signals": 1}),
                             ensure_ascii=False))
            return 2
        traces, _ = load_traces([store.get("traces", ".akai/traces")], root)
        fs, _ = lint_notes(root, notes_dir, traces)
        mine = [f for f in fs if f["path"] == str(p.relative_to(root))
                and f["severity"] == "block"]
        if mine:
            print(json.dumps(envelope(
                "resolve", verdict="block",
                caveats=[f"{f['signal']}: {f['why']}" for f in mine],
                withheld=[{"id": args.approve, "why": f["signal"]} for f in mine],
                summary={"notes": 0, "docs": 0, "servable": 0, "warn": 0, "block": len(mine),
                         "info": 0, "signals": len(mine)}), ensure_ascii=False))
            return 2
        n["state"], n["valid_from"] = "active", n.get("valid_from") or today()
        n["last_verified"], n["verified_by"] = today(), "manual"
        p.write_text(render_note(n, n.get("body") or ""))
        print(json.dumps(envelope("resolve", verdict="ok"), ensure_ascii=False, indent=2)
              if not args.text else f"akai resolve — {args.approve} is active")
        return 0

    if args.keep:
        if not (args.why or "").strip():
            print(json.dumps(fail("resolve", "USAGE", "--keep needs --why",
                                  "a decision without a reason is not a decision"), ensure_ascii=False))
            return 3
        notes = all_notes(notes_dir)
        win = next((n for n in notes if n["_id"] == args.keep), None)
        if not win or win.get("state") != "active":
            print(json.dumps(fail("resolve", "NOT_FOUND", f"{args.keep} is not an active note",
                                  "keep one of the conflicting active notes"), ensure_ascii=False))
            return 3
        key = win.get("key")
        losers = [n for n in notes if n.get("key") == key and n.get("state") == "active"
                  and n["_id"] != args.keep]
        for n in losers:
            n["state"], n["valid_to"], n["superseded_by"] = "superseded", today(), args.keep
            n["_path"].write_text(render_note(n, n.get("body") or ""))
        win["supersedes"] = sorted(set((win.get("supersedes") or []) + [n["_id"] for n in losers]))
        win["last_verified"], win["verified_by"] = today(), "manual"
        win["_path"].write_text(render_note(win, win.get("body") or ""))
        env = envelope("resolve", verdict="ok",
                       caveats=[f"DECIDED: {args.keep} wins {key}; why: {args.why}"],
                       summary={"notes": len(notes), "docs": 0, "servable": 1, "warn": 0,
                                "block": 0, "info": 1, "signals": 0})
        print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
              else f"akai resolve — {args.keep} wins {key}, {len(losers)} superseded")
        return 0

    if args.key:
        notes = [n for n in all_notes(notes_dir)
                 if n.get("key") == args.key and n.get("state") == "active"]
        if len(notes) < 2:
            print(json.dumps(fail("resolve", "NOT_FOUND", f"{args.key} has {len(notes)} active note(s)",
                                  "a conflict needs at least two"), ensure_ascii=False))
            return 3
        pick, ranked = recommend(notes)
        order = [n["_id"] for n in ranked]
        if pick is None:
            env = envelope("resolve", verdict="warn",
                           caveats=[f"CONFLICT-TIE: {args.key} ties on authority, date, sources and "
                                    "verification; read both and choose"],
                           summary={"notes": len(notes), "docs": 0, "servable": 0, "warn": 1,
                                    "block": 0, "info": 0, "signals": 0})
            print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
                  else f"akai resolve --key {args.key} — no recommendation, tie\n  order  {order}")
            return 1
        env = envelope("resolve", verdict="ok",
                       caveats=[f"RECOMMEND: {pick['_id']} (authority, date, sources, verification)"],
                       summary={"notes": len(notes), "docs": 0, "servable": 0, "warn": 0,
                                "block": 0, "info": 1, "signals": 0},
                       next_actions=[{"command": f"akai resolve --keep {pick['_id']} --why \"...\"",
                                      "why": "the tool recommends; a human decides"}])
        print(json.dumps(env, ensure_ascii=False, indent=2) if not args.text
              else f"akai resolve --key {args.key} — recommend {pick['_id']}\n  order  {order}")
        return 0

    print(json.dumps(fail("resolve", "USAGE", "pick one mode",
                          "akai resolve --batch <dir> | --approve <id> | --keep <id> --why <text>"),
                     ensure_ascii=False))
    return 3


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
    ap_.add_argument("--context", action="store_true", help="tier 1: emit the bounded context, no model")
    ap_.add_argument("--check", metavar="FILE", help="tier 1: validate a model's answer against the note")
    ap_.add_argument("--text", action="store_true")

    cp = sub.add_parser("close", help="propose notes from traces; never writes notes/")
    cp.add_argument("--phase", choices=["plan", "do"], default="plan")
    cp.add_argument("--feature", default="", help="--phase do: the freeze record to verify")
    cp.add_argument("--aoi", default="", help="--phase do: path to aoi_mint.py (or its directory)")
    cp.add_argument("--aoi-facts", default="", help="--phase do: facts.json for AOI")
    cp.add_argument("--root", default=".")
    cp.add_argument("--text", action="store_true")

    rp = sub.add_parser("resolve", help="the human step: apply a batch, approve, or pick a winner")
    rp.add_argument("--batch", metavar="DIR", help="apply a close batch, all or nothing")
    rp.add_argument("--activate", action="store_true",
                    help="with --batch: apply and set the notes active")
    rp.add_argument("--approve", metavar="ID", help="unverified -> active, one note")
    rp.add_argument("--keep", metavar="ID", help="conflict winner; needs --why")
    rp.add_argument("--key", metavar="KEY", help="recommend a winner for a conflict, change nothing")
    rp.add_argument("--why", default="", help="the reason, recorded in the output")
    rp.add_argument("--root", default=".")
    rp.add_argument("--text", action="store_true")

    fp = sub.add_parser("freeze", help="append {feature, sha} to .akai/freezes.jsonl")
    fp.add_argument("--feature", required=True)
    fp.add_argument("--by", default="")
    fp.add_argument("--root", default=".")
    fp.add_argument("--text", action="store_true")

    ip = sub.add_parser("init", help="create a store and a project.overview note")
    ip.add_argument("--project", default="", help="lower-case project name")
    ip.add_argument("--overview", default="", help="one paragraph: what this project is")
    ip.add_argument("--source", default="", help="doc that supports the overview; default README/ARCHITECTURE")
    ip.add_argument("--notes", default="", help="notes directory; default notes")
    ip.add_argument("--docs", action="append", default=[], help="document root; repeatable")
    ip.add_argument("--traces", default="", help="trace directory; default .akai/traces")
    ip.add_argument("--root", default=".")
    ip.add_argument("--text", action="store_true")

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

    if args.cmd == "close":
        return cmd_close(args)

    if args.cmd == "resolve":
        return cmd_resolve(args)

    if args.cmd == "freeze":
        return cmd_freeze(args)

    if args.cmd == "init":
        return cmd_init(args)

    if args.cmd == "quarantine":
        if args.redact and args.keep:
            print(json.dumps(fail("quarantine", "USAGE", "--redact and --keep are exclusive",
                                  "pick one"), ensure_ascii=False))
            return 3
        return cmd_quarantine(args)

    if args.cmd == "version":
        print(json.dumps(envelope("version"), ensure_ascii=False))
        return 0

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
