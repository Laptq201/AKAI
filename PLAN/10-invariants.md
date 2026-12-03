# 10 Invariants: the rules `check` enforces

**Status: decided by the user, 2026-12-02.** This file is the logic; `tools/akai/akai.py` is only its
implementation. A behaviour change starts here, never in the code.

## 0. What is a note, and what is not

| Path | Is | Governance |
|---|---|---|
| `notes/` | a **governed note** — a claim about the project that may be served as truth | frontmatter **required**; state machine applies |
| `PLAN/`, `docs/`, `paper/`, any other `*.md` | a **document** — a source, read by people, cited by notes | hashed (`sha256`); **no** frontmatter required; never served directly |
| `traces/*.jsonl` | an **event** — what was said or observed, verbatim | append-only; never rewritten |

A document is evidence. A note is a claim built from evidence. Only a note can be `active`.

## 1. The six questions, settled

| # | Question | Decision | Consequence in the tool |
|---|---|---|---|
| 1 | Is `PLAN/*.md` a note or a document? | **document** | passed as `--docs`, hashed, zero findings |
| 2 | Where is frontmatter required? | **only in `notes/`** | a file without it in `--docs` is not an error |
| 3 | Who sets `key`? | **classifier first, `inbox` when unsure** | unknown key or low confidence → `inbox/`, never a guessed note |
| 4 | A decision that lives only in someone's head? | **an attestation trace is required** | no `sources: [human:name]`; the act of writing it down is the source |
| 5 | Who marks a note superseded? | **the tool proposes, a human confirms** | `supersede` is proposed with evidence; the state changes only on `resolve` |
| 6 | Does `check` inspect documents and traces too? | **yes, as warnings** | `UNROUTED`, `DOC-CHANGED`, `CODE-CHANGED` warn; they never block |

The one rule behind all six: **nothing may be served as truth without a verifiable source.**

## 2. Invariants

Severity is fixed. `block` = the note may not be served. `warn` = served with a caveat. `info` = reported, does
not change the verdict.

| Signal | Sev | Fires when | Who fixes | Auto? |
|---|---|---|---|---|
| `NO-FRONTMATTER` | block | a file under `notes/` has no frontmatter | human | no |
| `BAD-FORMAT` | block | a note or trace line breaks `13-formats.md` v1 (field, enum, grammar) | human | no |
| `KEY-MISSING` | block | an `active` note has no `key` | human | no |
| `UNVERIFIED` | block | an `active` note has no source, or only a `human:` source | human | no |
| `BAD-STATE` | block | unknown `state`, `active` with `valid_to`, or `active` whose only authority is `chat` | human | no |
| `CONFLICT` | block | two or more `active` notes share a `key` | human decides the survivor | propose only |
| `BROKEN-CITE` | block | a citation does not resolve | human, or the ingest that broke it | no |
| `DOC-MISSING` | block | a cited document no longer exists | human | no |
| `CITATION-GONE` | block | a cited trace expired; its text is gone | human re-verifies | no |
| `QUARANTINED` | block | a trace is held for secret review, or a note cites one | human reviews | no |
| `TRACE-LOCAL` | info | the cited trace is not in this machine's store | none | yes |
| `UNREDACTED` | block | a live trace matches a secret pattern with no `keep` on record | human reviews | no |
| `DOC-CHANGED` | warn | the document's `sha256` differs from the cited one | human re-reads, then re-derives | propose only |
| `CODE-CHANGED` | warn | `HEAD` differs from `verified_by` and a cited file changed | re-derive with AOI | yes, via AOI |
| `NEW-EVIDENCE` | warn | a newer trace on the same `subject` | review, then supersede or confirm | propose only |
| `UNROUTED` | warn | a trace or document matched no note (`inbox/`) | human files it | no |
| `DANGLING` | warn | `superseded_by` / `supersedes` points to nothing | human | no |
| `UNTRACKED-VENDOR` | warn | a file under `vendor/` has no line in `PROVENANCE.md` | human | no |
| `ATTESTED` | info | `authority: human-attested` — the note rests on a later recollection | none; it is a caveat, always shown | n/a |
| `UNCLASSIFIED` | info | two documents are byte-identical | none | no |

### 2.1 Signals raised by the read and write paths

Not `check` rules: they describe a question that gets no answer ([14](14-ask.md) §2), a composed answer that
failed validation, or a batch that cannot be applied. They follow the same severity rule, and a `block` here
is a refusal, not a tool failure (exit 2, not 3).

| Signal | Sev | Fires when | Who fixes | Auto? |
|---|---|---|---|---|
| `ROUTE-UNCONFIRMED` | block | no key matches the question, or two keys match equally | human approves an alias, or renames a key | propose only |
| `NO-EVIDENCE` | block | the routed key has no `active` note, or the note has no body | `close` distils one from the traces | propose only |
| `COMPOSE-NOT-IMPLEMENTED` | block | the note is servable but the question needs a composed answer, and no `--context`/`--check` pair was given | nobody; the caller runs the tier-1 seam | n/a |
| `COMPOSE-INVALID` | block | a model's answer cites outside the note, invents a number, or is empty/oversized | the caller retries with the same context | no |
| `COMPOSED` | info | the answer came from a model over a note; the citations are still the note's | none; it is a caveat, always shown | n/a |
| `BATCH-INVALID` | block | `resolve --batch` refused: a proposed note is malformed, escapes the batch, or would half-apply | human fixes the batch | no |
| `RECOMMEND` | info | `resolve --key` picked a winner by authority, date, sources, verification | none; the human still runs `--keep` | yes |
| `DECIDED` | info | `resolve --keep` applied a human decision | none; it is the record of the decision | n/a |
| `CODE-UNMATCHED` | info | `close --phase do` found no unique code file for a fact note's claim | improve the claim, or cite a doc instead | no |
| `MIXED-NEEDS-SPLIT` | warn | a fact note also states a decision, so `close(do)` will not give it `authority: code` | split it at `close --phase plan` | no |

## 3. State machine

```
unverified ──verify──► active ──supersede──► superseded ──retire──► archived
     ▲                    │                                        │
     └────── re-derive ───┘                                        │
                                                                  ▼
                                          deleted  (human only, never automatic)
```

A claim whose only source is a conversation (`authority: chat`) cannot be `active` (`BAD-STATE`). It stays
`unverified`; v1 has no `believed` state to serve it with a caveat ([13](13-formats.md) §9).

Rules:

- `active` requires **all four**: `key`, `sources` (or an attestation trace), `valid_from`, `authority`.
- A transition is **committed by a human**. The tool may propose one with evidence; it never applies it.
- `superseded` requires `superseded_by`, and the target must exist (`DANGLING` otherwise).
- `deleted` is never automatic, and its trace stays.

## 4. What `check` deliberately does not do

- It does not read the body to judge whether a claim is true. It checks that the claim is **supported**.
- It does not decide which of two conflicting notes is right. It only proves they conflict.
- It does not call a model. Every signal above is computed from files, hashes and git.
- It does not rewrite or fix. `propose` produces a diff for a human; `resolve` applies it.

## 5. Migration of the current corpus

Today the corpus is all documents: `PLAN/` has 10 files, `paper/` has 528. That is now a valid state —
documents, not notes. The governed store starts empty (`notes/` does not exist yet), and grows from `close`.

The first note is `notes/note_01-interchange-format.md`, which cites `PLAN/09-json-contract.md` by hash. It is
the worked example of every field.

## 6. How a rule changes

1. Change this file, with the reason and the date.
2. If it adds or renames a signal, change `09-json-contract.md` too (see the additive-signal rule).
3. Only then change the code.
4. A test asserts that every signal in the contract appears here, with the same severity.
