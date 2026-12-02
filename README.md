# AKAI

**Status: planning, with a P0 tool.** `tools/akai/akai.py` implements `lint`, `status` and `quarantine` for
contract `akai/1` (deterministic, stdlib only, no model). `close`, `ask` and `resolve` are specified, not
implemented.
This repository carries its own store at `.akai/store.json`.

AKAI is the successor to [akame](../akame): where akame is an agent for one team's DevOps work, AKAI is a
general **project knowledge runtime**. It keeps the knowledge about a software project accurate over time:
evidence, a graph, a wiki, progressive reading, constrained LLM operations, and conflicts decided by humans.
A developer refreshes it with `akai recap <project> [date]`.

## How AKAI relates to the other projects

| Project | Role | Where |
|---|---|---|
| **AOI** | Builds the initial knowledge map of a repository. Comes first; its output is AKAI's baseline | `../AOI` |
| **AKAI** (this folder) | Maintains that knowledge: `recap`, conflicts, decisions, lint, retirement, many projects | `../AKAI` |
| **akame** | The old DevOps-only agent for Tazo on CMC Cloud. Stays as it is; a source of lessons and of today's data | `../akame` |

## Files

All planning lives in [PLAN/](PLAN/README.md). Read in this order:

| File | What it holds |
|---|---|
| [PLAN/README.md](PLAN/README.md) | Index, rules, glossary |
| [PLAN/01-runtime-design.md](PLAN/01-runtime-design.md) | The full design, from `PLAN/new.txt`, in English |
| [PLAN/02-akame-today.md](PLAN/02-akame-today.md) | What akame is today, with evidence and four problems |
| [PLAN/03-mapping.md](PLAN/03-mapping.md) | How akame and the runtime connect |
| [PLAN/04-decisions.md](PLAN/04-decisions.md) | Open decisions with options |
| [PLAN/05-roadmap.md](PLAN/05-roadmap.md) | Phases |
| [PLAN/06-questions.md](PLAN/06-questions.md) | Every open question, for you to answer |
| [PLAN/07-reference-zero-mem.md](PLAN/07-reference-zero-mem.md) | Reading note on the Zero-Mem paper |
| [PLAN/08-direction-zero-mem-jev-mem.md](PLAN/08-direction-zero-mem-jev-mem.md) | The direction: Zero-Mem retrieval, Jev-Mem control, a state layer |
| [PLAN/09-json-contract.md](PLAN/09-json-contract.md) | Contract `akai/1`: envelope, verdict, exit codes, citations, client duties |
| [PLAN/10-invariants.md](PLAN/10-invariants.md) | The rules `check` enforces: note vs document, 19 signals, state machine |
| [PLAN/11-donors.md](PLAN/11-donors.md) | What AKAI takes from CROW, Jev-Mem and Zero-Mem, and under which licence |
| [PLAN/12-lifecycle.md](PLAN/12-lifecycle.md) | One project, fifteen steps: the whole loop, with real output |
| [PLAN/13-formats.md](PLAN/13-formats.md) | The formats, frozen at v1: trace, note, freeze, proposal batch |

## Code and store

| Path | What it is |
|---|---|
| `tools/akai/akai.py` | The tool: `lint`, `status`, `quarantine`, `version`; stdlib only, one JSON object per call |
| `.akai/store.json` | This repository's marker: format 1, `notes/`, docs in `PLAN/` |
| `tools/akai/demo/flow.py` | The walkthrough in `PLAN/12`: runs the full loop and prints it |
| `tools/akai/tests/` | Contract tests and one valid example of every artifact |
| `notes/` | Governed notes — the only files that need frontmatter |

## Notes

- File paths and line numbers in `PLAN/02-akame-today.md` refer to the **akame repository** (`../akame`), not
  to this folder.
- The plan was written before AOI was split out, so some phases of `05-roadmap.md` (parsers, document
  ingestion, wiki structure) are expected to move to AOI. See `PLAN/06-questions.md` section 1 for which files
  are outdated.
- `PLAN/` is a document set, not a note store: it is hashed and cited, and it needs no frontmatter
  (`PLAN/10-invariants.md` §0). Governed notes live in `notes/`.
