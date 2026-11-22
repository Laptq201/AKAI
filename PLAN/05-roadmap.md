# Roadmap

The design's nine phases ([01-runtime-design.md §24](01-runtime-design.md#24-v1-implementation-order)),
reordered for akame and with a migration step. Each phase lists what it depends on in
[04-decisions.md](04-decisions.md), what it delivers, and how we know it is done. A phase starts only when
its decisions are marked decided.

**Change from the design's order:** the conflict engine moves from phase 6 to phase 2. It needs only the
schema, and it fixes akame's problem 2 at once.

| Phase | Name | Needs | Fixes akame problem |
|---|---|---|---|
| 0 | Decide | none | none |
| 1 | Schema, storage, validator, migration | D-01, D-02, D-03, D-06, D-15, D-18 | 4 |
| 2 | Conflict engine and decision queue | D-04 | 2, 1 |
| 3 | Git observer and staleness | D-05, D-11 | 3 |
| 4 | Parsers for code | D-08, D-14, D-17 | 3, 4 |
| 5 | Semantic ingestion of documents | D-09, D-13, D-14 | 3 |
| 6 | WorkItem resolver and Goals | D-07, D-10 | new capability |
| 7 | Lint, clean queue, retirement | D-16 | 1, 4 |
| 8 | Resolution levels and query | D-14 | 3 |
| 9 | Agent interface (MCP) | none | new capability |
| 10 | Model routing | D-13 | cost |

---

## Phase 0: Decide

- Deliver: every decision phase 1 needs is marked decided in `04-decisions.md`.
- Done when: D-01, D-02, D-03, D-06, D-15 and D-18 have a status other than open.

## Phase 1: Schema, storage, validator, migration

- Deliver: `schema/node-types.yaml`, `schema/relations.yaml`, `schema/invariants.md`; `entities.tsv`,
  `relations.tsv`, `provenance.tsv`; a validator script; a one-time migration of akame's 46 entities, 59 edges
  and 156 facts; tests.
- Done when:
  - every current row is migrated, and row counts match (nothing lost);
  - the validator rejects an unknown node type, an unknown relation, a dangling endpoint and a fact without
    provenance;
  - the validator runs in the MR pipeline;
  - the current digest can still be produced from the new files.

## Phase 2: Conflict engine and decision queue

- Deliver: `conflicts.tsv` and `decisions.jsonl`; detection over facts **and** relations; `docs/conflicts.md`
  and the digest section generated from the records; a list of open conflicts with age shown at session start.
- Done when:
  - there is one list of open conflicts (today's 11 vs 10 drift can't happen);
  - a decision keeps the old values as history (no more folding into free text);
  - the `edge:cloudflare routes_to edge:nginx` vs `edge.phase1` case is reported.

## Phase 3: Git observer and staleness

- Deliver: a checkpoint per source repo (last processed commit); the delta read from `git diff`, not commit
  subjects; changed files mapped to CodeEntities (`MODIFIES`); facts whose evidence file changed marked
  "needs re-check"; a staleness line in the digest; `observed` evidence for live reads (D-11).
- Done when:
  - a commit titled "minor" that edits a file behind a fact flags that fact;
  - the digest says how many commits behind it is.

## Phase 4: Parsers for code

- Deliver: Terraform (resources, modules, variables), k8s and Kustomize manifests, Ansible roles, CI jobs;
  then the first application repo and language (D-08). Incremental: changed files only.
- Done when:
  - the `R` facts a parser can derive are re-derived, and mismatches with the copied values become conflicts;
  - running twice on the same commit produces the same output.

## Phase 5: Semantic ingestion of documents

- Deliver: HANDOFF, Architecture v1.0 and the checklist ingested as proposed operations with `explicit`
  origin and page pointers; wiki pages from `docs/` (D-09).
- Done when: every H/A/C fact has a pointer into its document; inferred proposals are listed apart from
  accepted facts.

## Phase 6: WorkItem resolver and Goals

- Deliver: Goals written by the user; WorkItems from GitLab MRs and issues; links Goal ↔ WorkItem ↔ decision ↔
  MR ↔ Component ↔ CodeEntity.
- Done when: the design's V1 loop (§31) works for one Tazo component, e.g. "what is `svc:media`, why does it
  exist, where is it implemented, what is its status?", answered with evidence.

## Phase 7: Lint, clean queue, retirement

- Deliver: `LINT_PROJECT` for orphans, stale state, broken relations, duplicates, unsupported inference and
  missing provenance; a clean queue; retirement to an archive (D-16); totals per type.
- Done when: the first run reports the 7 current orphans, and each is retired or linked by a human.

## Phase 8: Resolution levels and query

- Deliver: L0–L2 cached per node and invalidated when evidence changes; L3 built from provenance; L4 points
  to the source; a rule for the agent on when to go to L3 and L4; context packages for queries.
- Done when: an answer about a fact with `R` or `inferred` origin always comes from L3/L4, and the answer
  cites it.

## Phase 9: Agent interface

- Deliver: tools for `recall`, `search`, `read_entity`, `get_subgraph`, `explain`, `get_conflicts`,
  `resolve_conflict`, `lint`, as an MCP server or scripts. Mutating tools only propose (D-06).
- Done when: the harness uses them instead of reading TSV files with grep.

## Phase 10: Model routing

- Deliver: a benchmark of worker tasks on real Tazo examples; the smallest model with acceptable reliability
  per task.
- Done when: there is measured accuracy per task. Optional for V1.

---

## What stays as it is

- The harness: guard hooks, skills, sub-agents, the MR flow, read-only rules on live systems.
- The self-improve loop (D-12).
- `incident/` and runbooks, until phase 6 or 7 links them as nodes.
