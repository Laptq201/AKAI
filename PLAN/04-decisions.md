# Decisions

Nothing in the codebase changes until the decisions a phase depends on are marked **decided** here. Each
entry gives the question, the options, a recommendation, and the phase it blocks
([05-roadmap.md](05-roadmap.md)). The owner of every decision is the user.

**The live decisions are D-20…D-27.** D-01…D-19 were written for the akame-era design; most were answered
by the pivot to AKAI or overtaken by a later decision. They are kept as history, and the Status column says
which.

## Summary

| ID | Question | Recommendation | Blocks | Status |
|---|---|---|---|---|
| D-01 | Where does the runtime live? | Its own repo; akame consumes it | 1 | decided: `AKAI/` is its own repo |
| D-02 | How do H/A/C/R/D map to origin and authority? | Mapping in 03-mapping §F, plus an `observed` origin | 1 | superseded by D-22 (the `authority` enum in 13 §3) |
| D-03 | Which node types and relations are in V1? | Design's list + fixes + Topic, Incident, Runbook, External | 1 | superseded by D-22/D-24 (notes, not a node graph) |
| D-04 | Where do conflicts live? | One `conflicts.tsv` plus a decisions log; docs generated | 2 | superseded by D-22 (two `active` notes on one `key`) |
| D-05 | What triggers an update? | Session start first; CI trigger later | 3 | superseded by D-23 (a phase boundary, not a trigger) |
| D-06 | Do valid operations apply directly, or through an MR? | Through an MR, always | 1 | decided: `close` proposes, `resolve`/PR commits |
| D-07 | Which tracker? | GitLab MRs and issues | 6 | deferred: an adapter detail, no tracker in v1 |
| D-08 | Which repos and languages are CodeEntity, at what granularity? | Infra + backend first; file/module/API level | 4 | superseded by AOI (code entities are AOI's job) |
| D-09 | Wiki vs `docs/`? | `docs/` becomes the wiki | 5 | superseded by D-22 (notes vs documents) |
| D-10 | Who defines Goals? | The user, as a short list | 6 | deferred: Goals are not in v1 |
| D-11 | Is live system state evidence? | Yes, origin `observed`, never cached as truth | 3 | superseded by D-20 (evidence groups) |
| D-12 | Is the self-improve memory part of the runtime? | No: stays in the harness | none | decided: no |
| D-13 | How are inferred operations and small models handled? | Separate status; no auto-apply; models later | 5, 10 | superseded by D-27 (three tiers, one model seam) |
| D-14 | Are the named inspirations real? | Research before relying on them | 4, 5, 8 | superseded by D-21 (donor policy) |
| D-15 | Storage format? | TSV + JSONL in V1; SQLite only when needed | 1 | amended by D-22 (JSON, not TSV) |
| D-16 | How is knowledge retired, and how large may it grow? | Retire rules in lint; archive, never delete | 7 | partly decided by D-20a (two-tier expiry) |
| D-17 | What happens to the 98 `R` facts? | Re-derive by parser; the rest stay unverified | 4 | out of scope: akame-specific |
| D-18 | Who may change the schema and the validator? | Validator and schema are guardrails | 1 | decided: 10 is the logic, code follows |
| D-19 | Which WorkItem types? | Feature and Bug only; decide where ops/chore work goes | 1 | deferred: WorkItems are not in v1 |
| D-20 | Which evidence sources, and how is each versioned? | 4 groups, 2 tracking regimes (git / AKAI-owned); chat thinned at day close, backfilled from AKAI's first session | 3 | decided |
| D-21 | How are CROW, Jev-Mem and Zero-Mem used? | Ideas only from CROW (AGPL); MIT code may be vendored from Jev-Mem; Zero-Mem ideas only | 3 | decided |
| D-22 | What is the format between the layers? | **JSON**, one machine format: JSONL traces, JSON contract, Markdown+YAML only for human-facing notes | 1 | decided |
| D-23 | When does memory get distilled — a clock, or a phase boundary? | **A phase boundary**: `close(plan)` any time, `close(do)` only at an `akai freeze` record. Code citations are minted only against a frozen commit | 4 | decided |
| D-24 | How do you know a repository uses AKAI? | **`.akai/store.json`, discovered upward like `git`**. `notes/` or a stray `.akai/` is not a marker | 2 | decided |
| D-25 | What happens when a chat turn contains a secret? | **Write it verbatim, hold it as `quarantined`, and let a person resolve it — redact with a visible marker, or keep it on the record** | 3 | decided |
| D-26 | Is memory shared between people? | **No: memory is personal, notes are shared.** `.akai/traces/` is never committed; a `trace:` citation is personal and is `TRACE-LOCAL` everywhere else | 3 | decided |
| D-27 | How many answers may a model write? | **Three tiers; only tier 1 may call a model, and it is a two-command seam.** Tier 0 copies a note, tier 2 refuses, and both are byte-identical across machines | 3 | decided |

**Live decisions:** D-20…D-27. Everything before them is history or an adapter detail.

---

## D-01 Where the runtime lives

- **A. Its own repo**, project-agnostic; akame is a harness that uses it, Tazo is its first project. Fits the
  design (a general runtime) and keeps akame's live-ops rules separate.
- **B. Inside akame**, replacing `knowledge/`. Fewer moving parts, but ties a general system to one project.
- **C. Prototype in `kb-harness`**, then move. Adds a migration later.

Recommendation: **A**. Phase 1 can still be tried on akame's data in a branch.

## D-02 Origin and authority

The design separates **origin** (how the fact was obtained) from **authority** (what kind of truth it claims).
akame's codes name a document.

| Code | Origin | Authority |
|---|---|---|
| H, A, C | `explicit` | `design` |
| R | `deterministic` when a parser derives it, else `explicit` + unverified | `implementation` |
| D | `explicit` (human) | `decision` |
| live reads (new) | `observed` | `runtime` |
| model proposals (new) | `inferred` / `synthesized` | none until accepted |

Open sub-question: the order of authority when they disagree (e.g. `decision` > `runtime` > `implementation` >
`design`), or no order and always a conflict. Recommendation: no automatic order; every disagreement is a
conflict, and the order is only a hint shown to the human.

## D-03 Ontology and relations for V1

Gaps in the design itself:

- `DEPENDS_ON` has no endpoints (§4).
- Used but not defined: Release node; `OWNS`, `RELEASES` (§2); `RESULTED_IN`, `IMPLEMENTS`, `MODIFIED_BY` (§5);
  `IMPORTS` (§24).

Needed for Tazo and akame's knowledge:

- Nodes: `Topic` (Kafka topics; CodeEntity subtype or own type), `Incident`, `Runbook`, `External` (vendor or
  third-party service).
- Relations: `ROUTES_TO`, `PUBLISHES`, `CONSUMES`, `DEPLOYS` (manifest → component), `PROVISIONS`
  (Terraform → resource), `SUPERSEDES` (decision → older value or edge).

Recommendation: define each inverse once (`MODIFIES` / `MODIFIED_BY`) and store one direction only.

## D-04 One home for conflicts

Today: a derived list in the digest (11 keys) and `docs/conflicts.md` (10 open), which drift.
Recommendation: `conflicts.tsv` (id, subject, status, opened, owner) with values in `provenance.tsv`, and
`decisions.jsonl` for resolutions. `docs/conflicts.md` and the digest section are generated. A session starts
by listing open conflicts with their age.

## D-05 Trigger

- **A. Session start** (as now, but reading the diff and recording a checkpoint).
- **B. CI job** on pushes to source repos that opens an MR with proposed knowledge changes.
- **C. Webhook service** (the design's event-driven model).

Recommendation: **A** in V1, **B** once the pipeline is stable. C only if seconds-level freshness matters.

## D-06 Apply directly or through an MR

The design applies valid operations and auto-fixes deterministic lint items. akame forbids writes to `main`
outside a human-merged MR. Recommendation: every operation, including auto-fixes, lands in an MR. The
validator runs in the MR pipeline, so an invalid operation can't be merged.

## D-07 Tracker

The design assumes Jira. Recommendation: GitLab MRs and issues are WorkItems' `TRACKED_BY` target; add Jira
only if it is in use.

## D-08 Scope of CodeEntity

Questions: which repos (devops, tazo-gitops, backend, frontend, others), which languages (CLAUDE.md mentions
Gradle and `com.vcontest:common-*`, which suggests JVM; Python was also mentioned; to confirm), and what
granularity.
Recommendation: infra repos and one backend repo first; file, module and API level by default; function level
only for changed files or on request.

## D-09 Wiki vs `docs/`

Recommendation: `docs/` is reorganized as the wiki (§6C layout); no second copy of the same knowledge.

## D-10 Goals

Nothing in akame records Goals. Recommendation: the user writes 3–7 Goals once; WorkItems link to them.

## D-11 Live state as evidence

Recommendation: yes. An observation records the command or query, its timestamp and a short result, with
origin `observed`. It supports or contradicts facts but never replaces them silently, and it expires.

## D-12 Procedural memory

The self-improve loop is memory about the agent, not the project. Recommendation: it stays in the harness,
unchanged, with its own lifecycle. The runtime may link an Incident to the lesson it produced.

## D-13 Inferred operations and model routing

Recommendation: an operation with origin `inferred` is stored with status `proposed` and shown separately;
it never auto-applies and never mixes with explicit facts. Model routing (§21) waits until there are real
tasks to benchmark.

## D-14 Named inspirations

Graphify, CROW and TextFold (§15–16, §27, §30) are taken from the source as given and unverified.
Recommendation: look each one up before building on it; the design stands without them.

## D-15 Storage format

Recommendation: TSV for nodes, relations, provenance and conflicts; JSONL for decisions and events; a JSON
checkpoint per source. SQLite only when a query gets hard to express with grep and awk.

**Amended by D-22 (2026-12-02): TSV is dropped.** Every machine-readable thing is JSON or JSONL. A TSV is a
second parser, a second quoting rule and a second diff story for no gain.

## D-16 Retirement and growth

The design detects stale knowledge but has no retirement or size policy. Recommendation: a node or fact is
retired (status `retired`, kept in history) when its evidence is gone and a human confirms, or when it is
superseded by a decision. Retired rows move to an archive file. Lint reports totals per type so growth is
visible.

## D-17 The `R` facts

98 of 156 facts are values copied from repos. Recommendation: a parser re-derives those it can; a mismatch with
the copied value becomes a conflict; the rest are marked unverified until re-read.

## D-19 WorkItem types

Decided (user, 2026-11-21): keep only **Feature** and **Bug**; drop TechDebt, Refactor, Migration, Experiment
and Maintenance from `new.txt`.

Still open: akame's MR types are `feat|fix|chore|docs|ops|self-improve`. A source bump or a Terraform
resize is neither a Feature nor a Bug. Options: (a) such work isn't a WorkItem and is only a PR linked to a
Component; (b) it is recorded as a Feature; (c) a third subtype later, if the lint shows many orphan PRs.
Recommendation: (a), and revisit after the first lint run.

## D-18 Who may change the schema and the validator

If the agent can change the validator, it can change the rules that check it. Recommendation: schema files
and the validator are guardrails (like `.claude/hooks/` today): the agent proposes changes, a maintainer
applies them.

## D-20 Evidence sources and how each is versioned

Decided (user, 2026-12-01): the runtime has exactly four source groups.

| Group | Examples | In git? | Out of scope for now? |
|---|---|---|---|
| **Code** | source files, Makefile, Terraform, CI config | yes | no |
| **Doc / file in the project** | files created while working in the codebase: `docs/`, ADRs, runbooks, generated `*.md`, PDFs, scratch notes | usually not | no |
| **Chat history** | human turns and AKAI turns, every session since AKAI's first | **no** | no |
| **External world** | Confluence, Jira, vendor pricing, API limits, third-party status — anything behind a network or an API | no | **yes** — deferred |

The consequence, and the reason this is a decision rather than a list: **git can version only one of the four
groups.** Code has commits, blame, diffs and a hash to compare against. Docs and chat do not, so they need a
change signal the runtime owns itself. Two tracking regimes, one interface:

| Regime | Sources | Change signal | History kept by |
|---|---|---|---|
| **git-versioned** | code | `commit` + changed-file overlap with the note's `refs.files` | git |
| **AKAI-versioned** | docs, chat | `sha256(content)` for docs; `subject` + timestamp for chat | the append-only event log + content-addressed blobs |

Every citation uses the same shape, so the lint engine never branches on the regime:

```
code:<commit>#<path>          doc:<path>@sha256:<hash>
trace:<id>                    ext:<url>@sha256:<hash>      (deferred with group 4)
```

Rules that follow from "docs and chat are not in git":

- **A doc change is detected by hash, not by `mtime` and not by git.** `sha256` is stable across clone, copy
  and `touch`; `mtime` is not. A rename is invisible (same content, same hash); a delete is `DOC-MISSING` and
  blocks answering; an edit is `DOC-CHANGED` and only warns.
- **Doc versions are kept content-addressed** (`blobs/<sha256>`). Without git there is no other way to diff
  what changed, to roll back, or to answer "what did this ADR say when the note was written".
- **Deletion is otherwise silent**, so a manifest sweep is required: compare the directory against the last
  known `(path, hash)` set and emit `doc_snapshot` / `doc_removed` events. The manifest is derived from the
  event log, never the source of truth.
- **Chat is immutable, so it never goes stale.** `trc_01` (2026-11-25, "use CROW as the store") stays true as
  history forever; the belief drawn from it is what goes stale. The signal is a **newer trace on the same
  `subject`**, assigned at write time, not the age of the trace.
- **Authority hint**: `code` > `doc` > `chat` (human `decision` above AI `observation`). A doc may not
  silently supersede code; the disagreement becomes a conflict (see D-02).
- **Group 4 stays deferred, not designed out.** When it arrives it enters as `state: believed` with a URL
  hash, never as `active`, so no migration is needed.

Still open:

- **Backfill boundary for old chat**: which sessions, from which date, and whether pre-cutover chat is marked
  `chat-legacy` (supporting evidence only, never the sole basis of an `active` note).
- **Blob retention**: permanent for docs, or zstd-cold after N months (the same question as trace retention).
- **Whether docs eventually move into git**: if they do, the `doc:` scheme stays and the regime for that path
  can be upgraded without touching notes.

### D-20a Chat retention: thinned at day close, never discarded at ingestion

Decided (user, 2026-12-01). Fixes the three open points above.

**Backfill starts at AKAI's first session, not today.** Day zero is the first time AKAI talked to the user.
So the day-close job cannot be "run at midnight from now on": it must be **idempotent and retroactive**,
keyed by the session's own timestamp:

```
akai close --day <YYYY-MM-DD>     # logical day = the day of the session, not the day the job runs
akai close --backfill             # walk every session from day zero, in order
```

Re-running a day must produce the same result. Otherwise a backfill and a nightly run disagree.

**Retention is two-stage decay, not deletion.** Jev-Mem is explicit that dropping observations at ingestion
loses information that only matters later ("The current design preserves observations rather than making an
irreversible learned store-or-discard decision at ingestion time… Selectivity is instead introduced when
memory structure is constructed and later when memory is retrieved"), and that consolidation preserves raw
observations rather than replacing them. AKAI keeps that rule and adds the tiering the user asked for:

| Stage | When | What happens | Reversible |
|---|---|---|---|
| **1. Day close** | end of each logical day | every turn gets a thin stub: `id, ts, actor, subject, type, hash, decision?`. Verbatim text moves to cold storage. Notes are consolidated: merge / promote / supersede proposals. **Nothing is deleted.** | yes |
| **2. Expiry** | after N days (default 30) | turns **not referenced by any note, decision, conflict or trace-link** lose their verbatim text. The stub stays. A note that later cites it sees `CITATION-GONE`, visibly, never silently | no (stub remains) |

The stub is what makes this safe: the event log stays append-only, and a pruned turn is a recorded event
(`trace_tiered`, `trace_expired`), not a rewrite of history.

**What is worth keeping is decided by type, not by model judgement:**

| Turn | Verbatim text | Rationale |
|---|---|---|
| human `decision` / `preference` | **kept forever** | tiny, and it is the highest-authority evidence in the system |
| human question / context | kept while referenced by a note | otherwise only the stub |
| AKAI `observation` / explanation | kept only while cited | long, low authority, and re-derivable from the note |
| tool output / logs | hash + first line only | bulk, and the source can be re-read |

**Doc location.** Group 2 means **files reachable by a path on the working machine**, created while working in
the codebase. Anything behind a network or an API — Confluence, Jira, a vendor's docs — is group 4, deferred;
it enters later as `ext:<url>@sha256:<hash>` with `state: believed`, never `active`.

Open parameters (not decisions): the expiry window N, and how long cold storage keeps verbatim text before it
is dropped. Both are tuning, and both are visible in lint as `trace_tiered` / `trace_expired` counts.


## D-21 Donor policy: ideas, not dependencies

Decided (user, 2026-12-01). Licences verified in the repositories on 2026-12-01.

| Donor | Licence | What we take | What we must do |
|---|---|---|---|
| **CROW** (`llm-wiki-v2`) | **AGPL-3.0-or-later** | **ideas only** — no file, no prompt, no code | attribute in the docs; write our own prompts |
| **Jev-Mem** (`libingzheren/Jev-Mem`) | **MIT** | code allowed (typed control, consolidation) | keep the copyright notice; record it in `PROVENANCE.md` |
| **Zero-Mem** | paper only; no repository seen | ideas only | cite the paper |
| **OKF** (the note format CROW inherits) | Apache-2.0, per CROW's `NOTICE` | the on-disk note format as an idea | attribute |
| **AOI** | ours | — | — |

The choice is driven by distribution, not by taste: AKAI is personal/internal now and may be open-sourced if
it holds up. Taking CROW's code would have made AKAI AGPL for good, and closed the option of ever publishing
it under a permissive licence. Taking its ideas keeps that option open.

Rules:

- **No dependency, no service, no copied prompt.** AKAI does not import `llmwiki2`, does not run it, and its
  prompts are written for AKAI's own schema (which differs: `state`, `key`, `sources`). The prompts are the part
  where AGPL would bite hardest and where our schema makes theirs a poor fit anyway.
- **Clean-room, not paraphrase.** An idea may be read and re-expressed; a sentence-by-sentence rewrite of their
  prompt, or a function copied with renamed variables, is a derivative work. Write from this plan, not from their
  file.
- **One line per borrowed file.** A file of donor code may enter only with its upstream URL, commit, licence, and
  an entry in `PROVENANCE.md`. `check` will later report `UNTRACKED-VENDOR` for anything else.
- **AKAI's own licence: MIT for now.** Permissive, compatible with every future choice, and relicensable by a
  solo author. Revisit only when AKAI is actually published.
- **Attribute where it is used, not only in a list.** The comment beside a rule says which idea it came from, so
  the next reader does not have to reconstruct the history.

The map of which idea becomes which module, and what must not be copied, is
[11-donors.md](11-donors.md).

## D-22 The format between the layers is JSON

Decided (user, 2026-12-02). One machine format end to end, so there is one parser, one schema and one story
about what changed.

| Layer | On disk | Read by |
|---|---|---|
| T1 traces | `*.jsonl` — one JSON object per line | the engine, `jq`, `git diff` |
| contract | JSON | every adapter |
| T2 notes | Markdown + YAML frontmatter | **people** in an editor; the engine parses the frontmatter into JSON |
| index | SQLite, rebuilt from the above | the engine only — never a source of truth |

YAML appears in exactly one place: the **label at the top of a Markdown note**, because a person edits that
file by hand and the label has to stay readable. The engine converts it to JSON immediately; nothing
downstream sees YAML.

Rejected, and why:

- **TSV** (the original D-15): a second quoting and escaping rule, a second parser, and no way to nest a
  citation list. Also unreadable once a field contains a tab.
- **A custom line format**: one more thing to document and to get wrong. JSON already has a spec, a schema
  story and a diff story.
- **Storing notes as JSON**: the note is the artifact a human reviews; JSON would make every review a fight
  with quoting, and would make `git diff` useless.
- **A database as the primary store**: it hides the bytes, so a note stops being reviewable in a PR. SQLite is
  kept, but only as a derived index that can be deleted and rebuilt (`check --rebuild`).

Consequence for the contract: `akai/1` is JSON on stdout, one object per call. An adapter that cannot parse
JSON is not an adapter — it is a guess.

## D-23 Distill at a phase boundary, not on a clock

Decided (user, 2026-12-02). D-20a says staleness is not a clock; the distillation rhythm has to obey the same
rule, and until now it did not (`close --day` was a clock).

A task has two phases, and each ends at a boundary the people already recognise:

| Phase | What flows in | What `close` may run | Ends when |
|---|---|---|---|
| **PLAN** | traces: decisions, constraints, rejected options, open questions | `close --phase plan`, **many times** | the user says the plan is settled |
| **DO** | commits, and traces: deviations, new constraints, fixes | **nothing** | the user says the feature is final |
| **FREEZE** | one commit, one feature | `close --phase do`, **once** | — |

### Why DO closes nothing

A `code:<sha>#path` citation is a snapshot. Minting it while the code still moves makes the next commit mark
every citing note `CODE-CHANGED`; the warning fires on work that is going as intended. A check that cries
wolf on every commit is a check people turn off, and then the real warning is lost too.

So during DO the notes carry no `code:` citation at all, and `check` is silent about code — not because it
skips the check, but because no note makes a claim about code yet.

Plan changes during DO are normal and wanted ("the user watches the work and updates the plan"). They go
through `close --phase plan` again, producing a superseding note that a human approves. The DO phase does not
freeze the plan; it just does not mint code evidence against it.

### The freeze record

`akai freeze --feature <name>` appends one line to `.akai/freezes.jsonl`:

```json
{"feature": "deploy", "sha": "a1b2c3d", "at": "2026-12-10T17:40:00Z", "by": "tqlap"}
```

The store owns this record, not a git tag: AKAI keeps its own state (D-20, two tracking regimes), and a team
that does not tag consistently would otherwise make `close(do)` impossible. A git tag may be created as a
courtesy; it is not the source of truth.

`close --phase do --feature deploy` reads that `sha` and nothing else. A `sha` that no longer resolves is an
error, not a silent fallback to HEAD.

### `close(do)` is a batch, and it classifies rather than rewrites

It touches most notes, so per-note review is not realistic. It writes one proposal batch and one diff:

```text
.akai/proposed/2026-12-10_deploy/
  note_deploy_platform.md.proposed    + cite code:a1b2c3d#deploy.yaml
  note_retry_policy.md.proposed       + cite code:a1b2c3d#src/config.py
  conflict_01.md                      design vs implementation: jitter
```

A human approves the batch once (`resolve --batch`). The tool never rewrites a set of notes on its own.

What changes per note depends on the kind of claim:

| Note | Before | After `close(do)` |
|---|---|---|
| **decision** — "deploy on CMC because the data stays in VN" | `authority: human` | **unchanged**. Config in the repo does not make a decision a code fact |
| **fact** — "retry is 3 times, exponential" | `authority: human` | `authority: code`, `verified_by: aoi@<sha>` |
| **mixed** — "deploy on CMC and the config is in `deploy.yaml`" | one note | **split** into two notes, one `type` each |

Trace evidence is appended to, never replaced. A PLAN trace is never deleted by a DO close.

### Consequence for the day close

`close --day` survives only as a **safety net for traces**: a task that spans three days, or a conversation
that wanders, still gets distilled. It never mints code citations. The primary rhythm is the phase boundary.

Rejected: closing DO continuously (noise, see above); closing DO on a merge commit (merges batch several
features into one marker and cannot say which feature is final); closing DO on a git tag alone (depends on a
convention the store cannot verify).

## D-24 The marker is `.akai/store.json`

Decided (user, 2026-12-02).

A repository uses AKAI if, and only if, it contains `.akai/store.json` with `format: 1`. Nothing else counts:

| Seen | Conclusion |
|---|---|
| `notes/` | nothing: a common directory name |
| `.akai/traces/` | nothing reliable: no version, no roots |
| `.akai/store.json`, valid | **this repo uses AKAI**, and here is where everything lives |
| `.akai/store.json`, malformed or unknown `format` | `STORE_INVALID`: an error, never "no store" |

Commands discover the store the way `git` does: walk upward from the working directory, stop at the first
valid descriptor. In a monorepo the nearest store wins. `--root` moves the start; explicit
`--notes`/`--docs`/`--traces` override discovery entirely, so `lint --docs paper` still works on any folder.

`akai status` exists to answer the question in one command, from any subdirectory:

```text
akai status (akai/1) — verdict: OK
  store   /work/shop-api/.akai/store.json  · format 1 · shop-api
  notes   4
  traces  12
  freezes 1
```

The descriptor is optional for a store that is only ever driven with explicit paths; it is required for the
store to be *findable*. That is why it is a marker and not a config file.

Consequence, and the reason this is a decision rather than a convenience: **the marker is committed, the
memory is not.** `.akai/traces/` is the conversation and stays on the machine that recorded it (D-26); only
the marker, the freezes and the notes travel. The line below that said traces must be committed was wrong and
is superseded.

This supersedes the line in 13 §9 that said v1 would have no store descriptor: the reason given there ("a
manifest would break `lint --docs paper`") was wrong — explicit paths take precedence, so it breaks nothing.

## D-25 A secret is held, not dropped

Decided (user, 2026-12-02). Three answers were on the table, and the choice was to keep all three, in order:

| When | What happens |
|---|---|
| the turn is written | **verbatim**, with `text_state: quarantined` and `secret: [kinds]` |
| the day is reviewed | a person runs `akai quarantine`, then `--redact` or `--keep --by <name>` |
| after that | the trace is `live`; the choice is in `secret_review` and cannot be re-litigated silently |

### Why the turn is not refused

Refusing to write is the safest thing for the secret and the worst thing for the project: the turn is gone,
so the note that needed it can never be written, and nothing in the store records that the conversation had a
hole in it. The plan would look complete and be wrong. Holding costs service, not evidence.

### Why the redaction is not silent

Redaction at ingest would be an invisible edit to the record — the exact move this design exists to prevent.
So a secret is redacted only by a person, only on a specific trace, and the result says so twice: in the text
(`«secret:uri_credentials»`) and in the frontmatter (`redacted: true`, `redactions: [...]`). A reader who sees
the marker knows the evidence was cut, where, and of what kind — without knowing the value.

`postgres://«secret:uri_credentials»@db.internal:5432/shop`

The marker replaces only the `user:pass` part, so the URL stays readable and the host is still evidence.

### Why keeping is allowed, and requires a name

Some secrets are not secrets: a local dev password, a test key already in the repo, a credential the team is
about to rotate. A tool that forbids that judgement forces people to launder the conversation through another
channel, and the store loses the turn. So `--keep` exists — and it writes `secret_review: {by, at, decision}`,
because a decision without a name is a rumour. `--by` is required for `keep` and optional for `redact`: one is
safe, the other is a judgement.

### The quarantine never decays

A held trace is not thinned at day close and not expired at day 30. Dropping the text would resolve the
question by destroying the thing that was being asked about. It waits.

### The backstop

`UNREDACTED` fires on a **live** trace that still matches a secret pattern with no `keep` on record. That
covers what `ingest` cannot: a trace written by hand, a store created before this rule, a client that
bypassed the path. Ingest is a door; `check` is the wall behind it.

### Format cost

This adds one enum value (`quarantined`) and four optional fields (`secret`, `redacted`, `redactions`,
`secret_review`). Strictly, a new enum value is a v2-grade change; v1 has no installed base outside this
repository, so it is taken into v1 and recorded here rather than discovered later. Once a store exists in the
wild, the same change is `akai/2`.

## D-26 Memory is personal, knowledge is shared

Decided (user, 2026-12-02). AKAI has no shared memory today, and should not pretend to: each person keeps
their own conversation on their own machine, and what a team shares is the **notes**.

| Artifact | Shared? | Why |
|---|---|---|
| `notes/` | **yes**, reviewed in a PR | it is the knowledge: the distilled claim, with its citations |
| `.akai/traces/` | **never** | it is the conversation, and a secret committed once cannot be removed |
| `.akai/store.json` | yes | the marker (D-24) |
| `.akai/freezes.jsonl` | yes | `code:<sha>` citations resolve against it |
| `.akai/proposed/` | no | working state |

This reverses the sentence in D-24 that said traces must be committed to avoid `BROKEN-CITE`. That sentence
was right about citations and wrong about safety, which is the wrong order.

### What a citation means now

`trace:<id>` points at a **personal** record. It resolves on the machine that wrote it, and on any other
machine it is `TRACE-LOCAL` (info): "this claim rests on a private record you cannot read". Not an error —
absence is the normal case, not damage. `doc:` and `code:` are the opposite: anyone with the repository can
check them, so a missing one is still `BROKEN-CITE` (block).

The consequence is a rule about what a note must contain: **the note has to stand on its own**, because for
every other person the trace does not exist. A note whose only support is a trace is a note that says "one
person heard this on 2026-12-01" — which is exactly what `authority: human` means.

### Where the leak actually is

Not git. `close` reads a trace and writes a note, and the note *is* committed; the demo does it by hand and
the demo copies the turn into the body. So the path a secret takes is **trace → note → git**, and D-25's
quarantine sits on that path: `close` never distils a trace that is not `live`.

### The hole this leaves, and when to close it

Without a shared record of trace ids, a typo (`trace:trc_abc123` when the id is `trc_abc12f`) looks exactly
like a colleague's private record. Both are `TRACE-LOCAL`. That is acceptable while a store has one author.

When a notes repository is shared by more than one person, the fix is a committed **ledger**: one line per
trace with `{id, ts, actor, role, subject}` and no text. An id in the ledger is someone's record
(`TRACE-LOCAL`); an id in neither is a typo (`BROKEN-CITE`). The ledger is deliberately not built yet: it
solves a problem that does not exist until there is a second author.

Rejected: committing a hash of the text. A hash of a short turn is brute-forced in seconds, so it is a leak
dressed as a checksum. Rejected: committing traces and relying on the secret detector — eight patterns
missing one key is not a risk worth taking with a permanent record.

## D-27 `ask` has three tiers, and only one may call a model

Decided (user delegated the design, 2026-12-02). The read path is where the whole architecture either keeps
its promise or breaks it, so it is a decision, not an implementation detail. The full design is
[14-ask.md](14-ask.md); this is the part that must not drift.

| Tier | Condition | Model | Token |
|---|---|---|---|
| **0 serve** | exactly one `active` note on the key, no `block` finding, question is a lookup | no | **0** |
| **1 compose** | the note is servable but the question needs a sentence that is not in it | 1 call | bounded |
| **2 refuse** | no key / tie, no `active` note, `CONFLICT`, or a `block` finding | no | **0** |

Tier 0 copies the note's **first paragraph** verbatim. A paragraph, not a sentence: choosing a sentence is
interpretation, and tier 0 is not allowed to interpret. The consequence is a writing rule — the lead paragraph
must answer the question the note exists to answer — and a decision note therefore puts the decision and its
reason in the same paragraph, so "why" stays a lookup on a decision. "Why" on a `fact` note is tier 1, and
"which should we choose" is always tier 1: those need a sentence the note does not contain.

**Routing is a seam.** `.akai/aliases.jsonl` (committed, hash of the normalised question only — never the
question) is filled by an LLM at `close` and approved by a human in a PR; a deterministic rule scores keys by
namespace tokens. A tie is a refusal, never a guess. `ask` never calls a model, so the router cannot become one.

**What this does to the promise.** "Any LLM gives the same citations and caveats" is now exact where it
matters: tiers 0 and 2 have no model, so they are byte-identical; tier 1's citations are the note's, fixed
before generation, and its prose is marked `COMPOSED`. The honest sentence is *citations and caveats are
identical at every tier; prose is identical except at tier 1, where it is marked*.

Rejected: answering from raw traces (Zero-Mem's advice). Retrieving 40 turns and asking a model to pick one is
the exact path to hallucination; the note is where a human already said "this is true", and the trace stays as
evidence behind it. Rejected: letting an LLM route at `ask` time — it turns every 0-token question into a
model call and makes two machines disagree. Rejected: a time-based or confidence-based gate — the gate counts
notes and findings, which is deterministic and testable.

Cost accepted: a thin lead paragraph yields a verbatim but useless answer. That is visible and fixable in the
note, which is the right place for it; a lint rule that judged the body would violate 10 §4.
