# AKAI

**Status: planning. Nothing is built yet.**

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

## Notes

- File paths and line numbers in `PLAN/02-akame-today.md` refer to the **akame repository** (`../akame`), not
  to this folder.
- The plan was written before AOI was split out, so some phases of `05-roadmap.md` (parsers, document
  ingestion, wiki structure) are expected to move to AOI. See `PLAN/06-questions.md` section 1 for which files
  are outdated.
- Nothing here is committed to a repository yet.
