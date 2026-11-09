# skillevo.skill_store

## 1. 职责

把 `SkillSnapshot` 冻结到磁盘、再从磁盘原样加载并校验完整性。写入只发生在"构建快照"时；实验运行期只调用 `load_snapshot`，得到的对象不可修改。

- 不负责生成 Skill（S6）、不负责检索（`retrieval`）。
- 加载时重算摘要，并严格核对清单与数据的完整 ID/版本集合；重复、缺项、字段版本不支持或内容不一致均报错。
- 目录内容只依赖文件本身，可在组间复制形成隔离副本。

## 2. 数据结构

```text
<snapshot-dir>/
  manifest.json    # 快照元数据与完整性摘要
  skills.jsonl     # 每行一个 Skill JSON，按 skill_id 升序
```

`manifest.json` 字段：

| 字段 | 类型 | 含义 |
|---|---|---|
| `schema_version` | `str` | 快照格式版本，当前 `"1.0"` |
| `snapshot_id` | `str` | 快照标识 |
| `source` | `str` | 构建来源 |
| `created_at` | `str`（ISO 8601 UTC） | 冻结时间 |
| `skill_count` | `int` | 技能数量 |
| `digest` | `str` | `SkillSnapshot.digest`，加载时校验 |
| `skills` | `list[{skill_id, version}]` | 必须与数据的 ID/版本集合完全一致，顺序可不同，禁止重复与缺项 |

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `SkillStoreError` | 存储层异常基类 | — | — | 继承 `RuntimeError` |
| `SnapshotMismatchError` | 清单与技能文件不一致/摘要不符 | — | — | 继承 `SkillStoreError` |
| `save_snapshot` | 写出快照目录（先写临时目录再替换） | `snapshot: SkillSnapshot`；`directory: Path`；`overwrite: bool = False` | `Path`（快照目录） | `SnapshotMismatchError`（已存在且 `overwrite=False`）；`SkillStoreError`（IO 失败） |
| `load_snapshot` | 读取并校验快照 | `directory: Path` | `SkillSnapshot` | `SnapshotMismatchError`（缺文件、版本不符、摘要不符）；`SkillStoreError`（JSON 解析失败） |

`save_snapshot` 不做内容改写：写入的 `skills.jsonl` 由 `snapshot.skills` 按 `skill_id` 排序生成，`manifest.json` 的 `digest` 直接取 `snapshot.digest`。`overwrite=True` 仅用于重建同一个种子目录，实验运行期禁止调用。

磁盘中的每条 Skill 必须显式携带受支持的 `schema_version="1.0"`；Skill 版本及清单数量为整数，不接受布尔值或字符串的隐式转换。

## 4. 最小可运行示例

```python
from pathlib import Path

from skillevo.skill import build_snapshot
from skillevo.skill_store import load_snapshot, save_snapshot

snapshot = load_snapshot(Path("skills/seed-v1"))
print(snapshot.snapshot_id, snapshot.skill_count, snapshot.digest[:12])

copy_dir = Path("data/s5/snapshots") / snapshot.snapshot_id
save_snapshot(snapshot, copy_dir)          # 组间隔离副本
assert load_snapshot(copy_dir).digest == snapshot.digest
```
