# akame today

**Status: history, 2026-12-03.** akame is no longer the system AKAI is building. This file is the evidence
for the problems that started the pivot; the numbers were checked on 2026-11-19 and are not maintained.
Read [04-decisions.md](04-decisions.md) for what replaced them.

What akame is, where its knowledge comes from, and what is wrong with it. Every number here was checked
in the repo on 2026-11-19; the command or file is given so it can be checked again.

## What akame is

An infra/DevOps agent for Tazo on CMC Cloud, built as a Claude Code harness. It diagnoses, reviews and
proposes changes; humans merge them, and GitLab CI and Argo CD apply them. It never mutates live systems.

## Parts

| Part | Where | What it does |
|---|---|---|
| Constitution | `CLAUDE.md` | Role, hard rules, when to stop and ask, how to work. Imports `knowledge/DIGEST.md` |
| Guard hooks | `.claude/hooks/guard-bash.sh`, `guard-write.sh`, `guard-mcp.sh` | PreToolUse: block mutating commands, guardrail edits, secret writes, risky MCP calls |
| Audit hook | `.claude/hooks/journal.sh` | PostToolUse on Bash: writes `journal/audit/*.log` |
| Reflect hook | `.claude/hooks/stop-reflect.sh` | Stop: asks for one `raw/` note when the session hit a guard block or ran 15+ commands |
| Skills | `.claude/skills/` (8) | `tf-plan-review`, `argocd-status`, `argocd-add-app`, `ansible-check`, `incident-triage`, `open-mr`, `change-log`, `self-improve` |
| Sub-agents | `.claude/agents/` (4) | `terraform`, `gitops`, `ansible`, `incident` |
| MCP | `.mcp.json` | GitLab, Grafana, VictoriaLogs |
| Sources | `sources/devops`, `sources/argocd` (submodules on `main`) | Terraform, Ansible, runbooks, HANDOFF.txt; GitOps manifests |
| Curated knowledge | `knowledge/entities.tsv`, `edges.tsv`, `facts.tsv` | The graph and the facts, typed by the agent, reviewed by a human in an MR |
| Build | `scripts/akame.sh embed` | grep + awk: `build/mentions.tsv`, `build/GRAPH.md`, `build/CONFLICTS.md`, `DIGEST.md`. No vectors |
| Docs | `docs/` | Architecture, checklist, sizing, Kafka topics, `conflicts.md` (decisions); originals in `docs/source/` |
| Incidents | `incident/` (5 records + index) | Post-incident records with evidence |
| Self-improve | `raw/` (81 processed notes), `/self-improve` skill | Notes with evidence → clustered → MR that changes CLAUDE.md, skills or facts |
| Change log | `journal/changes/` | Curated entries for human-run operations |
| Tests | `tests/hooks.sh` | Guard hook tests |

## Where akame's knowledge comes from

| Kind | Where it lands | How it gets there |
|---|---|---|
| Design specs: HANDOFF (H), Architecture v1.0 (A), deploy checklist (C) | `facts.tsv`, `edges.tsv`, `docs/` | Agent reads and types rows; human reviews the MR |
| Repo state (R): Terraform, Ansible, manifests | `facts.tsv` | Agent copies values into rows |
| Human decisions (D) | `facts.tsv` `D` rows, `docs/conflicts.md`, dated notes in CLAUDE.md ("user, 2026-10-27") | From chat, recorded in an MR |
| Live system state | Not stored; read per task | `terraform plan`, `kubectl`, `argocd`, VictoriaMetrics/Logs, Grafana |
| Lessons about how to work | `raw/` → CLAUDE.md, skills | Stop hook asks for a note; `/self-improve` turns notes into rules |
| Rule feedback | `raw/` `verdict` notes | Retire or narrow a rule |
| Incidents | `incident/` | Written after something broke |
| Procedures | `sources/devops/runbook/` (listed in the digest) | Written in the devops repo |
| What the agent ran | `journal/audit/` | Hook, automatic |
| Environment and tooling | CLAUDE.md "How to work" | Through self-improve |

## How knowledge flows today

1. A developer changes a source repo. Nothing happens in akame.
2. Someone opens an akame session. CLAUDE.md tells the agent to run `sources-latest` and `embed`.
3. `sources-latest` moves the submodules to `origin/main` and prints at most 20 commit subjects per repo
   (`scripts/akame.sh:93`). It doesn't show the diff.
4. `embed` rescans `docs`, `build/text`, `sources/devops` and `sources/argocd` with one regex per entity
   (`scripts/akame.sh:132-139`), re-renders the graph, recomputes conflicts and rewrites the digest.
5. During a task the agent learns something and edits the TSV files on a branch. A human merges the MR.
6. At the end of a busy session the Stop hook asks for a `raw/` note. `/self-improve` runs only when asked.

## The knowledge store in numbers

| File | Rows | Breakdown |
|---|---|---|
| `entities.tsv` | 46 | 11 free-text types: service 9, platform 7, topic 7, data 5, edge 4, external 4, obs 3, namespace 2, repo 2, tool 2, k8s 1 |
| `edges.tsv` | 59 | 12 lowercase relations, no fixed list. Source: A 52, H 4, C 2, R 1 |
| `facts.tsv` | 156 | Source: R 98 (63%), D 21, H 13, A 13, C 11 |

Check: `awk -F'\t' '!/^#/{print $2}' knowledge/facts.tsv | sort | uniq -c` and the same on column 4 of
`edges.tsv`.

## The four problems, with evidence

### 1. No lifecycle for knowledge

Rows are added and never retired.

- **7 entities have no edge:** `svc:sample-api`, `k8s:sealed-secrets`, `data:kafka`, `ns:stg`, `ns:prod`,
  `tool:terraform`, `tool:ansible`. `ns:stg` remains although there is no staging (CLAUDE.md hard rule 5), and
  `k8s:sealed-secrets` remains although secrets are Vault + ESO.
- **Decisions fold old values into free text.** Example: `pg.version D 18 (… conflicts #1, sources H 16, A/C 18)`.
  The H, A and C values are now prose inside the D value and can't be queried.
- No size budget, archive or cleanup command exists.

### 2. Pending human decisions are not visible

- The digest lists **11** conflicting keys; `docs/conflicts.md` has **10** open (`☐`) rows. Two lists, no
  shared id, and they drift.
- A conflict has no id, owner, opened date or age.
- It is shown only inside the digest that CLAUDE.md loads into the agent. Nothing tells the person who can
  decide.

### 3. Knowledge is not tied to evidence, and nothing detects when it goes stale

- Fact rows carry a source code (H/A/C/R/D) but no pointer (`file:line`, commit, page).
- **The digest is stale:** it was built from `devops@ed2ca71`, `argocd@2ea20c3`; the submodules are now at
  `9418650` and `e9b58dc`, **101 and 119 commits** later (`git -C sources/devops rev-list --count ed2ca71..HEAD`).
  The digest doesn't warn about this.
- After a sync the agent sees commit subjects only. A commit titled "minor" hides what changed.
- 98 facts are copies of repo values. Nothing re-checks them when the repo changes.
- No rule says when the agent must read the primary source instead of trusting a row.

### 4. The graph is built loosely, with no integrity checks

- Fact keys (`pg.version`) and entity ids (`data:pg`) use different naming, and no column links a fact to
  an entity.
- Entities are linked to text by one regex each: good for fixed names, weak for synonyms.
- **Edges are not checked for conflicts.** `render_conflicts` reads `facts.tsv` only (`scripts/akame.sh:180-194`).
  Example: edge `edge:cloudflare routes_to edge:nginx` (source A) still stands, while the decision
  `edge.phase1 D` says "no Nginx VMs, CMC LB L4 → Traefik".
- 52 of 59 edges come from one design document (A), so the graph mostly describes the design, not what was built.
- Types and relations are free text: no vocabulary to check against.
- `akame.sh lint` exists but runs shellcheck on scripts (`scripts/akame.sh:397-405`). There is no knowledge lint.
- What is fine today: every edge endpoint exists in `entities.tsv` (0 dangling), and there are no malformed rows.

### Possible fifth: the self-improve loop isn't measured

- `/self-improve` runs only when the user asks.
- Whether a rule helped is known only from `verdict` notes written by hand. Nothing measures it.

## What akame does well (keep it)

| Strength | Where |
|---|---|
| The agent never writes `main`; every change is an MR a human merges | CLAUDE.md hard rule 2, guard hooks |
| Read-only on live systems, enforced by hooks | `guard-bash.sh`, `guard-mcp.sh` |
| Stop and ask on conflict, never pick a value | CLAUDE.md "Sources disagree" |
| Deterministic, inspectable build with no model in it | `scripts/akame.sh embed` |
| Evidence required for lessons; notes without evidence are dropped | `raw/TEMPLATE.md`, self-improve skill |
| Guardrails can't be changed by the agent | `guard-write.sh`, maintainer mode |
| Incident records with evidence | `incident/` |
