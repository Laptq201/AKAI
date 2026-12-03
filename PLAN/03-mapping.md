# How akame and the runtime connect

**Status: history, 2026-12-03.** The mapping below was the bridge from akame to the runtime. The pivot to
AKAI replaced the graph, tracker and wiki with notes and citations; see
[04-decisions.md](04-decisions.md) D-20…D-27 and [05-roadmap.md](05-roadmap.md).

[01-runtime-design.md](01-runtime-design.md) is the target. akame ([02-akame-today.md](02-akame-today.md)) is a
smaller system that already does part of it. This file says which parts overlap, what each side lacks, and
where they disagree. Items marked **proposed** depend on a decision in [04-decisions.md](04-decisions.md).

## The relationship in one picture (proposed)

```text
  +--------------------------------------------------------------+
  |  PROJECT KNOWLEDGE RUNTIME  (new.txt)                        |
  |  evidence -> extraction -> graph + wiki -> resolution        |
  |  schema, provenance, conflicts, lint, query                  |
  +-----------------------------+--------------------------------+
                                | read / propose operations
  +-----------------------------v--------------------------------+
  |  OPERATOR HARNESS  (from akame)                              |
  |  constitution, guard hooks, skills, sub-agents, MR review,   |
  |  read-only live tools, self-improve                          |
  +-----------------------------+--------------------------------+
                                | describes
  +-----------------------------v--------------------------------+
  |  PROJECTS                                                    |
  |  Tazo: devops, tazo-gitops, backend, frontend, ...           |
  +--------------------------------------------------------------+
```

- The runtime owns the knowledge.
- The harness is how an agent works with it safely. Most of akame's code belongs here.
- Tazo is the first project the runtime describes. akame's TSV files are migrated into it.

## A. Already in akame: absorbed into the runtime

| akame today | Runtime concept | What changes |
|---|---|---|
| `entities.tsv` | Nodes (§3) | Types come from the closed ontology instead of free text |
| `edges.tsv` | Relations (§4) | Relations from the closed vocabulary; provenance per edge |
| `facts.tsv` | Node properties with provenance (§7) | Each fact attached to a node id, with origin and pointer |
| Source codes H/A/C/R/D | Origin and authority (§7, §11) | Mapped, see section F |
| `render_conflicts` (same key, ≥2 values) | `DETECT_CONFLICT` (§20) | Also checks edges, and design vs implementation |
| `D` rows, `docs/conflicts.md` | Conflict record + human decision log (§11–12) | One record per conflict; old values kept as history (rule 5) |
| "Stop and ask" in CLAUDE.md | Invariants 5–7 (§10), `REQUEST_DECISION` | Becomes a queue the human sees, not only a rule for the agent |
| MR reviewed by a human | Proposal → validator → human (§9, §19) | The MR stays the human step (proposed, D-06) |
| `embed` (grep + awk, no model) | Deterministic extraction (§15), "inspectable without an LLM" (§32.20) | Kept as the model-free path; extended by parsers |
| `build/mentions.tsv` | Entity resolution, L3 evidence (§27) | Mentions become evidence pointers |
| `DIGEST.md` | L0–L2 cache (§27) | Regenerated only for affected entities, with a staleness line |
| `docs/*.md` | Wiki (§6C) | Proposed: docs become wiki pages (D-09) |
| `sources-latest` | `OBSERVE_CHANGE` (§20) | Reads the diff, not only subjects (§8) |

## B. What the runtime adds to akame

| Addition | Design section | Fixes akame problem |
|---|---|---|
| Closed ontology and relation vocabulary, plus a schema validator | §3, §4, §9, §23 | 4 |
| Provenance with origin (deterministic, explicit, inferred, synthesized) and an evidence pointer | §7 | 3 |
| Conflict as a record with id, status, values with authority | §11 | 2 |
| Human decision stored as new evidence; history kept | §12, rule 5 | 1 |
| `LINT_PROJECT`: orphans, stale state, broken relations, duplicates, unsupported inference | §13 | 1, 4 |
| Clean queue: deterministic auto-fix, ambiguous items to a human | §13 | 1, 2 |
| Incremental delta from the Git diff | §8 | 3 |
| Parsers for code: File, Class, Function, API, Config, and `CALLS`, `IMPORTS`, `MODIFIES` | §15, §24 phase 3 | 3, 4 |
| Intent side: Project, Goal, WorkItem; and the WorkItem resolver | §1, §5, §24 phase 5 | New capability |
| L0–L4 progressive reading, with invalidation when evidence changes | §27 | 3 |
| Query pipeline with a context package and answers with evidence | §14 | New capability |
| Agent interface (MCP or tool API) | §24 phase 8 | New capability |
| Model routing: deterministic, small model, strong model | §21 | Cost |

## C. What akame has and the design doesn't mention

These must be added to the design, or deliberately left out (D-11, D-12).

| akame has | Why it matters | Proposed place in the runtime |
|---|---|---|
| **Live system state** (`terraform plan`, `kubectl`, Argo CD, VictoriaMetrics/Logs, Grafana) | Staleness is mostly "the doc says X, the running system is Y". The design only knows what was written | A new evidence kind `observed`, with a timestamp and the command or query; never cached as truth |
| **Spec vs reality drift** (HANDOFF says CMC S3, reality is Cloudflare R2) | The most common akame conflict | Conflict between `design` and `observed`/`implementation` authority |
| **Lessons about how to work** (`raw/`, 81 processed notes → CLAUDE.md rules) | A second memory: about the agent, not the project | A separate procedural memory with its own lifecycle (notes, evidence threshold, retire), outside the project graph |
| **Rule verdicts** (`helped`, `hurt`, `no-effect`, `confounded`) | The only measure of whether a rule works | Part of the procedural memory |
| **Incidents** (`incident/`, 5 records) | "What went wrong here before" | Node type `Incident`, linked to Components and CodeEntities |
| **Runbooks** (`sources/devops/runbook/`) | Known-good procedures | Node type `Runbook`, linked to Components |
| **Policy and permissions** (hard rules, guard hooks, allow list) | What an agent may do on live systems | Harness, not knowledge. Stays in the harness |
| **Command audit** (`journal/audit/`) | What the agent actually ran | Harness. Optionally an evidence source |
| **Change log of human-run operations** (`journal/changes/`) | Changes that didn't come through Git | Events in `events.jsonl` (§22), with a non-Git source |
| **Environment and tooling facts** (tool paths, shell quirks) | Make the agent work on a given machine | Harness, procedural memory |
| **External and vendor facts** (CMC Cloud lacks a service, chart versions, cost) | Constraints from outside the project | Node type `External` or properties on Components, origin `explicit` with the vendor source |
| **Standing user instructions** ("user, 2026-10-27: no staging") | Rules that come from a decision | Human decision with scope "policy", linked to the rule it created |

## D. Where the two disagree

| Topic | Design says | akame says | Proposed resolution |
|---|---|---|---|
| Applying changes | A valid operation is applied (§8, §19); lint auto-fixes deterministic items (§13) | Nothing reaches `main` without a human-merged MR (hard rule 2) | Valid operations are batched into an MR; deterministic auto-fixes too. D-06 |
| Timing | Event-driven, eventually consistent in seconds (§8) | Session-driven: nothing runs until a session opens | Start session-driven; add a CI or webhook trigger later. D-05 |
| Tracker | Jira | GitLab MRs and issues | GitLab as the tracker; Jira optional. D-07 |
| Who writes facts | Small models emit operations with a confidence score (§9, §21) | The main agent types rows; a human reviews everything | Inferred operations get their own status and never mix with explicit ones. D-13 |
| Source labels | Origin + authority | Document codes H/A/C/R/D | Map them, section F. D-02 |
| Where conflicts live | `conflicts.tsv` | Derived list + `docs/conflicts.md` | One record file; docs generated from it. D-04 |
| Scope of code | Application code (classes, functions) | Infra code (Terraform, Ansible, YAML) | Both, through per-language parsers. D-08 |

## E. Tazo in the runtime's ontology (proposed)

| Runtime node | For Tazo |
|---|---|
| Project | Tazo on CMC Cloud |
| Goal | Delivery targets, e.g. "phase-1 prod live", "all secrets via Vault + ESO". None are recorded today (D-10) |
| WorkItem | Feature or Bug only (D-19); ops and chore MRs are not WorkItems unless D-19 changes |
| Component | Services, data stores, edge, observability: today's `svc:`, `data:`, `edge:`, `k8s:`, `obs:` entities |
| RFC | HANDOFF.txt, Architecture v1.0, the deploy checklist |
| ADR | Each decided row of `docs/conflicts.md` |
| Branch / PR / Commit | `akame/*` and `feature/*` branches, GitLab MRs, commits in all Tazo repos |
| CodeEntity | Infra: Terraform resource and module, Ansible role, k8s manifest, Helm values, CI job. App: file, class, function, API in the backend and frontend repos (languages to confirm, D-08) |
| Conflict | Each unresolved key, with values and authority |
| (added) Incident, Runbook, External | See section C |

## F. Migrating akame's data (proposed)

| From | To |
|---|---|
| `entities.tsv` rows | Nodes: Component for services, data stores, edge, platform and observability; External for `ext:`; CodeEntity or Component for `k8s:`; Kafka topics as CodeEntity subtype `Topic` (D-03) |
| `edges.tsv` rows | Relations: `calls`, `feign` → `CALLS`; `routes_to` → new `ROUTES_TO`; `publishes`, `consumes` → new `PUBLISHES`, `CONSUMES`; `depends_on`, `uses`, `reads`, `writes` → `DEPENDS_ON` or new relations (D-03) |
| `facts.tsv` rows | Properties on a node, each with provenance |
| Source `H`, `A`, `C` | Origin `explicit`, authority `design`, pointer to the document and page |
| Source `R` | Re-derived by a parser where possible (origin `deterministic`, authority `implementation`); otherwise `explicit`, marked unverified until re-read |
| Source `D` | A human decision record linked to its conflict; the folded old values become the conflict's value history |
| `docs/conflicts.md` | Conflict and decision records; the doc is generated from them |
| Edges from A that a decision overrides (e.g. `edge:cloudflare routes_to edge:nginx`) | Marked `superseded` by the decision, kept as history |
| The 7 orphan entities | First lint run: retire or link, decided by a human |
