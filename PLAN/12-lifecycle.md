# 12 Lifecycle: one project, sixteen steps

**Status: walkthrough, 2026-12-02.** Everything below was produced by
[`tools/akai/demo/flow.py`](../tools/akai/demo/flow.py) running against the real
[`akai lint`](../tools/akai/akai.py). Verdicts, signals and `ask` are the tool's; `close` and `resolve` are
sketches in the demo (see §4), and the real commands are exercised by `TestWritePath`.

The point of the file is to answer one question the other documents leave abstract: **when the system is
working, what happens, in what order, and who does it?**

## 1. What runs when

| When | Step | Runs | LLM tokens |
|---|---|---|---|
| every chat turn | ingest | append one JSONL line; a secret found means `quarantined` | **0** |
| a secret is held | `quarantine` | list the holds; `--redact` or `--keep` per trace | **0** |
| plan changes | `close --phase plan` | classify turns, propose or supersede notes | ~1 pass |
| during implementation | **nothing** | code moves; notes are not touched | 0 |
| feature is final | `akai freeze` | record `{feature, sha}` in the store | 0 |
| feature is final | `close --phase do` | ask AOI to mint `code:<sha>#path` for each fact, propose one batch | 0 in the tool; AOI is deterministic |
| when a note is proposed | `resolve` | **human** flips the state | 0 |
| every question | `ask` | route → gate → serve the note, or refuse | **0** at tier 0 and 2; 1 generation at tier 1 |
| every commit / MR | `lint --strict` | CI gate | 0 |
| on a contradiction | gate | refuses, waits for a human | 0 |
| day 30 | `expire` | drop verbatim text of uncited traces | 0 |

The model appears **twice per phase**, not once per turn. That is the token argument, and it is a property of
the schedule, not of a clever prompt.

### 1.1 The rhythm is a phase boundary (D-23)

A day is not a unit of work; a plan and an implementation are. Closing DO while the code still moves would
mint `code:<sha>#path` against a moving target, and the next commit would mark every citing note
`CODE-CHANGED` — a warning on work that is going as intended. So:

```text
PLAN phase     close(plan)   many times, cheap
DO phase       no close      code flows; plan changes still go through close(plan)
FREEZE         akai freeze   one record: {feature, sha}
               close(do)     once; a batch proposal, reviewed as one diff
```

`close(do)` classifies rather than rewrites: a **decision** keeps `authority: human` (config in the repo does
not make a decision a code fact), a **fact** becomes `authority: code` with `verified_by: aoi@<sha>`, and a
**mixed** note is refused with `MIXED-NEEDS-SPLIT` until a human splits it. Trace evidence is appended, never
replaced.

The walkthrough below still runs the **fallback** rhythm — one close per day — so its transcript stays
readable; the freeze rhythm is covered by `TestWritePath` and by the `close(do)` tests. Every verdict in the
walkthrough is still the tool's.

### 1.2 A secret stops the turn, not the day (D-25)

```text
ingest, secret found  ──►  quarantined   text verbatim, secret: ["uri_credentials"]
akai quarantine       ──►  the list      who, when, which kind — never the value
  --redact  ──► live   postgres://«secret:uri_credentials»@db.internal/shop
  --keep    ──► live   text unchanged, secret_review: {by, at, decision: keep}
```

No note may cite a held trace, so the hold blocks service and nothing else. The review happens at the same
close as everything else, which is why the table above has `quarantine` next to `close` and not instead of it.

## 2. The walkthrough

Project: `shop-api`, two files, one commit. Key `deploy.platform` ends up contested, which is the point.

### Step 0 — day zero, empty store

```text
repo shop-api: 2 file, HEAD 046b1fa
.akai/store.json đánh dấu repo này dùng AKAI (D-24)
notes/ rỗng — chưa có note nào, đó là trạng thái hợp lệ
```

A store with no notes is valid. Nothing has to be migrated: documents stay documents (D-20, `10-invariants.md` §0).
From here on, `akai` finds the store by walking up to `.akai/store.json` (D-24); no command passes paths by hand.

### Step 1 — 09:12, a conversation, recorded but not summarised

```text
+ trc_be5e6241  2026-12-01T09:12:00Z  human  subject=deploy.platform  Chốt: deploy lên CMC Cloud...
+ trc_06dd62f8  2026-12-01T09:14:00Z  ai     subject=ci.pipeline      CI hiện chạy GitHub Actions...
+ trc_04868eda  2026-12-01T09:20:00Z  human  subject=retry.policy     Nhớ là retry 3 lần exponential...
→ .akai/traces/2026-12-01.jsonl  (3 dòng)
```

One JSON line per turn, no model, no store-or-discard decision at ingestion (Jev-Mem's rule). `subject` is
the only judgement made here, and it is a cheap one: what topic is this turn about.

### Step 2 — 18:00, `close`

```text
trc_be5e6241  → decision     key=deploy.platform
              → note_2026-12-01_deploy_platform.md   unverified   cites 2
trc_06dd62f8  → explanation  key=ci.pipeline
              → note_2026-12-01_ci_pipeline.md       unverified   cites 1
trc_04868eda  → decision     key=retry.policy
              → note_2026-12-01_retry_policy.md      unverified   cites 2
3 note(s) chờ duyệt; 0 token
```

Notes are born `unverified`. `close` proposes; it never activates.

### Step 3 — `lint` right after

```text
summary: 3 notes · 1 docs · 0 servable · 0 warn · 0 block · 0 info
verdict: OK
```

**Zero blocks, zero servable.** A note that is pending review is not an error; it is simply not evidence yet.
This is the distinction that makes `close` safe to run without a human watching.

### Step 4 — ask before approval

```json
{"verdict": "block", "answer": null,
 "caveats": ["chưa có note active nào cho chủ đề này"]}
```

The gate refuses. It does not fall back to the trace, and it does not fall back to the model's memory.

### Step 5 — approval, the only place state changes

```text
resolve note_2026-12-01_deploy_platform: state=active
resolve note_2026-12-01_retry_policy:    state=active
  note CI (authority=chat) stays unverified: an explanation is not a fact
→ 2 servable
```

One command per note, run by a person. Note what is **not** approved: the CI note came from an AI
explanation, so its authority is `chat`, and `active` with `authority: chat` is `BAD-STATE` (13 §3). It waits
until something verifies it, and until then `ask` will not serve it. This is the whole difference from `remember()`: a note cannot promote
itself.

### Step 6 — the same question, now answerable

```json
{"verdict": "ok",
 "answer": "Chốt: deploy lên CMC Cloud, bỏ Fly.io — dữ liệu phải ở VN; runbook là docs/deploy.md.",
 "caveats": []}
  cite note:note_2026-12-01_deploy_platform
  cite trace:trc_be5e6241
  cite doc:docs/deploy.md@sha256:f805df327c06
```

The retry question cites `code:046b1fa#src/config.py` — a **commit**, not "the current file". A citation that
floats with HEAD cannot be verified later.

### Step 7 — next day, a commit touches two files

```text
WARN note_deploy_platform  [DOC-CHANGED]
     docs/deploy.md changed since the note cited sha256:f805df327c06
WARN note_retry_policy     [CODE-CHANGED]
     verified on 5d96821, HEAD is 56aaf33, and src/config.py changed since

summary: 3 notes · 2 servable · 2 warn · 0 block
```

The CI note stays silent even though HEAD moved: it cites no file that changed. Staleness is **overlap**,
not elapsed time (D-20a). This is also why `CODE-CHANGED` needs `git diff --name-only <sha>..HEAD -- <path>`;
comparing HEAD alone would warn on every commit.

### Step 8 — ask during a warning

```json
{"verdict": "warn",
 "answer": "Chốt: deploy lên CMC Cloud...",
 "caveats": ["DOC-CHANGED: docs/deploy.md changed since the note cited sha256:f805df327c06"]}
```

Still served, with the caveat attached. In CI at the same moment, `--strict` exits `2`. A client may
paraphrase the answer; it may not drop the caveat (`09-json-contract.md`, client obligations).

### Step 9 — re-verify, not "clear the warning"

```text
re-verify note_deploy_platform: re-read docs/deploy.md, new hash 2801cec5e6a4
re-derive note_retry_policy:    AOI re-read src/config.py at 56aaf33
→ verdict: OK
```

The warning goes away because the citation was updated after re-reading the source — not because someone
dismissed it. There is no dismiss.

### Step 10 — someone contradicts the note

```text
+ trc_fe572168  2026-12-03T08:00:00Z  human  subject=deploy.platform
  "Chốt lại: vẫn giữ Fly.io, chưa chuyển sang CMC"

WARN note_deploy_platform  [NEW-EVIDENCE]
     trace:trc_fe572168 (2026-12-03T08:00:00Z) speaks to deploy.platform after this note
```

No new note exists yet, and the system already knows the note is contested. This is what makes the next
`close` cheap: it does not have to search for disagreements.

### Step 11 — `close` proposes a second note, a human approves it → CONFLICT

```text
BLOCK note_deploy_platform (2026-12-01)  [CONFLICT]
      2 active notes on key=deploy.platform
BLOCK note_deploy_platform (2026-12-03)  [CONFLICT]
      2 active notes on key=deploy.platform

summary: 4 notes · 2 servable · 1 warn · 2 block
```

Both notes are blocked, not just the older one. There is no "newest wins", and no silent merge. `key` is the
only reason the tool can see that these two notes are about the same thing.

### Step 12 — ask during a conflict

```json
{"verdict": "block", "answer": null,
 "caveats": ["CONFLICT: 2 active notes on key=deploy.platform"]}
```

### Step 13 — the human decides

```text
resolve note_2026-12-01_deploy_platform:
        state=superseded, superseded_by=note_2026-12-03_deploy_platform
→ verdict OK, 2 servable

ask → {"verdict": "ok", "answer": "Chốt lại: vẫn giữ Fly.io, chưa chuyển sang CMC."}
      cite note:note_2026-12-03_deploy_platform
      cite trace:trc_fe572168
```

The old note is not deleted. It stays queryable as history, with `superseded_by` pointing at the survivor.

### Step 14 — 2026-12-04, a secret arrives

```text
+ trc_f6e1e8c1  2026-12-04T10:02:00Z  human  subject=None  cái này lấy từ dashboard của db: postgres://   [HELD]
```

The turn is written **verbatim** and marked `quarantined` (D-25). Ingestion does not edit what a person said;
it refuses to serve it until a person decides.

```text
BLOCK .akai/traces/2026-12-04.jsonl  [QUARANTINED]
      held for secret review since 2026-12-04 (uri_credentials); not servable
      fix: akai quarantine --redact trc_f6e1e8c1 --write, or --keep trc_f6e1e8c1 --by <you> --write
```

Look at what is printed and what is not: the kind, the date, the id — never the value. A quarantine list that
echoes passwords is a second leak.

```text
akai quarantine --redact trc_f6e1e8c1 --by tqlap --write
  kinds   uri_credentials
  after   cái này lấy từ dashboard của db: postgres://«secret:uri_credentials»@db.internal:5432/shop
  record  secret_review={'by': 'tqlap', 'at': '2026-12-02T06:54:17Z', 'decision': 'redact'}
```

`--keep` is the other branch: the text stays verbatim and `secret_review.decision: keep` puts a name on the
judgement. Either way lint goes quiet because a person decided, not because a tool guessed. The `at` is the
machine's clock, not the scenario's date — an audit that accepts the caller's timestamp is not an audit.

### Step 15 — day 40, an explanation trace expires

```text
expire trc_06dd62f8: chữ gốc bị xoá, stub còn lại, id vẫn còn

BLOCK note_ci_pipeline  [CITATION-GONE]
      trace:trc_06dd62f8 expired on 2027-01-10; verbatim text is gone
```

Decision and preference traces are kept verbatim forever. An explanation is kept only while something cites
it; when it expires, the note that cited it loses its evidence and is blocked. The failure is **loud**:
`CITATION-GONE`, never a quiet answer from memory.

### Step 16 — final state

```text
{'notes': 4, 'docs': 1, 'servable': 2, 'warn': 0, 'block': 1, 'info': 0}
verdict = block
```

Four notes: one superseded, one blocked, two servable.

## 3. What is on disk at the end

```yaml
---
id: note_2026-12-01_retry_policy
key: retry.policy
type: decision
state: active
valid_from: 2026-12-01
valid_to: null
supersedes: []
superseded_by: null
authority: human
sources:
  - trace:trc_04868eda
  - code:56aaf33#src/config.py
confidence: 1.0
last_verified: 2026-12-01
verified_by: manual
---

Nhớ là retry 3 lần exponential, không phải linear.
```

```jsonl
{"id":"trc_be5e6241","ts":"2026-12-01T09:12:00Z","actor":"tqlap","role":"human","subject":"deploy.platform","text":"Chốt: deploy lên CMC Cloud...","text_state":"live"}
{"id":"trc_06dd62f8","ts":"2026-12-01T09:14:00Z","actor":"assistant","role":"ai","subject":"ci.pipeline","text":"«verbatim expired 2027-01-10»","text_state":"expired","expired_at":"2027-01-10"}
```

No database and no service. `grep`, `jq` and `git diff` all work on the store as it is.

## 4. What is real, and what is a stand-in

| Piece | Status |
|---|---|
| files on disk, hashes, commits, trace store | real; the trace store is local, never committed (D-26) |
| `quarantine`, and the redaction in step 14 | real, in `akai.py` |
| every verdict and signal in §2 | real, computed by `akai.py` |
| `ask` in steps 4, 6, 8, 12, 13 | **real** — the command itself, tiers 0 and 2 ([14](14-ask.md)) |
| `close`, `resolve` in the demo | sketches: they also attach doc/code sources, which the real `close --phase plan` leaves to `close --phase do` (AOI) |
| real `close --phase plan`, `resolve --batch/--approve/--keep/--key`, `freeze`, `close --phase do`, `ask --context/--check` | **real**, covered by `TestWritePath` ([14](14-ask.md) §5, §7) |
| `ingest`, `expire` | **not implemented**: P5. The demo appends traces and expires one by hand |

Running the walkthrough required four signals that were already specified in `10-invariants.md`:

| Signal | Why the walkthrough needed it |
|---|---|
| `--traces` flag | there was no way to give the tool the trace store |
| `BROKEN-CITE`, `CITATION-GONE` | a `trace:` citation could not be checked |
| `NEW-EVIDENCE` | a newer trace on the same `subject` had to surface before `close` runs |
| `CODE-CHANGED` (overlap) | the old code warned on any HEAD move and mis-parsed `code:<sha>#<path>` |
| `QUARANTINED`, `UNREDACTED` | a secret must not reach a note, and notes are committed (D-25) |

Both are now implemented and covered by the walkthrough; neither was a behaviour change to the rules.

## 5. Three properties only the timeline shows

1. **State changes in exactly one place.** `resolve`, run by a person. `close` cannot activate, `ask` cannot
   activate, and the model has no path to `active`. This is the whole distance from `remember()`.
2. **"I don't know" is a valid verdict.** Steps 4 and 12 return `block` with `answer: null`, and the client
   contract forbids answering from memory.
3. **Forgetting has an address.** Step 14 deletes no note and no id. It removes the verbatim text and turns
   the loss into `CITATION-GONE`, so a reader knows exactly what is missing and why.

## 6. Reproduce

```bash
python3 tools/akai/demo/flow.py                  # sandbox under a temp dir
python3 tools/akai/demo/flow.py --workdir /tmp/x # or a fixed one
python3 tools/akai/demo/close_do.py              # freeze → close(do) → resolve → ask
```

It writes a throwaway git repo and store, and prints the transcript in §2. The recorded output of
2026-12-02 is in [`tools/akai/demo/transcript.txt`](../tools/akai/demo/transcript.txt); the `close(do)`
walkthrough is in [`tools/akai/demo/transcript-close-do.txt`](../tools/akai/demo/transcript-close-do.txt).

## 7. Cost model, in one line

> Retrieve and verify cost nothing; only **phrasing the answer** costs tokens, and it happens after the
> evidence has already been chosen. A lookup is answered by copying the note, so it costs **0** — measured at
> 51 tokens of context against 2,400 for replaying 40 turns ([14](14-ask.md) §8).
