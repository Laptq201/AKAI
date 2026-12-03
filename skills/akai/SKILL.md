---
name: akai
description: "Answer project-knowledge questions from a governed memory store (.akai/store.json + notes/): facts, decisions, why, status. The tool either serves a cited note or refuses; never answer from general knowledge. Code-structure and usage questions belong to AOI, not AKAI."
---

# /akai

AKAI is a **governed memory**. The store and the lint rules are the product; this skill is a disposable
adapter over one contract (`akai/1`). It adds no rule, no state and no field.

**Ground-truth rule:** a note is evidence only when it is `active` and carries a citation. If the tool
refuses, there is no evidence — say so and stop. Do not answer from priors, and do not read `notes/` or
source files to reconstruct an answer.

## Boundaries

| Question | Owner |
|---|---|
| Facts, decisions, why, status, conventions | **AKAI** (this skill) |
| What the code does / where a symbol is used / how to run or test | **AOI** — say so and stop |
| PDFs, images, video, external docs | Out of scope |

## Resolve the tool first, every session

Do not assume a path. Take the first that exists:

1. `$AKAI_TOOL` — full path to `akai.py`.
2. `$AKAI_HOME/tools/akai/akai.py`.
3. `akai` on `PATH`.

If none exists, say AKAI is not installed and stop. Never guess an answer instead.

## Read path

```bash
akai ask "<the question>" --root .
```

The command prints one JSON object. Render it exactly:

| `verdict` | What you do |
|---|---|
| `ok` | reply with the `answer` field, then list `citations` |
| `warn` | same, then state **every** `caveats` entry |
| `block` | say the store has no answer, show the `caveats`, list `withheld`, and stop |
| `error` | report `error.code` and `error.message`; never answer from memory |

Rules:

- Never invent a citation. Only `citations` from the tool may be shown.
- Never widen an answer: if the note does not answer the question, that is a `block`, not a paraphrase.
- `ROUTE-UNCONFIRMED` and `NO-EVIDENCE` are different: the first is a vocabulary gap (an alias or a new
  note), the second is a store gap (a note exists but is not servable). Show `next_actions` as the fix.
- "Why" on a `decision` note is a tier-0 lookup. "Why" on a `fact`, and "which should we choose", is tier 1:
  use `--context`, let the model compose, then `--check` its answer before showing it.

## Write path (human-gated)

The tool never writes `notes/` on its own. An LLM proposes; a human resolves.

```bash
akai close --phase plan                 # traces -> one batch in .akai/proposed/
akai freeze --feature <name>            # pin {feature, sha}
akai close --phase do --feature <name>  # mint code:<sha>#path through AOI
akai resolve --batch <dir>              # the human step: apply all-or-nothing
akai resolve --approve <note_id>        # activate a note that has a source
akai resolve --keep <trace_id> --why "..."   # keep a quarantined trace, on the record
```

Never run `resolve` on a human's behalf unless they asked for that exact batch. A `decision` note is left
alone by `close(do)`; a mixed claim is `MIXED-NEEDS-SPLIT` until a human splits it.

## Failure modes to refuse

- A question that matches no key: `block` (`ROUTE-UNCONFIRMED`).
- A key with no `active` note: `block` (`NO-EVIDENCE`).
- Two `active` notes on one key: `block` (`CONFLICT`); a human picks the survivor.
- A note whose only authority is `chat`: never active.
- A frozen `sha` that does not resolve: `BAD-SHA`, never a fallback to `HEAD`.
