# 14 Ask: three tiers, and only one may call a model

**Status: P1 implemented, 2026-12-02.** This is the read path. `close`/`resolve` are P3/P4 and are specified
here only as far as they decide what `ask` may say. The rule from [10](10-invariants.md) holds: this file is the
logic, `tools/akai/akai.py` is one implementation.

## 1. The promise, and the one place it can break

> Any LLM in the AKAI role gives the **same citations and the same caveats**, and refuses in the same cases.

That sentence is only true where no model writes prose. So `ask` has three tiers, and exactly one of them is
allowed to call a model:

| Tier | Name | Model | Token | What it does |
|---|---|---|---|---|
| **0** | serve | **no** | **0** | copies the lead paragraph of one `active` note |
| **1** | compose | 1 call | bounded | one generated answer over the note (P2) |
| **2** | refuse | **no** | **0** | says why there is no answer, and stops |

Tier 0 and tier 2 are byte-identical across machines and across models, because no model participates. Tier 1
is **not** byte-identical — two models write different prose. What stays identical at tier 1 is the evidence:
the citation set is the note's, fixed before the model is called. The promise therefore becomes precise:

- **citations and caveats: identical at every tier.**
- **prose: identical at tier 0 and tier 2; paraphrased at tier 1, and marked `COMPOSED` so a reader knows.**

A design that only had tier 1 would be a chatbot with extra steps. Tiers 0 and 2 are the product.

## 2. The gate

Evaluated in this order; the first match decides the tier. Order is part of the contract, because it decides
which caveat a reader sees.

| # | Condition | Tier | Signal |
|---|---|---|---|
| 1 | no key matches, or two keys match equally | 2 | `ROUTE-UNCONFIRMED` |
| 2 | key has **0** `active` notes | 2 | `NO-EVIDENCE` |
| 3 | key has **>1** `active` notes | 2 | `CONFLICT` |
| 4 | the note has a `block` finding | 2 | that finding's signal |
| 5 | the note's body is empty | 2 | `NO-EVIDENCE` |
| 6 | the question asks for a judgement (`nên chọn`, `so sánh`, `which`, …) | 1 | `COMPOSE-NOT-IMPLEMENTED` (P1) |
| 7 | the question asks **why**, and `type != decision` | 1 | `COMPOSE-NOT-IMPLEMENTED` (P1) |
| 8 | otherwise | **0** | — |

Why this order:

- **Route before evidence.** An unrouted question has no note to check; reporting `NO-EVIDENCE` would blame the
  store for the router's failure.
- **Conflict before block findings.** A conflict withholds *every* contender; a block finding withholds one.
  The wider refusal is the honest one.
- **Evidence before question shape.** A note that may not be served may not be composed from either.

Tier 0 is earned, never assumed. The default in the code is `block`, and each condition above is an explicit
exit from it.

## 3. Route: question → key

A seam, not a policy. Today it is two rules; at `close` an LLM may propose entries for the same table, and
`ask` does not change.

```
alias hit  →  rule score  →  none / ambiguous
```

### 3.1 Alias table

`.akai/aliases.jsonl`, committed (it is a decision, not a conversation):

```jsonl
{"h":"9f2c1a3b7d4e5f60","key":"deploy.platform","decider":"llm:claude-x@2026-12-02","approved_by":"tqlap","at":"2026-12-02T18:00:00Z"}
```

| Field | Read by the tool | Meaning |
|---|---|---|
| `h` | **yes** | `sha256(normalise(question))[:16]`; the join key |
| `key` | **yes** | must exist in the store's key set |
| `decider` | no | who proposed it (an LLM, with model and date) |
| `approved_by` | no | who accepted it; the pull request is the real control |
| `at` | no | when |

The **question is not stored**, only its hash — the same reason traces are personal (D-26): a question can
carry a secret. A 16-hex prefix of a short question is guessable, so this is a join key, not a secret store.

An alias may only point at a key that already exists, or at a key that the same `close` batch also writes a
note for. A key with no note is not a route target; it is a typo.

### 3.2 Rule

Normalise (NFKD, strip diacritics, `đ → d`, lower case, punctuation to space), then score every key by how many
of its dot-separated segments appear as **whole tokens** in the question. Take the unique maximum.

- `deploy chạy ở đâu?` → `deploy` matches `deploy.platform` (score 1) → route.
- `retry policy của CI là gì?` → `retry`+`policy` = 2 for `retry.policy`, `ci` = 1 for `ci.pipeline` → route.
- `cache và ci chạy thế nào?` → 1 and 1 → **ambiguous** → `ROUTE-UNCONFIRMED`.

A tie is a refusal, never a coin flip: two plausible keys mean the question is underspecified, and a wrong
route into a key that *does* have a note is the only failure mode that produces a confident wrong answer.

### 3.3 The key set

Every key that appears on a note, **in any state**. A key that exists with no `active` note must produce
`NO-EVIDENCE` (a store gap) rather than `ROUTE-UNCONFIRMED` (a vocabulary gap) — the two have different fixes
and different next actions.

## 4. What tier 0 returns

```json
{
  "answer": "Deploy chạy trên CMC Cloud, không phải Fly.io, vì dữ liệu khách hàng phải nằm trong lãnh thổ VN.",
  "citations": ["note:note_10-deploy", "doc:docs/deploy.md@sha256:74202ccbd66d"],
  "caveats": [],
  "withheld": [],
  "ask": { "tier": 0, "key": "deploy.platform", "routed_by": "rule", "question": "deploy chạy ở đâu?" }
}
```

| Part | Rule |
|---|---|
| `answer` | the **first paragraph** of the note body, verbatim. Lines are right-stripped; nothing else changes |
| `citations` | `note:<id>` first, then the note's `sources` in file order |
| `caveats` | every `warn` and `info` finding on that note, `"<SIGNAL>: <why>"`, in lint order |
| `verdict` | `warn` if any `warn` caveat, else `ok` |
| `withheld` | empty |

A paragraph, not a sentence: choosing *which* sentence answers the question is interpretation, and tier 0 is
not allowed to interpret. A paragraph is a slice. The note author decides what the slice contains.

`findings` is empty in an `ask` envelope ([09](09-json-contract.md) §2); `summary.warn`/`block`/`info` count
**caveats**, and `signals` is `0`. A client that needs the findings runs `lint`.

### 4.1 The note contract tier 0 depends on

**The lead paragraph must answer the question the note exists to answer.** A decision note puts the decision
and its reason in the same paragraph, because "why" is a lookup on a decision and tier 0 must be able to serve
it. `note_10` does this:

> Deploy chạy trên CMC Cloud, không phải Fly.io, **vì** dữ liệu khách hàng phải nằm trong lãnh thổ VN.

The failure mode is worth naming: a badly written note yields an answer that is technically verbatim and
useless. Tier 0 does not hide that — it makes note quality visible, which is the correct place for it. A lint
rule for a thin lead paragraph is possible later (`LEAD-THIN`), but it would need to judge content, and 10 §4
says `check` does not read the body.

### 4.2 Determinism

Same store, same aliases, same question → same `answer`, `citations`, `caveats`, `withheld`, `ask`, byte for
byte. `generated_at` differs and is the only field a comparison may drop. Caveat **order** is part of the
output, not incidental.

## 5. Tier 1: composition (P2, not built)

One model call, and a hard budget. This is where CROW and Zero-Mem are actually used.

**Assembly order** (most abstract first, stop when the budget is full):

1. the note's lead paragraph — the answer skeleton;
2. the rest of the note body;
3. the cited documents, smallest first, only the sections a citation names;
4. **at most N traces**, and only traces on this machine (D-26). A trace is evidence of what was said, not a
   source of truth.

No embeddings. An index that changes retrieval changes the answer, and then two machines with different index
versions disagree. Lexical + explicit citation edges keep the evidence set reproducible.

**What the model may do:** reorder and connect sentences that are already in the note and its cited documents.
**What it may not do:** add a fact, add a citation, drop a caveat, or answer when the gate said tier 2.

Every tier-1 answer carries `COMPOSED` (info) in `caveats`, so the reader can tell a copy from a paraphrase.
The citations are the note's, fixed before generation; the model cannot widen them.

## 6. Tier 2: the five refusals

| Signal | When | What the client says | Next action |
|---|---|---|---|
| `ROUTE-UNCONFIRMED` | no key, or a tie | "I cannot tell which topic this is" | `close` proposes an alias; a human approves |
| `NO-EVIDENCE` | key exists, no `active` note (or empty body) | "no evidence" | `close` distils a note from the traces |
| `CONFLICT` | >1 `active` on the key | "two answers, a human must pick" | `resolve --key <key>` |
| a `block` finding | the note may not be served | the finding's `why` | the finding's `fix` |
| `COMPOSE-NOT-IMPLEMENTED` | tier 1 in P1 | "this needs composition; P1 refuses" | P2 |

`withheld` names every note that was not served and the reason. A refusal with an empty `withheld` is a
refusal about the question (route), not about a note — that distinction is visible in the payload.

## 7. Close and resolve: the two rules `ask` depends on

`ask` is only as good as the state it reads. These are P3/P4, recorded here because they decide what tier 0
can serve.

### 7.1 When a supersession is sufficient

A proposal to supersede note *A* with *B* needs **one** newer piece of evidence that contradicts *A*:

- a trace with the same `subject` and a different value (`NEW-EVIDENCE`);
- a document whose `sha256` changed after `A.valid_from` (`DOC-CHANGED`);
- a commit touching a file `A` cites (`CODE-CHANGED`).

No contradicting evidence → no proposal. "It feels old" is not evidence, and age alone never supersedes:
D-20 already made staleness a content comparison, not a clock.

### 7.2 Who wins a conflict

The tool **recommends**, the human **decides**. The recommendation is a fixed lexicographic order, so two runs
give the same recommendation:

1. `authority`: `code` > `human` > `human-attested` > `chat`;
2. newer `valid_from`;
3. more independent `sources` (distinct paths, not distinct lines);
4. newer `last_verified`.

A tie on all four → **no recommendation** (`CONFLICT-TIE`); the human reads both and chooses. `resolve --keep
<id> --why "<text>"` requires the `why` and writes: loser `state: superseded`, `valid_to: <date>`,
`superseded_by: <winner>`; winner `supersedes: [<loser>]`. Nothing is deleted, and the losing note stays
readable as history.

## 8. Token accounting

Measured from `tools/akai/demo/ask.py` (a real run, not an estimate) against the assumption in
[08](08-direction-zero-mem-jev-mem.md): 40 turns of chat ≈ 2,400 tokens.

| Path | Context | Model calls | Output tokens |
|---|---|---|---|
| tier 0 | **51** | 0 | 0 |
| tier 1 (P2) | ≤ budget | 1 | ≤ budget |
| tier 2 | **0** | 0 | 0 |
| naive chat replay | 2,400 | 1 | unbounded |

≈ **47×** less context on the lookup path, and zero generation — so zero opportunity to hallucinate. The
saving is not from a better prompt; it is from not calling the model.

## 9. Where the ideas come from

| Piece | Donor | Taken | Changed |
|---|---|---|---|
| route | CROW — *route with fallback* | closed-set classifier, recorded decider | fallback is a refusal, never a guess |
| gate | Jev-Mem — *System-1 / System-2* | fast path vs reasoning path | the threshold is counted (notes, findings), not learned |
| assemble | CROW — *notes before answers*; Zero-Mem — *progressive resolution* | answer → note → evidence | hard budget, no embeddings |
| close | CROW — *ingest order*; Jev-Mem — *redundancy / contradiction / obsolescence* | three questions | phase boundary (D-23), not per message |
| decay | Zero-Mem — *raw trace is the source* | keep the trace as evidence | two-stage decay (D-20a) contradicts it on purpose |
| tier 0 / 2 | **nobody** | — | a served claim with no generation is AKAI's own |

## 10. What this file does not decide

- **The composer prompt.** P2. It is a prompt, not a contract; it can change without `akai/2`.
- **The index.** P2. Whether a lexical index is enough, or BM25, or SQLite FTS5 — derived, rebuildable, never
  the source of truth (D-22).
- **`evidence[]` in the envelope** vs. quoting raw traces. Deferred; tier 0 needs neither.
- **`ingest` as a real command.** Traces are written by an adapter today; the shape is frozen in
  [13](13-formats.md) §2, the writer is not.
- **`LEAD-THIN`.** A lint rule for a note whose lead paragraph does not answer its own question. It would judge
  content, which 10 §4 forbids, so it stays a writing convention for now.

## 11. How this file is enforced

- `tools/akai/akai.py ask` implements §2–§4 and §6 exactly; `--text` is a rendering of the same envelope.
- `tools/akai/demo/ask.py` is the executable walkthrough: 20 assertions, all against the real tool.
- `tools/akai/tests/test_contract.py::TestAsk` locks the parts a refactor could break: byte-identical repeats,
  the answer being a substring of the note, the tier of each question shape, ambiguity as a refusal, and
  `TRACE-LOCAL` staying a caveat rather than a block.
- The three new signals are in [09](09-json-contract.md) §6 and [10](10-invariants.md) §2.1; the test that
  compares both tables with `SEVERITY` fails if they drift.
