# 08 Direction: combining Zero-Mem and Jev-Mem

**Status: idea. Not a decision.** Nothing here is built or tested. It records a direction worth evaluating,
so it can be compared with the plain approach later. Sources are in [07](07-reference-zero-mem.md) and in the
list at the end.

## The idea in one paragraph

Use Zero-Mem's retrieval design for the source of record and the query path, and Jev-Mem's System-One split for
the write and maintenance path. A small typed decision model (Laya, or a model built on it, or Jev) makes the
frequent small calls, such as "same entity?" or "contradicts?". An LLM is used only to write the final answer.
AKAI adds the layer neither paper has: a state for each fact, and a human decision that supersedes an old one.

## What each source contributes (what is verified)

| Source | Useful for AKAI | Verified | Not covered |
|---|---|---|---|
| Zero-Mem | Keep raw traces as the source of record. Non-LLM entity-context graph and temporal hierarchy. BM25 + BGE-M3 retrieval. Query-time evidence filtering | Table 2 numbers match the paper. Repo exists, no LICENSE file | Lifecycle, supersession, deletion. Only evaluated on LoCoMo and HotpotQA (answering questions about the past) |
| Jev-Mem | System-One control plane for memory typing, relations, routing. Writes keep every observation. Periodic maintenance flags contradiction and obsolescence without deleting evidence (`keep_separate` for contradicting accounts). MIT code | Abstract and Sec. 3 read; code MIT | Supersession marking, versioning, forgetting, deletion: none found in the paper. Evaluated only on LoCoMo |
| Laya | Typed decision model (choice, score, yes/no) that can run locally and be fine-tuned with `laya-train`. Apache-2.0 weights | Model card, repo, fine-tune times in the README | Memory operations, lifecycle. Weak with many options. Its own card says zero-shot is near chance |
| Jev (TypeSafe) | The hosted System-One model that Jev-Mem uses by default | Vendor claims only. Closed, no technical report found | Whether it is the same as Laya is not known |

## The gap AKAI still has to fill

Neither paper handles these. They are the part AKAI is designed around (see [01](01-runtime-design.md) §11–13 and
[06](06-questions.md) section G):

1. **Facts with a state:** `active`, `conflict_open`, `superseded`, `rejected`, `archived`, `deleted` by policy.
2. **Conflicts as records:** one record with an id, the values, the sources, the date opened and its age. A
   human decides; the losing value becomes `superseded` and is kept as history.
3. **Chat as one source among several.** A statement in chat is new evidence. It can conflict with a stored fact,
   and that conflict has to be recorded, not silently merged.
4. **State that changes when the evidence changes:** a commit in the repo can make a copied fact stale, with no
   conversation at all.
5. **The conversation state:** what the user has already decided, so AKAI does not ask again, and does not answer
   with a superseded value.

## Possible architecture (to evaluate, not decided)

- **Evidence layer:** raw traces kept as they happened (chat, MR threads, commits, decisions). Append-only.
- **Retrieval:** Zero-Mem-style, BM25 plus dense embeddings, plus the entity-context graph, built without LLM calls.
- **System-One control plane:** typed decisions (Laya or a model fine-tuned from it) for the frequent small calls:
  same entity, contradicts, stale, needs human. Each output is stored with its probability and the model version.
- **State layer (AKAI's own):** the table of facts with states and transitions. Only a validator or a human moves
  a fact to `active` or `superseded`. An agent may propose, never set.
- **System-Two:** an LLM only for the final answer, given the `active` facts, with superseded ones shown only as history.

## Risks

- **Licences.** Zero-Mem's paper is CC BY-NC-SA 4.0 and its code has no LICENSE. Jev-Mem's code is MIT. Laya's weights
  are Apache-2.0. Reading the papers and writing your own code is the path used so far. Do not copy the Zero-Mem code.
- **Evaluation fit.** Both papers test on LoCoMo. AKAI's data is project knowledge, not chat. A result on LoCoMo
  does not transfer.
- **Vendor numbers.** Speed and accuracy claims for Jev, JEV-27B and others are from their vendors. Measure on AKAI's data.
- **Small training data.** A typed decision model fine-tuned on a few hundred labels can learn the wrong rule.
  Keep a held-out test set from the start.

## To verify before any decision

- Write a small labelled set from AKAI's own material: `docs/conflicts.md`, the `D`, `H`, `A`, `C`, `R` rows in
  akame's facts, and a few chat excerpts. Label each as same/different, contradicts/consistent, stale/current.
- Compare three options on that set: a plain BM25 retrieval baseline, Laya fine-tuned on the labels, and an LLM
  judge. Measure accuracy and how often each is confidently wrong.
- Check Laya's fine-tuning data format in its documentation before labelling. The format decides what to label.

## Open questions

- Does the state layer sit inside the same store as the evidence, or in a separate table? (See [06](06-questions.md) G1, G2.)
- Who may move a fact to `superseded`: a human only, or also a rule with a threshold?
- Is a model fine-tuned on AKAI's own labels allowed by its licence in the way AKAI will use it? (Laya: Apache-2.0.)

## Sources

- Zero-Mem: [arXiv 2607.29377](https://arxiv.org/abs/2607.29377), code [Zero-Mem/Zero-mem](https://github.com/Zero-Mem/Zero-mem)
- Jev-Mem: [arXiv 2609.23986](https://arxiv.org/abs/2609.23986), code [libingzheren/Jev-Mem](https://github.com/libingzheren/Jev-Mem)
- Laya: [model card](https://huggingface.co/convaiinnovations/laya), [NandhaKishorM/laya](https://github.com/NandhaKishorM/laya)
- System-One surveys and benchmarks: [arXiv 2610.33775](https://arxiv.org/abs/2610.33775), [arXiv 2611.15777](https://arxiv.org/pdf/2611.15777)
