---
id: note_01
key: akai.interchange_format
type: decision
state: active
valid_from: 2026-12-02
valid_to: null
supersedes: []
superseded_by: null
authority: human
sources:
  - doc:AKAI/PLAN/09-json-contract.md@sha256:7f96474b19f8
  - doc:AKAI/PLAN/04-decisions.md
confidence: 1.0
last_verified: 2026-12-02
verified_by: manual
---
JSON là format duy nhất giữa các tầng: JSONL cho trace, JSON cho contract, Markdown + YAML chỉ cho note người đọc.

Bốn tầng, một parser:

- T1 traces: `*.jsonl`, một object mỗi dòng — engine, `jq` và `git diff` đều đọc được.
- Contract: JSON trên stdout, một object mỗi call (`akai/1`).
- T2 notes: Markdown + YAML frontmatter, vì người sửa bằng tay và `git diff` phải đọc được. Engine parse
  frontmatter thành JSON ngay, không tầng nào phía sau thấy YAML.
- Index: SQLite, rebuild được từ ba thứ trên, không bao giờ là source of truth.

TSV bị bỏ (D-22 sửa D-15): nó là parser thứ hai, quy tắc quote thứ hai, và không chứa được danh sách citation.
Note không lưu dạng JSON vì review sẽ thành cuộc chiến với dấu ngoặc; cũng không dùng database làm store chính
vì sẽ giấu bytes khỏi PR.
