# PLAN: Project Knowledge Runtime and AKAI

**Status: implemented through P4, 2026-12-03.** The contract (09/10/13), the store and lint (P1), the read
path (P2), the write path (P3) and code evidence (P4) are built in [`tools/akai/akai.py`](../tools/akai/akai.py)
and covered by `tools/akai/tests/`. The live decisions are D-20…D-27 in
[04-decisions.md](04-decisions.md); [05-roadmap.md](05-roadmap.md) says what is next.

## Why this folder exists

`new.txt` describes a **Project Knowledge Runtime**: a general knowledge layer for software projects built from
evidence, a graph, a wiki, progressive reading levels, constrained LLM operations and human-decided conflicts.
AKAI narrowed that to a **governed memory**: a store, one JSON contract and lint, with the LLM as a client.
[01](01-runtime-design.md)–[03](03-mapping.md) are the akame-era design that led here; they are history, not
the current spec.

## Files

| File | What it holds |
|---|---|
| [01-runtime-design.md](01-runtime-design.md) | History: the full design from `new.txt`, in English, with gaps marked |
| [02-akame-today.md](02-akame-today.md) | History: what akame is, where its knowledge comes from, its problems |
| [03-mapping.md](03-mapping.md) | History: how akame and the design connected; where the pivot happened |
| [04-decisions.md](04-decisions.md) | Decisions D-01…D-27, with the live set marked |
| [05-roadmap.md](05-roadmap.md) | P0–P7: what is built, what is next, what stays out |
| [06-questions.md](06-questions.md) | History: every question that was asked, and which decision answered it |
| [07-reference-zero-mem.md](07-reference-zero-mem.md) | Reading note on the Zero-Mem paper (arXiv 2607.29377): source, reported numbers, what is unverified, and where it may fit. Not a decision |
| [08-direction-zero-mem-jev-mem.md](08-direction-zero-mem-jev-mem.md) | A candidate direction combining Zero-Mem retrieval with Jev-Mem's System-One split. An idea, not a decision |
| [09-json-contract.md](09-json-contract.md) | Contract `akai/1`: envelope, verdict, exit codes, citation grammar, signal list, client obligations |
| [10-invariants.md](10-invariants.md) | The rules `check` enforces. A behaviour change starts here, not in the code |
| [11-donors.md](11-donors.md) | CROW, Jev-Mem and Zero-Mem: which idea becomes which module, and the licence line |
| [12-lifecycle.md](12-lifecycle.md) | One project, the whole loop, run end to end against the real tool |
| [13-formats.md](13-formats.md) | The on-disk and on-wire shapes, frozen at v1: trace, note, freeze, batch, alias |
| [14-ask.md](14-ask.md) | The read path: three tiers, the route, and the one tier that may call a model |

Read 04 and 05 first to decide what happens next. Read 09, 10 and 13 to change the contract. Read 12 and 14
to see the loop.

## Rules for this folder

- `new.txt` is the source of the akame-era design and stays unchanged; `01-runtime-design.md` follows it.
- A recommendation is not a decision. Only the user marks a decision decided.
- The three contract files are the source of truth: **09 is the wire, 10 is the meaning, 13 is the shape.**
  Code follows them, never the other way round.
- A document in this folder is evidence for a note, not a note. It is hashed and cited; it needs no
  frontmatter (`10-invariants.md` §0).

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
