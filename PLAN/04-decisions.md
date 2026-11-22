# Open decisions

Nothing in the codebase changes until the decisions a phase depends on are marked **decided** here. Each
entry gives the question, the options, a recommendation, and the phase it blocks
([05-roadmap.md](05-roadmap.md)). The owner of every decision is the user.

## Summary

| ID | Question | Recommendation | Blocks | Status |
|---|---|---|---|---|
| D-01 | Where does the runtime live? | Its own repo; akame consumes it | 1 | open |
| D-02 | How do H/A/C/R/D map to origin and authority? | Mapping in 03-mapping §F, plus an `observed` origin | 1 | open |
| D-03 | Which node types and relations are in V1? | Design's list + fixes + Topic, Incident, Runbook, External | 1 | open |
| D-04 | Where do conflicts live? | One `conflicts.tsv` plus a decisions log; docs generated | 2 | open |
| D-05 | What triggers an update? | Session start first; CI trigger later | 3 | open |
| D-06 | Do valid operations apply directly, or through an MR? | Through an MR, always | 1 | open |
| D-07 | Which tracker? | GitLab MRs and issues | 6 | open |
| D-08 | Which repos and languages are CodeEntity, at what granularity? | Infra + backend first; file/module/API level | 4 | open |
| D-09 | Wiki vs `docs/`? | `docs/` becomes the wiki | 5 | open |
| D-10 | Who defines Goals? | The user, as a short list | 6 | open |
| D-11 | Is live system state evidence? | Yes, origin `observed`, never cached as truth | 3 | open |
| D-12 | Is the self-improve memory part of the runtime? | No: stays in the harness | none | open |
| D-13 | How are inferred operations and small models handled? | Separate status; no auto-apply; models later | 5, 10 | open |
| D-14 | Are the named inspirations real? | Research before relying on them | 4, 5, 8 | open |
| D-15 | Storage format? | TSV + JSONL in V1; SQLite only when needed | 1 | open |
| D-16 | How is knowledge retired, and how large may it grow? | Retire rules in lint; archive, never delete | 7 | open |
| D-17 | What happens to the 98 `R` facts? | Re-derive by parser; the rest stay unverified | 4 | open |
| D-18 | Who may change the schema and the validator? | Validator and schema are guardrails | 1 | open |
| D-19 | Which WorkItem types? | Feature and Bug only; decide where ops/chore work goes | 1 | partly decided |

**Decide first:** D-01, D-02, D-06. They shape the schema, and every later phase depends on it.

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
