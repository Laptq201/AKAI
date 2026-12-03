# Roadmap

The akame-era ten-phase plan is in [06-questions.md](06-questions.md) as history. It assumed a graph, a
tracker and a wiki. AKAI became a smaller thing first: a **governed memory** — a store, one JSON contract,
and lint — with the LLM as a client. This is the roadmap for that thing.

A phase starts only when the decisions it needs are marked decided in [04-decisions.md](04-decisions.md).
The live decisions are D-20…D-27.

| Phase | Name | Needs | State |
|---|---|---|---|
| P0 | Contract | D-22, D-24 | **done** — 09, 10, 13 frozen at v1 |
| P1 | Store and lint | D-20, D-24, D-25 | **done** — `lint`, `status`, `quarantine` |
| P2 | Read path | D-27 | **done** — `ask` tiers 0 and 2 |
| P3 | Write path | D-23 | **done** — `close(plan)`, `resolve`, `freeze` |
| P4 | Code evidence | D-23 + AOI | **done** — `close(do)` + `aoi mint` |
| P5 | Lifecycle | D-16, D-20a | next — `ingest`, `expire` |
| P6 | Adapters | none | partial — skill done; MCP, CI later |
| P7 | Scale and many authors | D-26 | deferred |

---

## P0: Contract

- Deliver: [09-json-contract.md](09-json-contract.md), [10-invariants.md](10-invariants.md),
  [13-formats.md](13-formats.md). One JSON object per command, one exit code per verdict, one shape per
  artifact.
- Done when: the signal table in 09, the table in 10 and `akai.SEVERITY` agree; a test enforces it.

## P1: Store and lint

- Deliver: `.akai/store.json` discovered upward (D-24); `init` writes the store and the `project.overview`
  note; `lint`, `status`, `quarantine`; note-vs-document,
  the state machine, secret detection and holds (D-25); `trace:` citations are personal (D-26).
- Done when: a clean store lints `ok`; every signal in 10 has a test; a secret never reaches a note without a
  human decision.

## P2: Read path

- Deliver: `ask` with three tiers (D-27). Tier 0 copies the note's first paragraph, tier 2 refuses, and tier 1
  is a two-command seam (`--context`, `--check`) with no model inside the tool. Routing by a committed
  hash-only alias table plus a deterministic token rule; a closed meta-word set reaches `project.overview`; a
  tie refuses.
- Done when: two machines get the same `answer`, `citations`, `caveats` and `withheld` at tiers 0 and 2;
  tier 1 cannot widen a citation or invent a number.

## P3: Write path

- Deliver: `close --phase plan` writes one batch and never `notes/`; `resolve --batch/--activate/--approve/
  --keep/--key` is the only way a state changes; `freeze` records `{feature, sha}`.
- Done when: a batch applies all-or-nothing; a chat-only note cannot become active; a conflict is decided by
  a human, with a reason.

## P4: Code evidence

- Deliver: `close --phase do --feature <name>` reads the latest freeze, asks **AOI** to mint
  `code:<sha>#path` from a fact note's lead claim, and writes one `add_source` batch. A decision note is left
  alone; a fact becomes `authority: code`, `verified_by: aoi@<sha>`; a mixed claim is refused with
  `MIXED-NEEDS-SPLIT` until a human splits it.
- Done when: a fact note gets a real citation at the frozen sha, a decision note does not, and no note is
  written before `resolve --batch`.

## P5: Lifecycle

- Deliver: an `ingest` writer (append a trace, detect a secret at write time, never a hand-edited JSONL) and
  `expire` (D-20a: drop the verbatim text of an uncited trace, keep the id and a stub; `CITATION-GONE`).
- Done when: a trace can be written and expired by the tool alone; a cited trace cannot be expired; the
  store stays readable with `grep`, `jq` and `git diff`.

## P6: Adapters

- Deliver: a skill ([`skills/akai/SKILL.md`](../skills/akai/SKILL.md)), an MCP server and a CI job over the
  same contract. They are disposable: the store and the lint rules are the product.
- Done when: an adapter adds no rule, no state and no field; it only calls commands and renders them.

## P7: Scale and many authors

- Deliver: an index or BM25 **only if** `ask` becomes slow on a real store; a trace ledger for a second
  author (D-26); `ext:` citations for group-4 sources (D-20); `LEAD-THIN` if note quality becomes the
  bottleneck.
- Done when: a measured problem exists. None of these is needed for the current store, and adding one early
  would change retrieval before there is a reason.

---

## What stays out of v1

| Not in v1 | Why |
|---|---|
| a node graph, a wiki, WorkItems, Goals | the pivot: notes and citations answer the questions that matter |
| a tracker integration | an adapter detail; the contract does not name a tool |
| a model in `lint`, `close` or `ask` tiers 0/2 | the promise is identical citations and caveats |
| an embedding index | it changes retrieval, and then two machines disagree |
| deleting a note | history is evidence; `deleted` is a state, not a removal |
