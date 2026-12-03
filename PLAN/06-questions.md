# 06 Open questions: for you to answer

This file collected every open question from the plan and from the `akame recap` discussion in one place.
It was the working list while the design was open. It is now the record of what was asked; the answers are in
[04-decisions.md](04-decisions.md).

**Design principle (from you, 2026-11-21):** the system must have a strong architecture that works with
*whatever* tools a team uses to code: GitHub, GitLab, Jira, Confluence, anything else. A specific tool is a
plug-in detail, never a design question. Section A turns "which tool?" questions into questions about
what a tool must be able to do.

Questions are grouped as: A architecture, B the `recap` command, C where things live, D the knowledge model,
E security, F scope and rollout, G memory state and retrieval (from the Zero-Mem reading, [07-reference-zero-mem.md](07-reference-zero-mem.md)). Where a question comes from an earlier decision, its D-number is given
([04-decisions.md](04-decisions.md)).

**Status: historical, 2026-12-03.** Most of these were answered by D-20…D-27, are out of v1 scope, or belong
to AOI. The file is kept as the record of what was asked, not as a to-do list. The live list is
[04-decisions.md](04-decisions.md).

| Group | What happened |
|---|---|
| A architecture | answered by D-22 (JSON) and D-24 (one store, discovered upward) |
| B `recap` | replaced by `close` + `ask` (D-23, D-27); there is no `recap` command |
| C where things live | answered by D-24 (store marker) and D-26 (personal traces) |
| D knowledge model | answered by D-22 (notes vs documents) and D-27 (three tiers) |
| E security | answered by D-25 (hold the turn, never drop it silently) |
| F scope | narrowed to P0–P7 in [05-roadmap.md](05-roadmap.md) |
| G memory and retrieval | G1–G3 answered by D-20a/D-23; G4 is AOI's job; G5 is deferred |

**Still open, and product rather than code:**

1. A trace ledger for a second author (D-26 defers it until the notes repo has one).
2. `evidence[]` in the envelope, or quote the trace directly (14 §10 defers it).
3. Who splits a **mixed** note into a decision and a fact (D-23 names the split; `close(do)` refuses with
   `MIXED-NEEDS-SPLIT` rather than guess the prose).
4. `ext:` group-4 sources: when a real external source exists.

---

## 1. What the plan contains today

| File | What it is | State |
|---|---|---|
| [README.md](README.md) | Index, rules, glossary | Current |
| [01-runtime-design.md](01-runtime-design.md) | `new.txt` in English, plus a worked example in §19 | History: the pivot replaced the graph, tracker and wiki with notes and citations |
| [02-akame-today.md](02-akame-today.md) | What akame is, with evidence and four problems | History: the evidence for the pivot |
| [03-mapping.md](03-mapping.md) | How akame and the runtime connect | History |
| [04-decisions.md](04-decisions.md) | 27 decisions, D-01 to D-27; the live set is D-20…D-27 | Current |
| [05-roadmap.md](05-roadmap.md) | P0 to P7: what is built, next, and out of scope | Current |
| 06-questions.md | This file | History |

## 2. Decided so far

| # | Decision | Source |
|---|---|---|
| P-1 | The core is independent of any tool; tools plug in through connectors | You, 2026-11-21 |
| P-2 | The command is `akame recap <project> [date]` | You |
| P-3 | The window defaults to "since the last successful recap"; a date overrides it | You |
| P-4 | "Project" is a parameter; one developer can have many | You |
| P-5 | A recap produces both project knowledge and a personal work log, per project | You |
| P-6 | Docs and tickets are read through an MCP server, using the developer's own API key | You |
| P-7 | A recap is run per developer, per project, not per team | You |
| P-8 | Core logic and goals stay; a recap patches, and wrong knowledge is fixed, not rebuilt | You |
| P-9 | WorkItem types: Feature and Bug only | You (D-19, part) |
| P-10 | The trigger is the developer, not events (settles D-05) | Follows from P-2 |

## 3. Plan changes that were waiting for answers

Superseded: none of these was applied, and the pivot replaced the assumptions behind them. They are kept to
show what the answers would have changed.

| File | Change |
|---|---|
| 01 §8, §19 | Add that the trigger is a command with a time window. Replace "Git / Jira / Docs / Human" with "connected sources". Mark the worked example as optional |
| 03 | Add a connector layer. Replace the timing row. Remove my assumption that the tracker is GitLab |
| 04 | Close D-05 and D-07. Reframe D-08 around parser adapters. Add the new decisions from sections A to F |
| 05 | Phase 3 becomes the recap command. Add a connector-contract phase and a project-registry phase. Move the PR/ticket/doc matching earlier. Add the run record |
| 03, 04 | Replace tool-specific words (PR, MR, GitLab) with neutral terms once A3 is answered |

---

## A. Architecture: independent of any tool

### A1. Which kinds of source must the system support?
Kinds, not products: code hosting, issue tracking, documentation, meetings and chat, CI and deploy, runtime
and monitoring, others.
*Suggestion:* a short list for day 1 (code, tracker, docs), and the rest added later as connectors.
**Answer:**

### A2. What must a connector be able to do?
*Suggestion:* a small common contract: (1) list items changed in a time window, optionally by person;
(2) fetch one item by id; (3) fetch content at a revision (the diff, the page version); (4) list links from
an item to related items; (5) resolve a person's identity; (6) give a permanent link. A connector that can't do
one of these says so, and the system works with what it has.
Confirm, remove or add capabilities.
**Answer:**

### A3. Tool-neutral vocabulary
`new.txt` says Branch, PR, Commit. Those are vendor words (a "PR" is an "MR" elsewhere).
*Suggestion:* Change (a unit of work submitted for merge), Revision (one saved step of code), Line of work
(a branch), Item (a ticket), Document (a page). Each node records its tool and its tool-specific id.
Do you agree, and do you want other names?
**Answer:**

### A4. How is a new tool added?
Options: (a) configuration only, for tools with a standard API; (b) a small adapter written for each tool;
(c) either. Who writes an adapter: you, or the agent proposing it as a reviewed change?
**Answer:**

### A5. What if a source is missing?
A project has no docs tool, or a connector fails. *Suggestion:* the recap still runs with the sources it has
and states exactly what it could not see, so nobody trusts a gap.
**Answer:**

### A6. How are people matched across tools?
The same developer has a Git email, a tracker account and a docs account. *Suggestion:* a per-project identity
table, filled in once by the developer and kept in the project registry.
**Answer:**

### A7. Stable ids and links
*Suggestion:* every fact and edge points to `<tool>:<id>` plus a permanent link, so a re-run gives the same rows
and nothing duplicates.
**Answer:**

---

## B. The `recap` command

### B1. Arguments and flags
`akame recap <project> [date]`. Do you want ranges (`--from`, `--to`), an author filter (default: you), a dry
run, and a way to list past recaps?
**Answer:**

### B2. First run
With no earlier recap, how far back should it look: a fixed number of days, since the project's first
activity, or ask you?
**Answer:**

### B3. What counts as "in the window"
For code, the time it was merged or the time it was written? For tickets, created, updated or resolved?
Which timezone? *Suggestion:* merged time for code, last update for tickets, your local timezone, all shown in
the output so nothing is hidden.
**Answer:**

### B4. Questions to the developer
*Suggestion:* ask once, in a batch; allow "skip", which leaves the item unresolved instead of guessed; always
end with "anything from this period that isn't in a connected tool (calls, manual work, unpushed work)?".
Agree?
**Answer:**

### B5. Does a recap need review?
Project knowledge: *suggestion* yes, a reviewed change before it counts (D-06). Personal log: written directly,
or also reviewed?
**Answer:**

### B6. What does "what did I do" return?
Which question forms: by day, by week, by ticket, by component? How far back, and in what format: a short text,
a table, a link to the log?
**Answer:**

### B7. When a recap fails halfway
Connector times out after half the data is read. *Suggestion:* keep nothing and say so, or save a partial run
clearly marked partial, and don't move the checkpoint.
**Answer:**

---

## C. Where things live

### C1. Where does the runtime's own code live? (D-01)
Options: its own repository, inside akame, or a prototype first.
**Answer:**

### C2. Where does project knowledge live?
Options: inside each project's own repo, in a separate knowledge repo per project, or in one central place.
*Why it matters:* it decides who can review changes and how a team shares knowledge.
**Answer:**

### C3. Where does the personal work log live, and who can read it?
*Suggestion:* on the developer's machine, private by default, shared only by a deliberate choice, since a
log of who did what can feel like monitoring.
**Answer:**

### C4. The project registry
What defines a project: its sources and how to reach them, identity table, main line of work, time zone,
Goals? Who maintains it, and where is it kept?
**Answer:**

### C5. Storage format (D-15)
*Suggestion:* TSV for nodes, relations, provenance and conflicts, JSONL for decisions, events and run records,
a JSON checkpoint per project. A database only when a query becomes hard to express.
**Answer:**

---

## D. The knowledge model

### D1. Core versus working knowledge (P-8)
Who marks a node as core (stable) or working (updated each recap), and how: a field on the node set by a human?
What may a recap never change without a human decision?
**Answer:**

### D2. Origin and authority (D-02)
Origin: how a fact was obtained (deterministic, explicit, inferred, synthesized, observed). Authority: what kind
of truth it claims (design, implementation, decision, runtime). Do you agree? And when they disagree, no
automatic winner, always a conflict?
**Answer:**

### D3. Node types and relations for V1 (D-03)
The design leaves `DEPENDS_ON` empty and uses several relations it never defines. Which ones do you want in
V1, and do you want types akame needs but the design lacks (Incident, Runbook, External, Topic)?
**Answer:**

### D4. Work that is neither a Feature nor a Bug (D-19, rest)
Chores, version bumps, infrastructure changes. *Suggestion:* not WorkItems; they stay as Changes linked to
a component. Revisit after the first lint run.
**Answer:**

### D5. Conflicts (D-04)
One record per conflict with an id, a status, an opened date and an owner? And a list of open ones, with age,
shown at the start of each session?
**Answer:**

### D6. How do changes get applied? (D-06)
*Suggestion:* every change, including automatic fixes, goes through a reviewed change. The alternative is to
apply valid changes directly.
**Answer:**

### D7. Live state as evidence (D-11)
Does a project need readings from running systems (health, deployments)? For vregshelf probably not at first;
for Tazo yes.
**Answer:**

### D8. Inferred knowledge (D-13)
*Suggestion:* a guess by a model is stored as "proposed", shown separately and never applied automatically.
**Answer:**

### D9. Goals (D-10)
Who writes a project's Goals, how many, and where are they kept? A recap never changes them.
**Answer:**

### D10. Wiki versus existing docs (D-09)
Does a project's existing documentation become the wiki, or stay separate with the runtime only linking to it?
**Answer:**

### D11. Retirement and growth (D-16)
When is knowledge retired, who confirms it, and where does it go (an archive)? Is there a size limit that raises
a warning?
**Answer:**

### D12. Facts copied from code or configuration (D-17)
*Suggestion:* where a parser can derive the value, derive it and flag mismatches as conflicts; otherwise mark
the fact "unverified" until re-read.
**Answer:**

### D13. Who may change the schema and the validator? (D-18)
*Suggestion:* they are protected like akame's hooks today: the agent proposes, a maintainer applies.
**Answer:**

### D14. The self-improve memory (D-12)
Lessons about how the agent works stay separate from project knowledge, as in akame today. Agree?
**Answer:**

---

## E. Security and access

### E1. Credentials
*Suggestion:* each developer uses their own read-only token, stored locally (for akame today:
`~/.config/akame/.env`), never in a repository, never printed, never typed into the chat. The recap says "token
missing" and tells you how to add it.
**Answer:**

### E2. Read-only enforced
Atlassian-style servers also have tools that create and edit. *Suggestion:* a guard allows only read tools, as
`guard-mcp.sh` does for GitLab, Grafana and VictoriaLogs today.
**Answer:**

### E3. What is stored from documents and tickets
*Suggestion:* a link, a short extract and a hash, never the full text, in anything shared.
**Answer:**

### E4. Audit
Record which pages, tickets and repositories each recap read, in the local audit log?
**Answer:**

### E5. Which authentication does the chosen MCP server use?
API token or OAuth, and which scopes can be limited? **Not verified**; to check before choosing.
**Answer:**

### E6. Retention
How long do run records and personal logs stay? Who may delete them?
**Answer:**

---

## F. Scope and rollout

### F1. Which project goes first?
Tazo (akame's existing data, no tracker or docs connector yet) or vregshelf (a new project with a tracker and a
docs site, no existing data)? Or both, with a different slice each?
**Answer:**

### F2. Reading code (D-08)
Code reading should itself be a plug-in per language. Which languages and repositories are in the first slice,
and at what level (file and module, or down to functions)?
**Answer:**

### F3. What happens to akame meanwhile?
*Suggestion:* it stays unchanged until the runtime proves itself on one project, then its knowledge is migrated.
**Answer:**

### F4. The first five questions the system must answer
Pick from the design's list (§25) or write your own, for example: "what did I do on Friday?", "what is the
status of feature X?", "which conflicts are open?".
**Answer:**

### F5. Check the named techniques (D-14)
Graphify, CROW and TextFold in `new.txt` are not verified. Do you want me to look them up before the design
relies on them?
**Answer:**

### F6. Model routing (D-13, phase 10)
Defer until there are real tasks to measure?
**Answer:**

### F7. How will you know the recap works?
A concrete check, for example: after a week, ask three questions about your own work and compare the answers
with what really happened.
**Answer:**

---

## G. Memory state and retrieval

These come from the reading note on Zero-Mem ([07-reference-zero-mem.md](07-reference-zero-mem.md)). The paper
is unverified and its code availability is unclear, so none of these is a decision.

### G1. Source of record
Are original traces (conversations, review threads, decisions, recap output) kept as the source of record, with
every index and graph rebuilt from them? *Suggestion:* yes. Then a broken index never loses knowledge, and it
fits C5 and the provenance rule in D2.
**Answer:**

### G2. Memory state
Should each decision or fact carry a state (Active, Superseded, Archived, Deleted)? Who sets it, and does a newer
decision mark an older one Superseded on its own? *Suggestion:* a newer decision proposes Superseded through the
reviewed change (D-06); nothing is marked by the agent alone. Links to D5 (conflicts).
**Answer:**

### G3. What may delete a memory?
*Suggestion:* only a request from you or a retention rule in E6; never a timer alone, because an old decision can
still matter. Does a deletion also remove its derived index entries?
**Answer:**

### G4. Link to AOI's code entities
Should AKAI link decisions to code entities that AOI maps (for example `<alias>:<file>:<symbol>`), so a question
"why does X work this way" gets the decision and the code evidence together? If yes, A7's stable id must be
the same as AOI's alias and path.
**Answer:**

### G5. Test Zero-Mem before adopting it?
*Suggestion:* yes, on a copy of akame's own journal and decisions, after reading the paper and checking the
code licence (see [07-reference-zero-mem.md](07-reference-zero-mem.md), "To verify"). Adopt only what beats the
plain approach on F7's check. Agree?
**Answer:**
