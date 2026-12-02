# PLAN: Project Knowledge Runtime and akame

**Status: draft, under discussion.** No code changes follow from this folder until the decisions each phase
needs are marked decided in [04-decisions.md](04-decisions.md).

## Why this folder exists

`new.txt` describes a **Project Knowledge Runtime**: a general knowledge layer for software projects built from
evidence, a graph, a wiki, progressive reading levels, constrained LLM operations and human-decided conflicts.
akame is a smaller system that already does part of this for one project (Tazo). This folder makes the
connection explicit before anything is built.

## Files

| File | What it holds |
|---|---|
| [01-runtime-design.md](01-runtime-design.md) | The full design from `new.txt`, in English, with gaps marked as notes |
| [02-akame-today.md](02-akame-today.md) | What akame is, where its knowledge comes from, its problems, with evidence |
| [03-mapping.md](03-mapping.md) | What akame already has, what the design adds, what the design lacks, where they disagree, how data migrates |
| [04-decisions.md](04-decisions.md) | Open decisions with options and recommendations |
| [05-roadmap.md](05-roadmap.md) | Phases, what each needs, delivers and how we know it's done |
| [06-questions.md](06-questions.md) | Every open question in one place, with what is decided so far and which plan changes wait on your answers |
| [07-reference-zero-mem.md](07-reference-zero-mem.md) | Reading note on the Zero-Mem paper (arXiv 2607.29377): source, reported numbers, what is unverified, and where it may fit. Not a decision |
| [08-direction-zero-mem-jev-mem.md](08-direction-zero-mem-jev-mem.md) | A candidate direction combining Zero-Mem retrieval with Jev-Mem's System-One split, and the state layer AKAI still has to build. An idea, not a decision |
| [09-json-contract.md](09-json-contract.md) | Contract `akai/1`: envelope, verdict, exit codes, citation grammar, signal list, client obligations |
| [10-invariants.md](10-invariants.md) | The rules `check` enforces. A behaviour change starts here, not in the code |
| [11-donors.md](11-donors.md) | CROW, Jev-Mem and Zero-Mem: which idea becomes which module, and the licence line |
| [12-lifecycle.md](12-lifecycle.md) | One project, sixteen steps, run end to end against the real tool |
| [13-formats.md](13-formats.md) | The on-disk and on-wire shapes, frozen at v1: trace, note, freeze, batch, alias |
| [14-ask.md](14-ask.md) | The read path: three tiers, the route, and the one tier that may call a model |

Read in that order. To decide what happens next, read 04 and 05 only.

## Rules for this folder

- `new.txt` is the source and stays unchanged; `01-runtime-design.md` follows it. Where 01 deliberately
  differs (a user decision), it carries a **Note** saying what changed and why. Today: WorkItem types (D-19).
- A recommendation is not a decision. Only the user marks a decision decided.
- Facts about akame in `02` cite a file or a command. If one stops being true, fix it there.

## Terms

| Term | Meaning |
|---|---|
| Runtime | The knowledge system described in `new.txt` |
| Harness | The agent setup around a model: CLAUDE.md, hooks, skills, sub-agents, MR review. akame is a harness |
| Evidence | A real source: Git, a document, a tracker, a human decision, a live reading |
| Provenance | Where a fact came from: origin, authority and a pointer |
| Origin | How it was obtained: deterministic, explicit, inferred, synthesized (and `observed`, proposed) |
| Authority | What kind of truth it claims: design, implementation, decision, runtime |
| Conflict | Two trusted sources give different values for the same thing |
| Lint | A check on the knowledge itself: orphans, stale state, broken links, duplicates, conflicts |
| L0–L4 | Reading levels: identity, overview, state, evidence, raw source |
| Guardrail | A file the agent may not change itself (hooks, settings, tests) |
