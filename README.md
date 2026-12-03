# AKAI

**Status: P0–P4 built, P6 skill adapter added, 2026-12-03.** `tools/akai/akai.py` implements the contract `akai/1`: `init`, `lint`,
`status`, `quarantine`, `ask` (tiers 0 and 2, plus the tier-1 seam), `close --phase plan|do`, `resolve` and
`freeze`. Deterministic, stdlib only, no model inside the tool. This repository carries its own store at
`.akai/store.json`.

AKAI is the successor to [akame](../akame): where akame is an agent for one team's DevOps work, AKAI is a
general **governed memory** for a software project. The store and the lint rules are the product; a skill, an
MCP server or a CLI is a disposable adapter. The promise: any LLM in the AKAI role gives the **same citations
and the same caveats**, and refuses in the same cases.

## How AKAI relates to the other projects

| Project | Role | Where |
|---|---|---|
| **AOI** | Answers "what the code does, how to run and verify it" from code alone, with `file:line` evidence. It mints the `code:<sha>#path` citations `close(do)` uses | `../AOI` |
| **AKAI** (this folder) | Keeps the knowledge: notes, decisions, conflicts, lint, the read path, the write path | `../AKAI` |
| **akame** | The old DevOps-only agent for Tazo on CMC Cloud. Stays as it is; a source of lessons and of today's data | `../akame` |

## Files

All planning lives in [PLAN/](PLAN/README.md). Read 04 and 05 to decide what happens next.

| File | What it holds |
|---|---|
| [PLAN/README.md](PLAN/README.md) | Index, rules, glossary |
| [PLAN/01-runtime-design.md](PLAN/01-runtime-design.md) | History: the full design from `new.txt` |
| [PLAN/02-akame-today.md](PLAN/02-akame-today.md) | History: what akame is today, with evidence |
| [PLAN/03-mapping.md](PLAN/03-mapping.md) | History: how akame and the design connected |
| [PLAN/04-decisions.md](PLAN/04-decisions.md) | Decisions D-01…D-27; the live set is D-20…D-27 |
| [PLAN/05-roadmap.md](PLAN/05-roadmap.md) | P0–P7: built, next, and out of scope |
| [PLAN/06-questions.md](PLAN/06-questions.md) | History: the questions, and which decision answered them |
| [PLAN/07-reference-zero-mem.md](PLAN/07-reference-zero-mem.md) | Reading note on the Zero-Mem paper |
| [PLAN/08-direction-zero-mem-jev-mem.md](PLAN/08-direction-zero-mem-jev-mem.md) | The direction: Zero-Mem retrieval, Jev-Mem control |
| [PLAN/09-json-contract.md](PLAN/09-json-contract.md) | Contract `akai/1`: envelope, verdict, exit codes, citations, client duties |
| [PLAN/10-invariants.md](PLAN/10-invariants.md) | The rules `check` enforces: note vs document, signals, state machine |
| [PLAN/11-donors.md](PLAN/11-donors.md) | What AKAI takes from CROW, Jev-Mem and Zero-Mem, and under which licence |
| [PLAN/12-lifecycle.md](PLAN/12-lifecycle.md) | One project, the whole loop, with real output |
| [PLAN/13-formats.md](PLAN/13-formats.md) | The formats, frozen at v1: trace, note, freeze, proposal batch |
| [PLAN/14-ask.md](PLAN/14-ask.md) | The read path: three tiers, the route, tier 1's seam |

## Code and store

| Path | What it is |
|---|---|
| `tools/akai/akai.py` | The tool: `init`, `lint`, `status`, `quarantine`, `ask`, `close`, `resolve`, `freeze`, `version` |
| `.akai/store.json` | This repository's marker: format 1, `notes/`, docs in `PLAN/` |
| `tools/akai/demo/flow.py` | The walkthrough in `PLAN/12`: runs the loop and prints it |
| `tools/akai/demo/ask.py` | The read-path walkthrough in `PLAN/14` |
| `tools/akai/demo/close_do.py` | The freeze → `close(do)` → `resolve` → `ask` walkthrough; calls the real AOI mint |
| `tools/akai/tests/` | Contract tests and one valid example of every artifact |
| `skills/akai/SKILL.md` | The disposable adapter: one command, the render rules, the refusal cases |
| `notes/` | Governed notes — the only files that need frontmatter |

## Using it from an LLM session

The skill is the adapter. Install it where the agent discovers skills, then ask a question:

```bash
mkdir -p .opencode/skills/akai
cp skills/akai/SKILL.md .opencode/skills/akai/SKILL.md
export AKAI_HOME=/path/to/AKAI          # or AKAI_TOOL=/path/to/AKAI/tools/akai/akai.py
```

A fresh session must call the tool before answering. The contract it has to obey:

- `ok` → the `answer` field, then `citations`.
- `block` → "no evidence", the `caveats`, and **no answer from general knowledge**.
- never a citation the tool did not return.

The test that matters is the refusal: ask something the store does not cover (an invented symbol, a
question about a different project) and check that the agent says so instead of answering from priors. A
wrong route that still produces a cited but irrelevant answer is the dangerous failure, so read `answer` and
`citations`, not only `verdict`.

## Notes

- File paths and line numbers in `PLAN/02-akame-today.md` refer to the **akame repository** (`../akame`), not
  to this folder.
- `PLAN/` is a document set, not a note store: it is hashed and cited, and it needs no frontmatter
  (`PLAN/10-invariants.md` §0). Governed notes live in `notes/`.
- `close --phase do` needs AOI at `../AOI/skills/aoi/scripts/aoi_mint.py`, or a path in `--aoi`,
  `AKAI_AOI_MINT`, or the store's `aoi.mint`.
