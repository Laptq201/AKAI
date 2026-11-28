# 07 Reference: Zero-Mem (Zero-Token Memory Operations for LLM Agents)

**Status: reading note. Not a decision.** Nothing in AKAI or AOI depends on this paper yet. Claims below are
the paper's own, unless marked otherwise.

## Source

- **Title:** Zero-Mem: Zero-Token Memory Operations for LLM Agents
- **arXiv:** [2607.29377](https://arxiv.org/abs/2607.29377), posted 31 July 2026, cs.CL (date from a search result; not checked against the PDF)
- **Authors:** Yilin Xiao, Zhehan Zhu, Yujing Zhang, Jin Chen, Zijin Hong, Luyao Zhuang, Qinggang Zhang, Shengyuan Chen, Xiaocao Ouyang, Lingfei Ren, Xiao Huang
- **Affiliations:** The Hong Kong Polytechnic University; School of Computing and Artificial Intelligence, Southwestern University of Finance and Economics; School of Artificial Intelligence, Jilin University
- **Code:** a GitHub repository is named in a secondary summary as `Zero-Mem/Zero-mem`. Another summary says code will be released after peer review. **Conflict, not resolved:** check the paper itself before relying on the code.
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

- **Checked:** the 57.6% reduction matches the table against LightMem, the fastest baseline: (788.76 − 334.77) / 788.76 = 57.6%.
- **Not checked:** the table itself (taken from a pasted summary). Benchmark: 4 concurrent threads.
- **Not checked:** F1 figures from a Spanish blog (about 59.15 on LoCoMo, 66.43 on HotpotQA). Only Hackster's "highest F1" claim was confirmed as a claim.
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

- Read the PDF and the Zero-Mem repository (if released): check the table, the F1 numbers, and the encoder cost.
- Check the licence of any code before use.
- Run a small test on akame's journal/decision files (not on live data).
