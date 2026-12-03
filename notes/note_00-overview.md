---
format: 1
id: note_00-overview
key: project.overview
type: fact
state: active
valid_from: 2026-12-03
created_at: 2026-12-03T00:00:00Z
valid_to: null
supersedes: []
superseded_by: null
authority: doc
sources:
  - doc:README.md@sha256:22a23eea9c62
confidence: 1.0
last_verified: 2026-12-03
verified_by: init
---
AKAI là một governed memory cho project phần mềm: một store (`notes/` + `.akai/`), một contract JSON (`akai/1`), và lint. LLM chỉ là client; tool deterministic, không gọi model ở tier 0 và tier 2, nên hai máy cho cùng answer, citations và caveats.

Store và lint rules là product; skill, MCP server hay CLI chỉ là adapter dùng một lần.
