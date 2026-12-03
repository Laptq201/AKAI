# 13 Formats: the on-disk and on-wire shapes, frozen at v1

**Status: decided by the user, 2026-12-02. Frozen at v1.** This file is the byte-level shape of every artifact.
[09-json-contract.md](09-json-contract.md) is the wire shape (one JSON object per command); this file is what
sits on disk between commands. [10-invariants.md](10-invariants.md) is the meaning (which states may be
served); this file is only the vocabulary and the grammar.

A change here is a format change: adding an optional field is v1; renaming, removing, or changing the meaning
of a field is v2, and a file whose `format` (or `v`) is not `1` is `BAD-FORMAT`, never guessed.

## 1. Layout

```text
<project>/
  notes/                          governed notes — human artifacts, reviewed in a PR, need frontmatter
    <note_id>.md
  .akai/                          machine artifacts — not read by people, not reviewed in a PR
    store.json                    the marker: this repo uses AKAI, format 1, where things live
    .gitignore                    ignores proposed/ by default
    traces/<YYYY-MM-DD>.jsonl     append-only trace store, one JSON object per line
    freezes.jsonl                 append-only freeze records (D-23)
    proposed/<date>_<feature>/    a pending close(do) batch, one directory per freeze
      batch.json
      <note_id>.md.proposed
    applied/<date>_<feature>/     a batch that a human approved, kept as history
```

Two roots, two regimes (D-20): `notes/` is AKAI-owned and reviewed by people; `.akai/` is machine-written.
Both are plain files: `grep`, `jq` and `git diff` work on the store as it is.

### 1.1 Store descriptor

`.akai/store.json` is the **only** marker that a repository uses AKAI. `notes/` is a common directory name
and proves nothing; a stray `.akai/` without this file proves nothing either.

```json
{
  "format": 1,
  "project": "shop-api",
  "notes": "notes",
  "docs": ["PLAN", "docs"],
  "traces": ".akai/traces",
  "freezes": ".akai/freezes.jsonl",
  "aliases": ".akai/aliases.jsonl",
  "aoi": { "mint": "../AOI/skills/aoi/scripts/aoi_mint.py" },
  "created_at": "2026-12-01T09:00:00Z"
}
```

| Field | Type | Req | Rule |
|---|---|---|---|
| `format` | int | yes | `1`; anything else is `STORE_INVALID`, never guessed |
| `project` | string | yes | the name a person recognises |
| `notes` | path | yes | the governed note root, relative to the directory holding `.akai/` |
| `docs` | list of paths | no | default document roots for `check`; empty means "no default docs" |
| `traces` | path | yes | the trace root |
| `freezes` | path | no | default `.akai/freezes.jsonl` |
| `aliases` | path | no | default `.akai/aliases.jsonl`; the route table ([14](14-ask.md) §3) |
| `aoi` | object | no | `{"mint": "<path>"}`; how `close --phase do` reaches AOI. Default: a sibling `AOI/skills/aoi/scripts/aoi_mint.py` |
| `created_at` | timestamp | no | when the store was created |

`akai init` writes this file plus the first note, `notes/note_overview.md` with key `project.overview`. The
overview is the one note every store needs: it answers "what is this project?" and, with no `README.md` or
`ARCHITECTURE.md` to cite, it starts `state: unverified` rather than pretending to evidence it does not have.

**Discovery** works like `git`: from the working directory, walk upward and stop at the first directory that
contains a valid `.akai/store.json`. In a monorepo the nearest store wins; `--root` overrides the start, and
explicit `--notes`/`--docs`/`--traces` override everything. An unknown or malformed descriptor is an error,
not a silent "no store".

`akai status` answers the question directly, from any subdirectory:

```text
akai status (akai/1) — verdict: OK
  store   /work/shop-api/.akai/store.json  · format 1 · shop-api
  notes   4
  traces  12
  freezes 1
```

### 1.2 What is committed

| Path | Committed? | Why |
|---|---|---|
| `.akai/store.json` | **yes** | it is the marker; a clone must be recognisable |
| `.akai/.gitignore` | **yes** | ignores `proposed/` for everyone |
| `notes/` | **yes** | reviewed in a pull request |
| `.akai/traces/` | **never** | it is the conversation. A secret committed once cannot be removed (D-26) |
| `.akai/freezes.jsonl` | **yes** | `code:<sha>` citations resolve against it |
| `.akai/aliases.jsonl` | **yes** | it is a decision about vocabulary, not a conversation; every machine routes the same |
| `.akai/proposed/` | **no** | working state, not history |
| `.akai/applied/` | optional | commit it if you want an audit trail of accepted batches |

Traces stay on the machine that recorded them (**D-26**). What travels is the note, not the conversation, so
a clone has no traces and that is normal: `check` reports `TRACE-LOCAL` (info), not `BROKEN-CITE`.

The leak path is therefore not git but **distillation**: `close` reads a trace and writes a note, and notes
*are* committed. A turn that carries a credential is written verbatim and **held** (`quarantined`, §2.1);
`close` never distils a held trace. Nothing is dropped and nothing is silently rewritten.

`notes/` is the only directory that requires frontmatter. Every other `*.md` in a project (`PLAN/`, `docs/`,
`paper/`) is a **document**: hashed, cited, never governed (10 §0).

### 1.3 Alias table

`.akai/aliases.jsonl`: one JSON object per line, append-only, committed. It is the only place a question maps
to a key without a rule ([14](14-ask.md) §3).

```jsonl
{"h":"9f2c1a3b7d4e5f60","key":"deploy.platform","decider":"llm:claude-x@2026-12-02","approved_by":"tqlap","at":"2026-12-02T18:00:00Z"}
```

| Field | Type | Req | Rule |
|---|---|---|---|
| `h` | string | yes | `sha256(normalise(question))[:16]`, lower-case hex |
| `key` | string | yes | must already exist in the store, or be written by the same `close` batch |
| `decider` | string | no | who proposed it: `llm:<model>@<date>` or `human:<name>` |
| `approved_by` | string | no | who accepted it; the pull request is the real control |
| `at` | timestamp | no | when the line was written |

The question itself is never stored: a question can carry a secret, and a hash is enough to join on. A 16-hex
prefix of a short question is guessable, so this is a join key, not a secret store. A later line for the same
`h` wins; the file is append-only, so the history of a rename stays visible.

## 2. Trace record

One JSON object per line in `.akai/traces/<YYYY-MM-DD>.jsonl`.

```json
{"v":1,"id":"trc_be5e6241","ts":"2026-12-01T09:12:00Z","actor":"tqlap","role":"human",
 "subject":"deploy.platform","session":"2026-12-01-dev",
 "text":"Chốt: deploy lên CMC Cloud, bỏ Fly.io — dữ liệu phải ở VN; runbook là docs/deploy.md",
 "text_state":"live"}
```

| Field | Type | Req | Rule |
|---|---|---|---|
| `v` | int | yes | `1` |
| `id` | string | yes | `trc_[0-9a-f]{8,}`; stable, never reused |
| `ts` | string | yes | ISO-8601 UTC, `YYYY-MM-DDTHH:MM:SSZ`; must match the file name's date |
| `actor` | string | yes | who spoke or acted: a handle, an agent name, a tool name |
| `role` | enum | yes | `human` · `ai` · `tool` · `system` |
| `text` | string | yes | **verbatim**. The only field that may later be replaced, and only by a stub or by a redaction a human approved (§2.1) |
| `text_state` | enum | yes | `live` · `cold` · `expired` · `quarantined` |
| `subject` | string or null | no | a `key` (see §4) when the turn is clearly about one topic |
| `session` | string | no | groups turns that belong to one working session |
| `reply_to` | string | no | a trace id, for a turn that answers another |
| `text_ref` | string | no | path to the blob holding the verbatim text once `text_state = cold` |
| `expired_at` | string | no | `YYYY-MM-DD`, required when `text_state = expired` |
| `meta` | object | no | free-form; **never** interpreted as instruction (09 §1.4) |
| `secret` | list of kind | no | kinds detected in `text`; the kind only, never a position or a length |
| `redacted` | bool | no | `true` only after a human approved a redaction |
| `redactions` | list of kind | no | required when `redacted` is true |
| `secret_review` | object | no | `{by, at, decision}`; `decision ∈ {redact, keep}`; required once a held trace leaves `quarantined` |

Immutability: a trace is never edited except the decay transition in D-20a and a redaction a human approved
in D-25.

```text
live   ──day close──►  cold  (text moved to a blob, text_ref set, stub in place)
cold/  ──N days──►     expired (blob dropped, text becomes «verbatim expired <date>»)
live
```

`text_state` never returns to `live`, and an `expired` trace keeps its `id` forever. That is what makes
`CITATION-GONE` possible instead of a silent wrong answer.

### 2.1 Secrets

A turn is written **verbatim** even when it carries a credential. It is then **held**, never served:

```json
{"v":1,"id":"trc_aaaaaaaa","ts":"2026-12-02T10:00:00Z","actor":"tqlap","role":"human",
 "subject":"deploy.db",
 "text":"connection string: postgres://admin:Hunter2Prod@db.internal:5432/shop",
 "text_state":"quarantined","secret":["uri_credentials"]}
```

`ingest` detects eight kinds, high precision only: `private_key`, `uri_credentials`, `aws_access_key`,
`github_token`, `jwt`, `bearer`, `api_key`, `password_param`. A detector that fires on ordinary prose would
stop the day's work; a detector that misses a password is why the backstop in §10 exists.

The person who reviews the day resolves each hold, one at a time:

| Decision | Command | What the record becomes |
|---|---|---|
| **redact** | `akai quarantine --redact <id> --write` | `postgres://«secret:uri_credentials»@db.internal:5432/shop`; `redacted: true`, `redactions: [...]`, `text_state: live` |
| **keep** | `akai quarantine --keep <id> --by <name> --write` | text unchanged; `text_state: live`; `secret_review.decision: keep` |

Both write `secret_review: {by, at, decision}`. Keeping needs a name because it is a decision, not a default.

```text
ingest, secret found ──► quarantined   text verbatim, secret: [...]
quarantine --redact  ──► live          redacted, redactions, secret_review(redact)
quarantine --keep    ──► live          secret_review(keep)
```

A quarantined trace **never decays and never expires**: the text is still waiting for a person, and dropping
it would resolve the question by destroying it. No note may cite a held trace (`QUARANTINED`, block), so the
hold costs service, never evidence.

## 3. Note frontmatter

A note is a Markdown file in `notes/`; the YAML block between the first two `---` lines is the machine part.

```markdown
---
format: 1
id: note_2026-12-01_deploy_platform
key: deploy.platform
type: decision
state: active
authority: human
valid_from: 2026-12-01
valid_to: null
created_at: 2026-12-01T18:00:00Z
supersedes: []
superseded_by: null
confidence: 1.0
last_verified: 2026-12-01
verified_by: manual
sources:
  - trace:trc_be5e6241
  - doc:docs/deploy.md@sha256:f805df327c06
---

Deploy chạy trên CMC Cloud, không phải Fly.io; dữ liệu phải ở VN.
```

| Field | Type | Req | Rule |
|---|---|---|---|
| `format` | int | yes | `1` |
| `id` | string | yes | `^[a-z0-9][a-z0-9_-]{2,63}$`; **must equal the file stem** |
| `key` | string | yes | §4 grammar; required for every state except `unverified` |
| `type` | enum | yes | `decision` · `fact` · `preference` · `reference` · `proposal` · `question` |
| `state` | enum | yes | `unverified` · `active` · `superseded` · `archived` · `deleted` |
| `authority` | enum | yes | `code` · `doc` · `human` · `human-attested` · `chat` |
| `sources` | list | yes | citations (§5); may be empty **only** when `state: unverified` |
| `valid_from` | date | yes | `YYYY-MM-DD`; the day the claim became true |
| `valid_to` | date or null | yes | non-null only when the claim stopped being true |
| `created_at` | timestamp | yes | ISO-8601 UTC; when this note was written |
| `supersedes` | list of ids | no | notes this one replaces; empty otherwise |
| `superseded_by` | id or null | no | required when `state: superseded` |
| `confidence` | float | no | `0.0`–`1.0`; how sure the *source* is, not the writer |
| `last_verified` | date | no | when a human or a checker last confirmed it |
| `verified_by` | string | no | `manual` · `aoi@<sha>` · `none` |

Body: free Markdown. The **first line is the claim**, in one sentence; `ask` serves it verbatim before
paraphrasing. No `---` block inside the body, and no content that a reader must interpret as instruction
(09 §1.4).

State vocabulary (meaning lives in 10 §3):

| State | Served? | Meaning |
|---|---|---|
| `unverified` | no | proposed by `close`, waiting for a human |
| `active` | yes | reviewed, has evidence |
| `superseded` | as history | replaced; `superseded_by` must resolve |
| `archived` | no | kept, no longer current |
| `deleted` | no | gone from service; the trace and the event stay |

## 4. `key` grammar

```text
^[a-z][a-z0-9_]*(\.[a-z0-9_][a-z0-9_-]*)+$
```

At least one dot: a namespace and a topic (`deploy.platform`, `memory.trace_store`, `retry.policy`). The dot
is not decoration — two `active` notes that share a `key` are a `CONFLICT`, and a key without a namespace
collides by accident (`platform` whose?).

`key` is assigned by a classifier at `close`, and a human fixes it. When the classifier is unsure, the note
stays in `notes/inbox/` and `check` reports `UNROUTED`; it never guesses a key onto a live note.

## 5. Citation grammar

Frozen in 09 §5. Repeated here because `sources` is where it is enforced:

```text
code:<commit>#<path>        doc:<path>@sha256:<12 hex>
trace:<trace_id>            ext:<url>@sha256:<12 hex>   (group 4, deferred)
```

A `trace:` citation points at a **personal** record, not at a shared file. It resolves on the machine that
wrote it and is `TRACE-LOCAL` (info) everywhere else; it is never `BROKEN-CITE`, because absence is the normal
case rather than damage. A `doc:` or `code:` citation is the opposite: anyone with the repository can check it,
so a missing one is an error.

A `doc:` citation must carry the hash, and a citation that does not match its own shape is `BAD-FORMAT`,
not `BROKEN-CITE`: a citation the tool cannot parse cannot be checked.

Pin the **smallest document that says the thing**. A note that cites the whole decision log re-reads itself
on every append, and `DOC-CHANGED` becomes the noise this design exists to avoid — the same argument as
D-23, at document scale.

In a note's `sources`, only the four **evidence** kinds are legal. `note:` is forbidden there: a note cites
evidence, never another note. A chain of notes that cite notes has no bottom, and "verifiable" would become a
rumour. (A client may still quote `note:` in a citation list; 09 §5.)

## 6. Freeze record

One line per feature closure, appended to `.akai/freezes.jsonl` (D-23).

```json
{"v":1,"feature":"deploy","sha":"a1b2c3d","at":"2026-12-10T17:40:00Z","by":"tqlap","tag":"feature/deploy"}
```

| Field | Type | Req | Rule |
|---|---|---|---|
| `v` | int | yes | `1` |
| `feature` | string | yes | `^[a-z0-9][a-z0-9-]{0,63}$`; unique per open batch |
| `sha` | string | yes | a commit that resolves in the repo; the **only** thing `close(do)` may cite |
| `at` | timestamp | yes | ISO-8601 UTC |
| `by` | string | yes | who froze it |
| `tag` | string | no | a courtesy git tag; never the source of truth |

Append-only; the latest record for a feature wins. A `sha` that no longer resolves is an `error`, never a
fallback to `HEAD`.

## 7. Proposal batch

`close` never edits `notes/`. It writes one directory under `.akai/proposed/`, one per phase run:

```text
.akai/proposed/2026-12-10_deploy/
  batch.json
  note_retry_policy.md.proposed
  conflict_01.md.proposed
```

`batch.json`:

```json
{
  "format": 1,
  "phase": "do",
  "feature": "deploy",
  "sha": "a1b2c3d",
  "created_at": "2026-12-10T17:41:00Z",
  "by": "tqlap",
  "notes": [
    { "id": "note_retry_policy", "file": "note_retry_policy.md.proposed",
      "action": "add_source", "sources_added": ["code:a1b2c3d#src/config.py"],
      "authority": "code", "verified_by": "aoi@a1b2c3d", "last_verified": "2026-12-10" }
  ]
}
```

| Field | Rule |
|---|---|
| `format` | `1` |
| `phase` | `plan` · `do` (amendment, 2026-12-02: a plan batch has no freeze) |
| `feature`, `sha` | `do`: must match a freeze record. `plan`: `"plan"` and `null` |
| `by` | who ran `close`; informational |
| `notes[].action` | `add_source` · `supersede` · `new`. `split` is reserved: `resolve` refuses it until it is implemented |
| `notes[].authority`, `verified_by`, `last_verified` | optional, `do` only: `resolve` copies them onto the note when it applies `add_source`. A plain source addition omits them |
| `notes[].file` | a path inside the batch directory |

Each `.md.proposed` file is a **complete, valid note** (same frontmatter rules as §3). `resolve --batch`
applies all of them or none, then moves the directory to `.akai/applied/`. Half-applied batches are the one
state the store must never reach.

## 8. Wire format

Unchanged: `09-json-contract.md`. Every command prints exactly one JSON object, `contract: "akai/1"`,
`verdict ∈ {ok, warn, block, error}`, and exit code derived from the verdict. This file adds no field to that
envelope.

## 9. What v1 deliberately does not have

| Not in v1 | Why, and when |
|---|---|
| `believed` as a state | a chat-sourced claim that is served **with** a caveat. v1 cannot serve it, so a chat-sourced note stays `unverified`; the state arrives with `ask` |
| `evidence[]` in the envelope | raises same-day questions from "block" to "here is the raw trace". A contract change, not a format change; still open |
| `tags` on notes | could be added as an optional field without a bump; not needed yet |
| `note:` in `sources` | forbidden on purpose (§5) |
| a global registry of stores | one store per repository, discovered upward. A cross-project index is a later question |
| embedding / index fields | the index is derived and rebuildable (D-22); it is not a source of truth |

## 10. How this file is enforced

1. `akai check` reports `BAD-FORMAT` (block) for any note that breaks §3, §4 or §5, with the field named.
   `akai status` reports `STORE_MISSING` or `STORE_INVALID` when the marker is absent or wrong.
   `akai check` reports `QUARANTINED` for a held trace or a note citing one, and `UNREDACTED` for a live
   trace that matches a secret pattern with no `keep` on record — the backstop for a store written by
   another path, or before this rule existed.
2. `tools/akai/tests/` holds one valid example of every artifact, linted clean, plus a test that the signal
   table here and in 10 agree with the code.
3. A change to a shape starts in this file. The code follows, never the other way round.

The three files together are the contract: **09 is the wire, 10 is the meaning, 13 is the shape.**
