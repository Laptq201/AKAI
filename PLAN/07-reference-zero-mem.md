# 07 Reference: Zero-Mem (Zero-Token Memory Operations for LLM Agents)

**Status: reading note. Not a decision.** Nothing in AKAI or AOI depends on this paper yet. Claims below are
the paper's own, unless marked otherwise.

## Source

- **Title:** Zero-Mem: Zero-Token Memory Operations for LLM Agents
- **arXiv:** [2607.29377](https://arxiv.org/abs/2607.29377), posted 31 July 2026, cs.CL (date from a search result; not checked against the PDF)
- **Authors:** Yilin Xiao, Zhehan Zhu, Yujing Zhang, Jin Chen, Zijin Hong, Luyao Zhuang, Qinggang Zhang, Shengyuan Chen, Xiaocao Ouyang, Lingfei Ren, Xiao Huang
- **Affiliations:** The Hong Kong Polytechnic University; School of Computing and Artificial Intelligence, Southwestern University of Finance and Economics; School of Artificial Intelligence, Jilin University
- **Code:** official repo **https://github.com/Zero-Mem/Zero-mem** (checked 2026-11-30 via a fetch, not a clone). About 325 stars, 3 commits. README says "Code is released" on 2026-10-26. Top level: `src/` (ZeroMem.py, indexing.py, embedding_store.py, ner.py, retrieval.py, evidence.py, reader.py, answer_calibration.py and others), `run.py`, `requirements.txt`, `assets/`. Needs spaCy `en_core_web_trf` and `BAAI/bge-m3`. Example runs use LoCoMo and HotpotQA.
- **Earlier wrong URL:** `TheMoon0815/Zero-mem` returned 404 on 2026-11-30. Do not use it.
- **Licence:** the repo shows **no LICENSE file**. Under default copyright, code without a licence cannot be copied or redistributed. Reading it to understand the method is fine. The paper is **CC BY-NC-SA 4.0** (non-commercial). Both points matter if AKAI is commercial.
- **Not verified:** whether the code matches the paper, the BM25 part, and the last commit date. None of `src/` was read.
- **Secondary coverage read:** [Hackster](https://www.hackster.io/news/long-term-ai-memory-with-zero-token-overhead-3fc55de804de), [Emergent Mind](https://www.emergentmind.com/papers/2607.29377), [Robotics Center](https://www.roboticscenter.ai/research/papers/zero-mem-zero-token-memory-operations-for-llm-agents-2607)

## Core idea

Memory operations (create, update, organize, retrieve) run without an LLM. Only the final answer uses an LLM.

- **Source of record:** original interaction traces, kept as they happened.
- **Entity-Context Graph:** links entities and contexts across conversations. Entities are found with
  conventional NER, not an LLM (per Hackster).
- **Temporal Hierarchy:** session → message structure, so retrieval can return the context around a hit.
- **Retrieval:** BM25 plus BGE-M3 dense embeddings (per Hackster). An encoder is still used.
- **Evidence Fusion, Evidence Closure, Deterministic Calibration:** combine both views and filter conflicting
  evidence before one reader call.

## Numbers (reported)

| Method | Total memory-op time | Per query | Memory-op tokens |
|---|---:|---:|---:|
| SimpleMem | 8,365.38 s | 5.43 s | 14,096,246 |
| LightMem | 788.76 s | 0.51 s | 877,086 |
| GAM | 9,237.25 s | 6.00 s | 28,570,674 |
| Zero-Mem | 334.77 s | 0.22 s | 0 |

- **Checked 2026-11-29 against the paper's HTML (arXiv v1):** the table above matches the paper's Table 2 (LoCoMo, GPT-4o-mini). The 57.6% reduction is against LightMem (788.76 s → 334.77 s), and the abstract states it.
- **Also in the paper, not in the first table:** F1 on LoCoMo is **59.15** for Zero-Mem, against 53.75 for GAM, 48.02 for SimpleMem and 38.44 for LightMem. On HotpotQA it is 72.07 (56K context), 66.43 (224K), 65.04 (448K), against GAM 63.22 / 64.56 / 59.81. So the 66.43 number is the 224K setting, not a headline.
- **Still unverified:** the "4 concurrent threads" benchmark setup. The Top-K and appendix details were read from a model-extracted summary, not verbatim.
- **Caveat on the baselines:** the paper's own Table 2 shows Zero-Mem also has the best F1, not only the lowest cost. That is the paper's claim, not an independent test.
- **Caveat:** "zero token" counts LLM tokens for memory operations only. The encoder runs, and the reader LLM is used for the answer.

## Reading notes on design

1. **Separate retrieval from reasoning.** Memory finds evidence; the LLM only reasons over it.
2. **Keep the evidence.** Summaries lose detail over repeated compaction; original traces do not.
3. **Information is not truth.** Preserved evidence can still give an outdated answer when a decision changed
   (DINOv2 → MobileCLIP → DINOv2). Retrieval consistency is not truth consistency. A state layer is needed on
   top of retrieval.
4. **Lifecycle is not solved by retrieval.** A proposal from a related pasted analysis: states Active,
   Superseded, Archived, Deleted; deletion decided by policy, not TTL alone; rebuild derived indexes from the
   source of record. This is a proposal, not from the paper.

## Where it fits

- **AOI:** Not a fit for the memory layer. AOI answers from code only, and its generated facts are caches. Zero-Mem's
  retrieval ideas may help AOI's routing, but the rule "no note-based answers" still applies.
- **AKAI:** The likely home. Decisions, conflicts, recap and lint are the state and lifecycle problems this paper
  does not solve. Possible use: the entity graph links AOI's code entities (with `file:line` evidence) to AKAI's
  decisions and conversations; the temporal hierarchy holds the original traces.
- **Risk:** adopting it before AKAI's schema exists repeats the mistake that P-2 in AOI warns about.

## Questions this raises (for AKAI, not yet asked)

- Does AKAI keep original traces (conversations, MR threads, decisions) as the source of record?
- Is a memory state (Active / Superseded / Archived / Deleted) needed, and who sets it: the user, a rule or a lint?
- Is Zero-Mem, or its retrieval ideas, a candidate for AKAI's retrieval layer? Test it on akame's own history first.
- Does AKAI need an entity graph that links to AOI's code graph, and what ID joins them?

## To verify before any decision

- Check whether the repository at the URL above exists and has code. If it does, check its licence before use.
- The paper's licence is CC BY-NC-SA 4.0 (non-commercial, share-alike). If AKAI is commercial, the licence matters even for re-implementing the method's code. Ideas are not covered by the licence; code is.
- Run a small test on akame's journal/decision files (not on live data). Only after the code is released or a re-implementation is written.

## Setup for AKAI: assessment (2026-11-29)

- **Direct setup now: not possible.** The code is not released per the paper, so there is nothing to install.
- **Re-implementation: possible but heavy.** It needs BM25, BGE-M3 embeddings (a model download), NER, and the graph and temporal-hierarchy logic. The paper gives no pseudo-code in the parts read.
- **Fit: not yet.** Zero-Mem solves retrieval cost, not AKAI's main problems (decisions, conflicts, lifecycle). Those still come first in [05-roadmap.md](05-roadmap.md). The earliest useful step is a cheap baseline: BM25 over AKAI's source-of-record traces, measured on the F7 check. Zero-Mem is a later comparison.
- **Blocked on:** D-01 and D-02 in [04-decisions.md](04-decisions.md), and on G1 in [06-questions.md](06-questions.md).
