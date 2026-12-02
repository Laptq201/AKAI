# 11 Donors: what AKAI takes, and from where

**Status: reference, decided by [D-21](04-decisions.md#d-21-donor-policy-ideas-not-dependencies).**
AKAI is the product. CROW, Jev-Mem and Zero-Mem are suppliers of ideas (and, for Jev-Mem only, of MIT code).

The rule that matters: an idea is free to use, an **expression** is not. Everything below is written as *what
the idea is*, so the code can be written from this file rather than from their source.

## 1. Licence facts (checked 2026-12-01)

| Donor | Repo | Licence | Code reachable? |
|---|---|---|---|
| CROW | `crow-hq/llm-wiki-v2` | AGPL-3.0-or-later | yes — **do not copy** |
| Jev-Mem | `libingzheren/Jev-Mem` | MIT | yes — may vendor with notice |
| Zero-Mem | paper (Xiao et al., 2026) | — | no repo seen |
| OKF | GoogleCloudPlatform/open-knowledge-format | Apache-2.0 | format only, via CROW's `NOTICE` |

CROW's `AGENTS.md` asks any AI agent to state this before copying its material. This file is that statement:
AKAI takes no CROW code, no CROW prompt, and no CROW file.

## 2. CROW → ideas

| Idea | What it is, in one line | Where AKAI uses it | What we do differently |
|---|---|---|---|
| **Ingest order** | `summarize → route → match/consolidate → relate → write`, each step a replaceable function | `close --day` pipeline | runs per day, not per message; so the classifier sees the whole arc |
| **Decision record** | every step logs `(step, decider, choice, confidence, fallback)`; `decider ∈ llm · classifier · rule · code` | audit log next to every trace and note write | ours also records `subject` and the prompt version |
| **Route with fallback** | classifier picks one folder out of N; on low confidence the LLM picks; the log marks `routed by fallback` | placing a note in the tree | fallback is an `UNROUTED` inbox, never a silent LLM choice |
| **Match / consolidate** | is this the same note? merge, or write new | merge policy | **conflict first**: a contradiction becomes a conflict record, never a silent merge |
| **Conflict at read** | before answering, check whether the notes disagree; if so, tell the answer step to report every value | `ask` gate | ours persists the conflict (T3), so it is resolved once, not re-detected every question |
| **Revision / archive** | when the one document a note cites is replaced, the old body goes to `archive/` and the new body says "previously …" | note revision on `DOC-CHANGED` | same idea, plus `valid_from`/`valid_to` so the change is queryable, not only prose |
| **Append-only log** | `log.md` records every change with an author | event log | same, machine-readable |
| **Notes before answers** | answers quote notes, notes quote sources | citation chain `answer → note → trace/doc/code` | same |

**Do not take:** the prompts, the `remember()` semantics (summarize-then-merge with no state), the MCP transport
layer, the FastAPI app, the web UI, the bundling model.

Why `remember()` is not copied: it is the exact failure mode AKAI exists to fix. It files a text "like any
note", so a decision is summarized into prose and merged, with no state and no way to ask "when did this change".

## 3. Jev-Mem → MIT code (optional)

Vendor only what is genuinely hard to write. Everything else stays an idea.

| Piece | Why it is worth the copy | Notes |
|---|---|---|
| Typed decision wrapper | turns a binary proposition into a probability without generation | its upstream, `typesafe-ai/system-one-adapter-python`, is also MIT — prefer it over any adapted copy |
| Consolidation trio | three independent questions: redundancy, contradiction, obsolescence | the *thresholds* are theirs; ours will differ because our notes carry state |
| Memory node fields | content, provenance, timestamp, entities, type scores | we keep all but the embedding (which is an index, not truth) |

**Do not take:** benchmarks, datasets, their LoCoMo harness. And do not copy their "no discard at ingestion"
verbatim into code — AKAI adds `trace_tiered` / `trace_expired` (D-20a), which they do not have.

## 4. Zero-Mem → ideas

| Idea | Where it lands |
|---|---|
| Raw traces are the source of record; everything else is derived | T1 |
| Memory operations cost no tokens (no LLM in the path) | `close`, `check`, day scoping |
| Retrieval over structure (BM25 + dense + entity graph) rather than over a chat prompt | `ask` |
| Progressive resolution: index → note → evidence | answer path L0–L4 |

**Do not take:** their benchmark setup as a dependency, and do not assume their numbers transfer; AKAI's corpus
is a codebase, not LoCoMo conversations.

## 5. What this buys, and what it costs

| Gain | Cost |
|---|---|
| Any licence later (MIT now, open source if good) | ~300 lines of pipeline to write instead of copy |
| Our schema fits our notes (`state`, `key`, `valid_from`) | prompts must be written and tuned by us |
| No upstream can break us by changing | no upstream fixes arrive for free |
| Every rule traceable to a named idea | attribution work in the comments |

The 300 lines are the cheap part. The prompts are the real work, and they would have needed rewriting anyway:
CROW's prompts write CROW's note shape, not a governed one.

## 6. Provenance discipline

```
akai/
  vendor/
    jev_mem/                 # MIT only
      NOTICE                 # upstream url · commit · licence · what changed
  PROVENANCE.md              # one line per borrowed file
```

`PROVENANCE.md` line format:

```
vendor/jev_mem/typed.py | libingzheren/Jev-Mem @ <commit> | MIT | adapted: error handling, no embeddings
```

`check` reports `UNTRACKED-VENDOR` for any file under `vendor/` without a matching line. This is the same rule
as everywhere else in the design: if it cannot be verified, it may not be served.

## 7. Attribution block (README / NOTICE of AKAI)

```
AKAI takes ideas from, and is grateful to:
- llm-wiki-v2 (CROW) — AGPL-3.0-or-later. No code or prompt is copied; see PLAN/11-donors.md.
- Jev-Mem, libingzheren/Jev-Mem — MIT. <list vendored files, if any>
- Zero-Mem (Xiao et al., 2026) — ideas only.
- Open Knowledge Format — Apache-2.0, the note format idea.
```
