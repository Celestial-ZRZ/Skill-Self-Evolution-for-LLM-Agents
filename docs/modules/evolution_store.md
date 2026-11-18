# skillevo.evolution_store

## 1. 职责

S6 会话目录的持久化：创建/打开独立会话，维护 Active 指针、检查点、历史索引与运行溯源侧车。

- 每个会话一个目录，互不共享可变状态；种子快照内容只读共享。
- 所有 JSON/JSONL 写入使用临时文件 + `os.replace`；运行期假定单写者。
- 跨进程互斥、PREPARE/COMMIT/RECOVER 与崩溃恢复由 T6.5/T6.7 继续实现；本模块当前在打开时做严格一致性校验，不一致即拒绝。
- 不修改 S5 `skills/seed-v1` 或历史快照；快照校验复用 `skillevo.skill_store.load_snapshot`。

会话目录布局：

```text
<session_root>/<session_id>/
  session.json       库来源（seed/empty，human_seed 标记，种子 ID/digest/目录）
  active.json        当前 Active 指针（空库时快照字段为空）
  checkpoint.json    任务序号、已处理任务实例、Active 摘要、pending_prepare
  history.jsonl      已提交任务历史（HistoryEntry）
  provenance.jsonl   每任务运行溯源（RunProvenance）
  updates.jsonl      演化事件（EvolutionRecord）
  snapshots/<id>/    本会话不可变快照：manifest.json、skills.jsonl、s6_meta.json
  .session.lock      单写者 fcntl 锁文件
```

相对路径默认按 `Path.cwd()` 解析；从仓库根目录运行。种子会话的 `seed_snapshot_dir` 可使用相对路径，加载时按 `snapshot_base` 解析，但文件中保存原始相对路径。会话内快照的指针形式为 `session:snapshots/<snapshot_id>`；`_snapshot_path` 会把它解析到当前会话目录。

## 2. 数据结构

`SessionStore` 绑定一个 `root/session_id`，公开的属性与方法：

| 名字 | 类型 | 说明 |
|---|---|---|
| `root` | `Path` | 会话根目录 |
| `session_id` | `str` | 已校验的会话标识 |
| `session_dir` | `Path` | `root / session_id` |
| `snapshots_dir` | `Path` | `session_dir / "snapshots"` |
| `metadata()` | `SessionMetadata` | 库来源与种子信息 |
| `active()` | `ActivePointer` | 当前 Active 指针 |
| `checkpoint()` | `SessionCheckpoint` | 当前检查点 |
| `load_active_snapshot()` | `SkillSnapshot \| None` | 加载并校验 Active 快照；空库返回 `None` |
| `read_history(max_task_sequence=None)` | `tuple[HistoryEntry, ...]` | 读取严格递增的历史；可按序号截断 |
| `read_provenance()` | `tuple[RunProvenance, ...]` | 读取并校验唯一性 |
| `append_history(entry)` | `SessionCheckpoint` | 追加历史并推进检查点 |
| `write_provenance(provenance)` | `Path` | 追加一条溯源记录 |
| `session_lock()` | 上下文管理器 | 非阻塞 fcntl 单写者锁；冲突抛 `SessionStoreError` |
| `write_checkpoint(checkpoint)` | `None` | 原子写入检查点（PREPARE 写 pending） |
| `read_updates()` | `tuple[EvolutionRecord, ...]` | 读取演化事件并校验 event_id 唯一 |
| `append_update(record)` | `Path` | 原子追加演化事件 |
| `stage_snapshot(snapshot, meta)` | `Path` | 在隐藏暂存目录写出完整快照与 `s6_meta.json` |
| `publish_snapshot(staging, id, ...)` | `Path` | 原子发布不可变快照；同 update_id 内容幂等复用 |
| `read_snapshot_meta(id)` | `SnapshotMeta` | 读取快照侧车 |
| `load_session_snapshot(id)` | `SkillSnapshot` | 加载会话内快照并核对侧车 ID |
| `commit_active(active, checkpoint)` | `None` | 先写 active（逻辑提交点），再写 checkpoint |
| `snapshot_pointer(id)` | `str` | 生成 `session:snapshots/<id>` 指针 |

`SessionStoreError` 表示目录缺失、文件损坏、会话不匹配或检查点/历史不一致。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `SessionStore` | 会话存储入口 | `root: Path`；`session_id: str`；`snapshot_base: Path \| None` | 实例 | `ValueError`（非法 session_id） |
| `SessionStore.create` | 创建会话 | `root`；`session_id`；`library_mode: "seed" \| "empty"`；`seed_snapshot_dir: Path \| None`；`snapshot_base` | `SessionStore` | `ValueError`；`SessionStoreError`；`SnapshotMismatchError` |
| `SessionStore.open` | 打开并交叉校验会话 | `root`；`session_id`；`snapshot_base` | `SessionStore` | `FileNotFoundError`；`SessionStoreError` |
| `SessionStore.load_active_snapshot` | 校验并加载 Active 快照 | — | `SkillSnapshot \| None` | `SessionStoreError` |
| `SessionStore.read_history` | 读取历史索引 | `max_task_sequence: int \| None` | `tuple[HistoryEntry, ...]` | `ValueError`；`SessionStoreError` |
| `SessionStore.append_history` | 追加历史 | `entry: HistoryEntry` | `SessionCheckpoint` | `TypeError`；`SessionStoreError` |
| `SessionStore.write_provenance` | 追加运行溯源 | `provenance: RunProvenance` | `Path` | `TypeError`；`SessionStoreError` |
| `SessionStoreError` | 会话存储异常 | — | — | — |

创建会话时按“先历史/溯源、后元数据/指针/检查点”的顺序写入；打开时校验：

1. 三个会话文件的 `session_id` 一致；
2. `active.json` 与 `checkpoint.json` 的 Active 字段一致；
3. Active 快照的 ID 与 digest 和指针一致；
4. 历史序号严格递增，且与检查点的最大序号、`next_task_sequence`、已处理任务实例集合一致；
5. 溯源记录的 `experience_id`/`run_id` 唯一。

当前 `append_history` 要求 `entry.task_sequence == checkpoint.next_task_sequence`；历史检查点的自动修复仍留给 T6.7。快照的 PREPARE/COMMIT/RECOVER 状态判定由 `SkillUpdater` 负责；本模块只提供原子原语。

快照发布先写完整暂存目录，再 `os.replace` 为最终目录，并对父目录 `fsync`；已存在同 `update_id` 且摘要一致的快照视为幂等复用。`commit_active` 的 active 写入是逻辑提交点，checkpoint 紧随其后；两者之间的崩溃由 `SkillUpdater.recover` 判定。`session_lock` 依赖 POSIX `fcntl`，Windows 宿主机需在 WSL/Linux 运行。

## 4. 最小可运行示例

```python
from pathlib import Path

from skillevo.evolution_store import SessionStore

root = Path("data/s6/sessions")
store = SessionStore.create(
    root, "demo", library_mode="seed", seed_snapshot_dir=Path("skills/seed-v1"),
)
print(store.active().snapshot_id, store.checkpoint().next_task_sequence)

reopened = SessionStore.open(root, "demo")
print(reopened.load_active_snapshot().skill_count)
```
