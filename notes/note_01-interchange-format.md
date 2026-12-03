---
format: 1
id: note_01-interchange-format
key: akai.format.interchange
type: decision
state: active
valid_from: 2026-12-02
created_at: 2026-12-02T00:00:00Z
valid_to: null
supersedes: []
superseded_by: null
authority: human
sources:
  - doc:PLAN/09-json-contract.md@sha256:b5a3ac62a12f
  - doc:PLAN/13-formats.md@sha256:3d6c215ac826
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
