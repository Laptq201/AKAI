# Project Knowledge Runtime: design

**Status: history, 2026-12-03.** This is the akame-era design, kept as the source of the questions. AKAI
became a smaller thing: a governed memory (store + JSON contract + lint). Read
[04-decisions.md](04-decisions.md) and [05-roadmap.md](05-roadmap.md) for what is actually built.

> A living knowledge layer for a software project:
> evidence → graph → semantic wiki → progressive resolution → constrained LLM operations → human-governed conflict resolution.

Source: `new.txt` in this folder (moved here from the akame root). This file is its full content in English with
clean Markdown. Content is unchanged; editorial notes are marked **Note** and say what was fixed or is missing.
How it relates to akame: [02-akame-today.md](02-akame-today.md) and [03-mapping.md](03-mapping.md).

## Contents

- [Goal](#goal)
- Part A, the model: [1 Mental model](#1-mental-model) · [2 Project node](#2-project-node) · [3 Ontology](#3-ontology-v1) · [4 Relations](#4-relation-vocabulary) · [5 End-to-end example](#5-end-to-end-example)
- Part B, the layers: [6 Three layers](#6-three-knowledge-layers) · [7 Provenance](#7-provenance)
- Part C, the pipeline: [8 Update pipeline](#8-update-pipeline-incremental-never-a-full-rebuild) · [9 LLM as operator](#9-the-llm-is-an-operator-not-the-owner-of-the-database) · [10 Invariants](#10-llm-invariants)
- Part D, conflict and governance: [11 Conflict](#11-conflict-is-a-first-class-state) · [12 Human resolution](#12-human-resolution-workflow) · [13 Lint](#13-project-lint-and-cleanup)
- Part E, querying: [14 Query pipeline](#14-query-pipeline) · [27 Progressive resolution](#27-progressive-disclosure-knowledge-resolution)
- Part F, inspirations: [15 Graphify](#15-role-of-graphify-style-logic) · [16 CROW](#16-role-of-crow-style-logic) · [17 Karpathy wiki](#17-role-of-a-karpathy-style-llm-wiki) · [18 Graph DB](#18-role-of-the-graph-layer-neo4j-style-thinking) · [30 Boundaries](#30-technology-inspirations-and-exact-responsibility-boundaries)
- Part G, architecture and build: [19 Full architecture](#19-full-architecture) · [20 Operations](#20-runtime-operations) · [21 Model routing](#21-model-routing) · [22 Storage](#22-storage-layout-v1) · [23 Schema rules](#23-schema-rules) · [24 Implementation order](#24-v1-implementation-order) · [25 Success criteria](#25-success-criteria) · [26 Core principle](#26-core-principle) · [28 Unified runtime](#28-unified-knowledge-runtime) · [29 Refined architecture](#29-refined-end-to-end-architecture) · [31 Clean V1](#31-clean-v1-principle) · [32 Final principles](#32-final-design-principles)

**Note:** section numbers follow `new.txt`. Sections 27–32 were added after 26 in the source, so they are
listed by topic above but kept in source order below.

---

## Goal

Build a project knowledge system in which the LLM acts as a **knowledge operator**, not as the place
that owns all knowledge.

The system continuously observes Git, Jira, documents and developer decisions, and turns them into a
**Project Knowledge Graph** plus a **human-readable Wiki**, with clear provenance.

Core principles:

| Concept | Role |
|---|---|
| Project | SCOPE |
| Goal | WHY |
| WorkItem / Feature | WHAT |
| RFC / ADR | HOW WE DECIDED |
| PR / Commit / Code | HOW IT ACTUALLY EXISTS |
| Conflict | Where trusted sources disagree |
| Human decision | Final authority when ambiguity affects project truth |

---

## 1. Mental model

Knowledge is not designed as a single hierarchy. There are two parts, and they meet at the WorkItem.

### Intent graph

```text
PROJECT
   |
   | PURSUES
   v
 GOAL
   |
   | DELIVERED_BY / CONTRIBUTED_TO_BY
   v
WORK ITEM
   |
   +-- Feature
   +-- Bug
```

**Note (deliberate change from `new.txt`):** the source also lists TechDebt, Refactor and Migration here, and
Experiment and Maintenance in §3. They are dropped: only Feature and Bug are kept (user, 2026-11-21).
See D-19.

It answers: *why does this exist, and what do we want to achieve?*

### Implementation graph

```text
WorkItem
   |
   +-- SPECIFIED_BY -----> RFC
   |
   +-- DECIDED_BY -------> ADR
   |
   +-- TRACKED_BY -------> Jira
   |
   +-- IMPLEMENTED_BY ---> Branch / PR
                              |
                           Commit
                              |
                           MODIFIES
                              |
                           CodeEntity
                              |
                     Class / Function / API
```

It answers: *how was that intent actually implemented?*

The **WorkItem is the bridge** between WHY and implementation.

---

## 2. Project node

The Project is the root of **scope**. It is not a mandatory parent of every node.

```text
Project: Payment Platform
          |
          +-- PURSUES --> Reduce payment failures
          |
          +-- OWNS -----> Payment Component
          |
          +-- RELEASES --> Release 2026.11
```

The project page is an overview map, not a giant document holding all knowledge:

```markdown
---
type: project
id: payment-platform
status: active
---
# Payment Platform
## Objective
Provide reliable payment processing.
## Current Goals
- [[reduce-payment-failures]]
- [[reduce-payment-latency]]
## Components
- [[payment-service]]
- [[payment-gateway]]
## Active Work
- [[payment-retry]]
- [[gateway-failover]]
## Releases
- [[release-2026.11]]
```

**Note:** `OWNS` and `RELEASES` and a Release node appear here but not in the ontology (§3) or the relation
vocabulary (§4). See [04-decisions.md](04-decisions.md), D-03.

---

## 3. Ontology V1

Keep the ontology small and stable at first.

### Node types

1. Project
2. Goal
3. WorkItem, with subtypes Feature and Bug (the source also lists TechDebt, Refactor, Migration, Experiment,
   Maintenance; dropped, see D-19)
4. Component
5. RFC
6. ADR
7. Branch
8. PR
9. Commit
10. CodeEntity
11. Conflict

CodeEntity subtypes: File, Class, Function, Method, API, DB table, Config.

The LLM may not create new node types at will. A new concept must map onto the ontology or be marked
**unresolved**.

---

## 4. Relation vocabulary

A closed vocabulary in V1:

```text
Project    --PURSUES---------> Goal
WorkItem   --CONTRIBUTES_TO--> Goal
WorkItem   --DECOMPOSED_INTO-> WorkItem
WorkItem   --AFFECTS---------> Component
WorkItem   --SPECIFIED_BY----> RFC
WorkItem   --DECIDED_BY------> ADR
WorkItem   --TRACKED_BY------> Jira / external issue
WorkItem   --IMPLEMENTED_BY--> Branch / PR
Branch     --CONTAINS--------> Commit
PR         --CONTAINS--------> Commit
Commit     --MODIFIES--------> CodeEntity
CodeEntity --PART_OF---------> Component
CodeEntity --CALLS-----------> CodeEntity
?          --DEPENDS_ON------> ?
```

**Note:** the source leaves both ends of `DEPENDS_ON` blank. Other relations used elsewhere in the source are
also missing here: `OWNS`, `RELEASES` (§2), `RESULTED_IN`, `IMPLEMENTS`, `MODIFIED_BY` (§5), `IMPORTS` (§24).
See D-03.

The graph is not forced into a tree. A Feature can contribute to several Goals; a PR can handle Feature A,
Bug B and changes to Component C at once (the source says "a refactor of Component C").

---

## 5. End-to-end example

```text
                         Payment Retry
                              |
        +---------------------+--------------------+
        |                     |                    |
   CONTRIBUTES_TO        SPECIFIED_BY       IMPLEMENTED_BY
        |                     |                    |
        v                     v                    v
Reliability Goal           RFC-013        feature/payment-retry
                              |                    |
                         RESULTED_IN            PR-381
                              |                    |
                              v                 Commit-a82f
                           ADR-021                 |
                                                   | MODIFIES
                                      +------------+------------+
                                      v                         v
                              PaymentService              RetryPolicy
                                      \                         /
                                       \------ PART_OF --------/
                                                |
                                                v
                                       Payment Component
```

This allows traversal in both directions.

### From code up to intent

```text
RetryPolicy.execute()
        ^
    MODIFIED_BY
        |
   Commit-a82f
        ^
      PR-381
        ^
   IMPLEMENTS
        |
   Payment Retry
        |
   +----+----------------+
   v                     v
RFC-013                ADR-021
```

Answers: *what is this method for, and why is it implemented this way?*

### From a decision down to code

```text
ADR-021
   -> Payment Retry
       -> PR-381
           -> Commit-a82f
               -> RetryPolicy
                   -> execute()
```

Answers: *if this ADR changes, which code is likely affected?*

---

## 6. Three knowledge layers

### A. Evidence layer: ground truth

The real sources:

- **Git:** branch, diff, commit, PR
- **Jira** or another issue tracker
- **Documents:** RFC, ADR, design docs
- **Meetings:** transcripts, decisions
- **Human decisions**

The LLM is not a source of truth.

### B. Structural memory: the graph

The graph holds facts and relationships:

```text
Feature -> PR
Commit -> CodeEntity
Feature -> RFC
Feature -> Goal
CodeEntity -> Component
```

Storage can start very simple:

```text
graph/
  entities.tsv
  relations.tsv
  provenance.tsv
```

Example `relations.tsv`:

```text
source          relation          target
payment-retry   SPECIFIED_BY      RFC-013
payment-retry   DECIDED_BY        ADR-021
payment-retry   IMPLEMENTED_BY    PR-381
PR-381          CONTAINS          commit-a82f
commit-a82f     MODIFIES          PaymentService
PaymentService  CALLS             RetryPolicy
```

### C. Semantic memory: the Markdown wiki

```text
wiki/
  projects/
  goals/
  work-items/
  components/
  rfc/
  adr/
  releases/
```

Markdown holds meaning that both humans and LLMs read well. Example feature page:

```markdown
# Payment Retry
## Purpose
Retry transient payment failures.
## Current Status
Implementation.
## Implementation
PaymentService delegates retry handling to RetryPolicy.
## Remaining Work
- Integration tests
- Timeout edge cases
## Decisions
Exponential backoff was selected in [[ADR-021]].
## Evidence
- [[RFC-013]]
- [[PR-381]]
- commit:a82f
```

---

## 7. Provenance

Every important relationship or fact must record where it came from.

```text
source          relation       target          evidence        origin
payment-retry   DECIDED_BY     ADR-021         ADR-021.md      explicit
commit-a82f     MODIFIES       PaymentService  git:a82f        deterministic
PaymentService  CALLS          RetryPolicy     AST             deterministic
payment-retry   AFFECTS        Payment         RFC-013         inferred
```

Distinguish at least:

| Origin | Meaning |
|---|---|
| DETERMINISTIC | A parser, AST or Git establishes it directly |
| EXPLICIT | A document or a human states it |
| INFERRED | A model inferred the relationship |
| SYNTHESIZED | Knowledge combined from several pieces of evidence |

This tells the agent the confidence and authority of each piece of knowledge.

---

## 8. Update pipeline: incremental, never a full rebuild

When a developer commits:

```text
Git event
   |
   v
Detect delta
   |
   +--> git diff / metadata
   |
   +--> deterministic code parser
   |
   v
Changed nodes + edges
   |
   v
Resolve WorkItem / Feature
   |
   v
Retrieve relevant subgraph
   |
   v
Small semantic worker
   |
   v
PROPOSE operations
   |
   v
Schema validator
   |
   +--> valid ----> apply
   |
   +--> conflict -> Conflict state
   |
   +--> invalid --> reject
   |
   v
Patch Wiki
```

Don't block the developer while semantic processing runs. Graph and code facts can update early; the
semantic wiki is eventually consistent a few seconds later.

---

## 9. The LLM is an operator, not the owner of the database

The LLM may not edit the graph freely. It only emits operations from a contract:

```text
CREATE_NODE
UPDATE_NODE
ADD_RELATION
REMOVE_RELATION
CREATE_CONFLICT
RESOLVE_CONFLICT
NO_CHANGE
```

Example:

```json
{
  "operation": "ADD_RELATION",
  "source": "payment-retry",
  "relation": "IMPLEMENTED_BY",
  "target": "PR-381",
  "evidence": "github:PR-381",
  "confidence": 0.98
}
```

The graph engine and schema validator decide whether an operation is valid to commit.

---

## 10. LLM invariants

The system contract for every knowledge worker:

```text
Project        = SCOPE
Goal           = WHY
WorkItem       = WHAT
RFC/ADR        = HOW DECIDED
PR/Commit/Code = HOW IT ACTUALLY EXISTS
```

Every worker must:

1. Preserve provenance.
2. Not invent an entity when evidence is insufficient.
3. Use only allowed node types.
4. Use only allowed relations.
5. Not silently resolve conflicting evidence.
6. Emit a Conflict when reliable sources disagree.
7. Ask a human only when the ambiguity affects project truth.
8. Produce proposed operations, never mutate directly.
9. Keep the semantic distinction between intent, decisions and actual implementation.
10. Return `NO_CHANGE` or *unresolved* instead of guessing when evidence is insufficient.

---

## 11. Conflict is a first-class state

The RFC says:

```text
max_retry = 3
```

The current code says:

```text
MAX_RETRY = 5
```

The LLM may not choose. It creates:

```yaml
Conflict:
  id: conflict-0192
  subject: payment-retry.max_retry
  values:
    - value: 3
      source: RFC-013
      authority: design
    - value: 5
      source: RetryPolicy.py
      authority: implementation
  status: unresolved
```

A conflict is not necessarily a bug. It can mean:

- the code is wrong;
- the document is outdated;
- an intentional temporary deviation;
- neither source is right.

---

## 12. Human resolution workflow

The agent asks the developer:

```text
Conflict detected: Payment Retry
RFC-013 specifies maximum 3 attempts.
Current RetryPolicy uses 5.
Which represents the intended state?
A. RFC is correct; code needs updating.
B. Code is correct; documentation needs updating.
C. Intentional temporary deviation.
D. Neither; provide the intended value.
```

The human answers, for example:

```text
B. Current intended value is 5.
```

The system stores the decision:

```yaml
resolved_by: developer
resolution: code_is_correct
intended_value: 5
original_conflict: conflict-0192
```

Then:

```text
Human Decision
      |
      +--> update semantic knowledge/document
      +--> resolve conflict
      +--> preserve decision provenance
```

The human is the final authority for ambiguity that affects project truth.

---

## 13. Project lint and cleanup

A recurring operation:

```text
LINT_PROJECT
```

It checks for:

| Check | Example |
|---|---|
| **Conflict** | RFC says 3, code says 5 |
| **Orphan** | PR-281 is not linked to any WorkItem (Feature or Bug; the source also says TechDebt) |
| **Stale state** | `Feature.status = implementing`, but the PR was merged long ago |
| **Broken relationship** | A relation points to an entity that was removed or renamed |
| **Duplicate entity** | "Payment Retry", "payment-retry" and "Retry Feature" are the same entity |
| **Unsupported inference** | An inferred edge whose evidence disappeared or changed |

Output goes to a clean queue:

```text
PROJECT GRAPH
      |
  LINT_PROJECT
      |
+-----+---------+---------+
|               |         |
conflicts     orphans    stale
|               |         |
+---------------+---------+
                |
             Clean Queue
                |
       auto-fix if deterministic
                |
       Human Decision if ambiguous
```

---

## 14. Query pipeline

When a user asks *"How far along is Payment Retry?"*, don't dump the whole repo into the model.

```text
Question
   |
Resolve entity
   |
Payment Retry
   |
Traverse 1-2 hop relevant graph
   |
+-- Jira
+-- PR
+-- latest commits
+-- related RFC/ADR
+-- Wiki page
   |
Build Context Package
   |
LLM synthesis
   |
Answer + evidence
```

A context package can look like:

```text
Feature: Payment Retry
Status: Implementation
Goal: Reduce payment failures
PR: PR-381 - Open
Latest commit: a82f - implement exponential retry
Related components: PaymentService, RetryPolicy
Decision: ADR-021
Pending: integration tests
Evidence: ...
```

The LLM composes the answer only from scoped project state.

---

## 15. Role of Graphify-style logic

For deterministic project and code facts:

```text
source code
    |
AST parser
    |
code entities + structural edges
```

Example:

```text
PaymentService.pay
       |
      CALLS
       v
RetryPolicy.execute
```

Don't use an LLM for a relationship a parser knows for certain. On a Git diff, parse and update only the
changed part instead of scanning or reasoning over the whole repo again.

The Graphify-style layer fits:

- File, Class and Function extraction
- imports
- calls
- inheritance
- schema and config relationships
- incremental code graph updates
- scoped graph query, path and explain

---

## 16. Role of CROW-style logic

For semantic and document knowledge:

```text
document/event
      |
classify / route
      |
find relevant existing knowledge
      |
LLM merge/write
      |
Markdown Wiki
```

The LLM doesn't need to see the whole wiki for each document. Routing and candidate selection shrink the
context before the semantic writer runs.

The CROW-style layer fits:

- ingesting docs
- organizing knowledge
- locating relevant notes
- merging and updating Markdown
- recall, search and read-note operations

---

## 17. Role of a Karpathy-style LLM wiki

Keep semantic knowledge as a persistent, human-readable, compiled artifact. Raw sources still exist. The
wiki doesn't replace the sources; it is synthesized knowledge that can be updated incrementally.

```text
RAW SOURCES
     |
     v
   WIKI
     |
     v
human + agent readable project memory
```

Base operations:

```text
INGEST
QUERY
LINT
```

This architecture extends them into a fuller operational lifecycle.

**Note:** the names Graphify, CROW and TextFold (§15, §16, §27, §30) are taken from the source as given and
have not been checked against published work. See D-14.

---

## 18. Role of the graph layer: Neo4j-style thinking

The graph handles explicit relationships and traversal:

```text
Feature -> RFC -> ADR
Feature -> PR -> Commit -> Code
Feature -> Goal
Feature -> Component
```

Neo4j is not needed at first. V1 can use TSV plus NetworkX, or a SQLite-backed graph. Move to a graph
database only when you need:

- a large graph,
- many concurrent queries,
- complex traversal,
- access control,
- indexing and query performance,
- multi-project or project-wide graph analytics.

---

## 19. Full architecture

```text
                 EVENTS / EVIDENCE
          Git / Jira / Docs / Human
                    |
                    v
                 OBSERVE
                    |
       +------------+------------+
       |                         |
       v                         v
 deterministic              semantic
 extraction                 extraction
       |                         |
 Graphify-style             CROW-style
 AST / Git facts       classify / retrieve / extract
       |                         |
       +------------+------------+
                    |
                    v
                 PROPOSE
                    |
                    v
             SCHEMA VALIDATOR
                    |
          +---------+---------+
          |                   |
        valid              invalid
          |                   |
          v                   X
 PROJECT KNOWLEDGE GRAPH
          |
          v
       VALIDATE / LINT
          |
      +---+----------------+
      |                    |
     clean              conflict
      |                    |
      |                    v
      |              Human Decision
      |                    |
      |              +-----+-----+
      |              |           |
      |            update      reject
      |              |           |
      +--------------+-----------+
                     |
                     v
                 CLEAN STATE
                     |
         +-----------+-----------+
         |                       |
         v                       v
   Markdown Wiki             Agent / MCP
         |                       |
   human-readable          query / recall /
   semantic memory         explain / update
```

### Worked example: one feature through every box

**Note:** added for clarity; not in `new.txt`. It reuses the source's Payment Retry example. All ids and
values are illustrative.

**The four evidence inputs (the top box).**

| Source | Event |
|---|---|
| Git | A developer pushes commit `a82f` on branch `feature/payment-retry`; it edits `PaymentService.py` and `RetryPolicy.py`; PR-381 opens |
| Jira | Ticket `PAY-142` "Retry transient payment failures" moves from In Progress to In Review |
| Docs | RFC-013 is merged: "maximum 3 attempts, exponential backoff"; ADR-021 records the backoff choice |
| Human | In chat the developer says: "the intended maximum is 5" |

**What each box does with them.**

| Box | Input | Output |
|---|---|---|
| **OBSERVE** | The four events | Four lines in `events.jsonl`, each with a source and an immutable id (`git:a82f`, `jira:PAY-142`, `doc:RFC-013`) |
| **Deterministic extraction** (parser, Git) | The diff of `a82f` | `PR-381 CONTAINS a82f`; `a82f MODIFIES PaymentService`; `a82f MODIFIES RetryPolicy`; `PaymentService.pay CALLS RetryPolicy.execute`; property `RetryPolicy.MAX_RETRY = 5`. Origin: `deterministic`. No model involved |
| **Semantic extraction** (classify, retrieve, extract) | RFC-013 and PAY-142 | Route RFC-013 to the page `payment-retry`; extract `max_retry = 3` with a pointer to the RFC section (origin `explicit`); `payment-retry TRACKED_BY PAY-142`; and `payment-retry AFFECTS Payment` (origin `inferred`) |
| **PROPOSE** | The facts above | Operations such as `ADD_RELATION payment-retry IMPLEMENTED_BY PR-381, evidence github:PR-381, confidence 0.98` |
| **SCHEMA VALIDATOR** | Each operation | Accepts it if the relation is allowed between those types. Rejects `ADD_RELATION payment-retry LOVES PR-381` (unknown relation) and `CREATE_NODE type=Epic` (type not in the ontology, so the concept is marked *unresolved*) |
| **PROJECT KNOWLEDGE GRAPH** | Valid operations | New rows in `relations.tsv`, `entities.tsv`, `provenance.tsv` |
| **VALIDATE / LINT** | The updated graph | Finds that `max_retry` is `3` (RFC-013, authority design) and `5` (RetryPolicy.py, authority implementation): creates `conflict-0192`. Everything else is clean |
| **Human Decision** | `conflict-0192` | The agent asks options A–D. The developer answers B ("code is correct, intended value 5") |
| **CLEAN STATE** | The decision | The conflict is resolved, with the original two values kept as history; RFC-013 is flagged for an update |
| **Markdown Wiki** | The clean graph | `payment-retry.md` is patched: status In Review, max retry 5 (decision `conflict-0192`), evidence RFC-013, ADR-021, PR-381, `a82f` |
| **Agent / MCP** | A later question: "How far along is Payment Retry?" | Resolve the entity, read L2 state, answer with evidence; go to L3 only if asked to verify |

**The same path for a Tazo event** (what akame's conflicts look like in this model).

| Box | Example |
|---|---|
| Evidence | Git: a commit in `devops` sets the Terraform backend to Cloudflare R2. Docs: HANDOFF says CMC S3 `tazo-iac-state` |
| Deterministic extraction | A Terraform parser reads the backend block: `tf.state.backend = R2 techcity-devops-tf`, origin `deterministic` |
| Semantic extraction | From HANDOFF: `tf.state.backend = CMC S3 tazo-iac-state`, origin `explicit`, pointer to the line |
| Validate / lint | Two values for one subject: `conflict-xxxx` (design vs implementation) |
| Human decision | The user answers, e.g. "R2 is intended; update HANDOFF" |
| Clean state | The decision is stored; the digest and wiki show R2 as decided, with the old HANDOFF value kept as history |

---

## 20. Runtime operations

| Group | Operations |
|---|---|
| Observation / ingestion | `OBSERVE_CHANGE`, `EXTRACT_FACTS`, `CLASSIFY_SOURCE`, `RESOLVE_ENTITY` |
| Mutation proposals | `CREATE_NODE`, `UPDATE_NODE`, `ADD_RELATION`, `REMOVE_RELATION`, `PATCH_WIKI` |
| Integrity | `VALIDATE_SCHEMA`, `DETECT_CONFLICT`, `CREATE_CONFLICT`, `LINT_PROJECT`, `DETECT_STALE`, `DETECT_ORPHAN`, `DETECT_DUPLICATE` |
| Human governance | `REQUEST_DECISION`, `RESOLVE_CONFLICT`, `REJECT_PROPOSAL`, `ACCEPT_PROPOSAL` |
| Query | `RESOLVE_QUERY`, `TRAVERSE_GRAPH`, `READ_WIKI`, `READ_EVIDENCE`, `SYNTHESIZE`, `EXPLAIN` |

---

## 21. Model routing

One frontier model is not needed for the whole workload.

**Deterministic, no LLM:**

- Git metadata
- diff detection
- AST extraction
- structural code edges
- schema validation
- basic graph traversal
- exact relation lookup

**Small model candidates:**

- classify a document or event
- map a source to a known entity
- extract constrained semantic fields
- summarize a small diff
- patch a feature's status
- suggest relations
- merge a narrow Markdown section

The model must output structured operations, checked by the schema validator.

**Escalate to a strong model when:**

- many pieces of evidence conflict in complex ways,
- architecture reasoning is needed,
- cross-feature or system impact analysis is needed,
- entity resolution is ambiguous and has business consequences,
- long-range synthesis across many RFCs, ADRs and components is needed.

The human is still the authority when a conclusion changes project truth and the evidence isn't clear enough.

---

## 22. Storage layout V1

```text
.project-knowledge/
|
+-- schema/
|   +-- node-types.yaml
|   +-- relations.yaml
|   +-- invariants.md
|
+-- graph/
|   +-- entities.tsv
|   +-- relations.tsv
|   +-- provenance.tsv
|   +-- conflicts.tsv
|
+-- wiki/
|   +-- projects/
|   +-- goals/
|   +-- work-items/
|   +-- components/
|   +-- rfc/
|   +-- adr/
|   +-- releases/
|
+-- decisions/
|   +-- human-decisions.jsonl
|
+-- events/
|   +-- events.jsonl
|
+-- state/
    +-- checkpoints.json
```

Raw Git, Jira and docs don't have to be duplicated here: store references plus immutable IDs or hashes
where possible.

---

## 23. Schema rules

1. Don't invent a node type or relation outside the schema.
2. Every semantic mutation must have provenance.
3. Deterministic facts come from parsers and tools before LLM inference.
4. A conflict is never silently overwritten.
5. A human decision is stored as new evidence and doesn't erase the conflict history.
6. The wiki is derived semantic state, not the raw source of truth.
7. The graph is structural memory, not a place to stuff all prose.
8. Don't rebuild the whole project for a small delta.
9. A query fetches the smallest relevant subgraph or context before calling the LLM.
10. If confidence is low or project truth is affected, escalate instead of guessing.

---

## 24. V1 implementation order

| Phase | Build | Notes |
|---|---|---|
| 1. Ontology + local storage | Frozen node types, relation schema, `entities.tsv`, `relations.tsv`, `provenance.tsv`, Markdown feature and project pages | No autonomous LLM agent yet |
| 2. Git observer | Detect branches, PRs and commits, and changed files | Creates deterministic nodes and edges |
| 3. Code graph | Incremental AST parser: File, Class, Function, `CALLS`, `IMPORTS`, `MODIFIES` | |
| 4. Semantic ingestion | Ingest RFCs, ADRs, Jira tickets, existing docs | The LLM only emits constrained proposed operations |
| 5. Feature/WorkItem resolver | Link Goal ↔ WorkItem ↔ RFC/ADR ↔ Branch/PR ↔ Code | **The most important milestone** |
| 6. Conflict engine | Conflicting property detection, stale status detection, unresolved relations, human decision workflow | |
| 7. Lint/clean | Recurring `LINT_PROJECT` | |
| 8. Agent interface | MCP or tool API: `recall`, `search`, `read_entity`, `get_subgraph`, `explain`, `get_conflicts`, `resolve_conflict`, `remember/update`, `lint` | |
| 9. Model routing | Benchmark worker tasks on real project examples | Use the smallest model with acceptable reliability; escalate when an operation exceeds it |

---

## 25. Success criteria

The system is good when a developer can ask these questions and the agent doesn't have to rescan the whole
project.

| Level | Questions |
|---|---|
| Project | Which Goals has the project reached? Which Goals are blocked? What are the active WorkItems? Which conflicts are unresolved? |
| Feature | What is this feature for? Which Goal does it serve? Which RFCs and ADRs relate to it? What's its implementation status? Which branch or PR implements it? What tests or work are missing? |
| Code | Which Feature does this method serve? Which decision led to this implementation? Which commit introduced this behavior? |
| Impact | If this ADR changes, which code is affected? Which WorkItems does this Component serve? Which Goals or Features does this PR affect? |
| Consistency | Where do documents and actual code conflict? Jira says DONE: is it really merged and deployed? Which knowledge is stale or orphaned? |

---

## 26. Core principle

The final architecture is not "one LLM that understands the whole project". It is:

```text
Evidence
   + Deterministic facts
   + Explicit graph relationships
   + Persistent Markdown semantic knowledge
   + Provenance
   + Conflict management
   + Human authority
   + Constrained LLM operations
```

The LLM becomes an operator on project knowledge, not the source of truth.

| Part | Keeps |
|---|---|
| Graph | Relationships |
| Markdown | Meaning |
| Git, Jira, docs | Evidence |
| Schema | Structure and invariants |
| Conflict engine | Epistemic integrity |
| Human decision | Final authority |

Incremental processing keeps all of this fast enough to live alongside the daily development workflow.

---

## 27. Progressive disclosure: knowledge resolution

Project knowledge must answer not only *where should the agent look?* but also *how much should it read?*

This layer is inspired by TextFold: the same knowledge object can be read at several levels of detail. The
aim is that the agent doesn't always read the full RFC, PR discussion, wiki page or source code.

### Two dimensions of retrieval

```text
Graph traversal                     Knowledge resolution
WHERE should I look?                HOW MUCH should I read?

Feature -> RFC -> ADR -> PR          L0 Identity
                     |               L1 Overview
                     |               L2 State
                     |               L3 Evidence
                     +-------------> L4 Raw
```

The graph decides the relevant entity or subgraph. Resolution decides the minimum sufficient detail to put
into context.

### Resolution contract

TextFold's five levels are not copied onto every node type. They are normalized into five levels that fit
project state:

| Level | Question | Example | Used for |
|---|---|---|---|
| **L0 Identity** | What is the entity? | `Payment Retry`, `RFC-013`, `PR-381`, `RetryPolicy.execute` | Map and navigation, candidate selection, entity resolution |
| **L1 Overview** | A very short purpose or meaning | "Payment Retry: retry transient payment failures using exponential backoff." | Project overview, broad traversal, cheap context filtering |
| **L2 State** | Current operational state | Status implementing; Goal: reduce payment failures; PR #381 open; Remaining: integration tests; Conflicts: none | **Default level** for most management and status questions |
| **L3 Evidence** | The evidence and relationships that support the state or claim | RFC-013, ADR-021, PR-381, commit:a82f, RetryPolicy.py, optionally with exact excerpts | Verification |
| **L4 Raw** | The full source | Original RFC or ADR, PR discussion, Jira content, Git diff, source code, meeting transcript | Only when reasoning or verification truly needs it |

### Progressive read algorithm

```text
Resolve query
    |
    v
Resolve entity
    |
    v
Traverse smallest relevant subgraph
    |
    v
Read L1/L2
    |
    v
Enough evidence/confidence?
   / \
 yes  no
  |    |
answer zoom to L3
           |
       enough?
        /  \
      yes   no
       |     |
    answer  L4 Raw
```

Principle: **retrieve the relevant entity plus the minimum sufficient resolution**, not "retrieve top-k chunks
and dump them all into the LLM".

### Resolution caching

- L0–L2 should be precomputed and cached, because they are read often.
- L3 is materialized from provenance and the graph when needed.
- L4 always references the real source.

When evidence changes:

```text
Git/Doc event
    |
update graph
    |
invalidate affected L1/L2 summaries
    |
regenerate only affected knowledge
```

Never regenerate the whole project.

---

## 28. Unified knowledge runtime

With progressive resolution added, the architecture has six clear responsibilities:

```text
1. EVIDENCE     Git / Jira / Docs / Human
        |
2. EXTRACTION   deterministic + semantic
        |
3. STRUCTURE    Project Knowledge Graph
        |
4. MEANING      Markdown Wiki / semantic state
        |
5. RESOLUTION   L0 -> L1 -> L2 -> L3 -> L4
        |
6. OPERATION    Agent / LLM / Human Decision
```

| Responsibility | Answers |
|---|---|
| Evidence | What actually happened, or what was actually written? |
| Graph | What is related to what? |
| Wiki | What does this mean? |
| Resolution | How much of this knowledge needs to be read now? |
| LLM operator | Given this scoped knowledge, what operation should be proposed? |
| Human | When evidence is genuinely ambiguous or conflicting, what is the intended project truth? |

---

## 29. Refined end-to-end architecture

```text
                           SOURCES / EVIDENCE
                     Git / Jira / Docs / Human
                               |
                               v
                            OBSERVE
                               |
                 +-------------+-------------+
                 |                           |
                 v                           v
        DETERMINISTIC EXTRACT          SEMANTIC EXTRACT
          Git / AST / parser           document/event
                 |                           |
          Graphify-style                CROW-style
                 |                           |
                 +-------------+-------------+
                               |
                               v
                         PROPOSE FACTS
                               |
                               v
                       SCHEMA VALIDATOR
                               |
                  +------------+------------+
                  |                         |
                valid                    invalid
                  |                         |
                  v                         X
                  PROJECT KNOWLEDGE GRAPH
                               |
                +--------------+--------------+
                |                             |
                v                             v
          Structural Memory             Semantic Memory
        entities/relations             Markdown Wiki
                |                             |
                +--------------+--------------+
                               |
                               v
                      RESOLUTION LAYER
                  L0 identity
                  L1 overview
                  L2 operational state
                  L3 evidence
                  L4 raw source
                               |
                               v
                        AGENT OPERATIONS
                               |
              +----------------+----------------+
              |                                 |
              v                                 v
         Query/Explain                    Propose Mutation
                                                |
                                                v
                                           VALIDATE/LINT
                                                |
                                +---------------+---------------+
                                |                               |
                              clean                          conflict
                                |                               |
                                |                               v
                                |                        Human Decision
                                |                               |
                                +---------------+---------------+
                                                |
                                                v
                                           CLEAN STATE
```

---

## 30. Technology inspirations and exact responsibility boundaries

| Inspiration | Use for | Don't |
|---|---|---|
| **Karpathy-style LLM wiki** | Persistent synthesized knowledge; human-readable Markdown; the ingest/query/lint mindset; knowledge as a maintained artifact instead of throwaway RAG output | Treat Markdown as the only relationship or query structure |
| **CROW-style** | Routing incoming semantic information; narrowing candidate notes and entities before LLM processing; incremental semantic maintenance; memory operations for agent or MCP access | Ask the writer model to inspect the whole project for every update |
| **Graphify-style** | Deterministic code extraction; AST-derived facts; incremental code graph changes; explainable structural edges; scoped traversal before the agent reads source code | Use an LLM for facts a parser can establish deterministically |
| **TextFold-style** | Progressive disclosure; semantic zoom; evidence-anchored lower-detail representations; minimum sufficient context. Adapted as Identity → Overview → State → Evidence → Raw | Force document-specific folding semantics onto every graph node |
| **Graph / Neo4j-style thinking** | Explicit entities and relations; traversal; impact analysis; reverse lookup from code to intent and from decision to code | Require Neo4j in V1. Start with simple inspectable representations and migrate only when scale or query needs justify it |

---

## 31. Clean V1 principle

V1 should deliberately avoid becoming a general-purpose autonomous knowledge platform. Build only enough to
prove this loop:

```text
Developer creates/updates a Feature
        |
Git + Docs events arrive
        |
Deterministic + semantic extraction
        |
Project Knowledge Graph updates
        |
Feature Wiki/State updates
        |
Agent can answer:
"What is this feature, why does it exist,
where is it implemented, and what is its status?"
        |
Conflict appears
        |
Agent asks developer
        |
Human decision is recorded
        |
Knowledge becomes clean again
```

**V1 mandatory entities:** Project, Goal, WorkItem/Feature, Component, RFC, ADR, Branch, PR, Commit,
CodeEntity, Conflict.

**V1 mandatory capabilities:**

- observe
- resolve entity
- add and update deterministic relations
- ingest a semantic document
- retrieve a subgraph
- read at resolution L0–L4
- update Feature state
- preserve provenance
- detect conflict
- request a human decision
- resolve conflict
- lint the project
- answer with evidence

Anything outside this loop is optional at first.

---

## 32. Final design principles

1. Project is scope, not a giant parent document.
2. Goal captures WHY.
3. WorkItem connects intent to execution.
4. RFC and ADR preserve design and decision history.
5. PR, Commit and Code represent actual implementation.
6. The graph stores relationships; the wiki stores meaning.
7. Evidence remains the source of truth.
8. Provenance accompanies important facts and edges.
9. Deterministic extraction wins whenever possible.
10. LLMs propose constrained operations rather than arbitrary mutations.
11. The schema prevents ontology drift.
12. Conflicting evidence creates Conflict state, never a silent overwrite.
13. Human decisions resolve ambiguous project truth and remain auditable.
14. Updates are incremental and eventually consistent.
15. Graph traversal chooses WHERE to look.
16. Resolution chooses HOW MUCH to read.
17. Agents consume the smallest sufficient context.
18. Frontier models are escalation paths, not the default worker.
19. Lint and cleanup are a continuous maintenance operation.
20. The system should remain inspectable by developers without an LLM.

The target is not simply an LLM wiki, a GraphRAG system or a coding assistant. It is a **Project Knowledge
Runtime** in which:

```text
Evidence establishes facts.
Graph establishes relationships.
Wiki establishes meaning.
Resolution controls context depth.
Schema establishes allowed structure.
LLMs operate on constrained knowledge.
Conflict management protects integrity.
Humans establish final intent when reality is ambiguous.
```
