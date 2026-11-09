# skillevo.experience_store

## 1. 职责

Experience 的本地持久化：一行一条 JSON（JSONL），按 `experience_id` 去重，读取时校验版本与必需字段，遇到损坏行报告文件名与行号。

- 只做存储，不做分析；不依赖检索或 Agent。
- 单文件逻辑追加，先校验已有记录、写入临时文件再原子替换；假定同一文件只有一个写进程（实验脚本串行运行）。
- 不写日志、不输出密钥；路径由调用方给出，仓库内使用相对路径。

## 2. 数据结构

磁盘布局：

```text
<root>/
  experiences.jsonl    # 每行一个 Experience JSON，UTF-8，LF 结尾
```

- 行内字段与 `skillevo.experience.Experience` 完全一致，额外不写任何私有字段。
- `experience_id` 在文件内唯一；重复追加会被拒绝，不覆盖旧记录。
- 读取时跳过空行；非空但无法解析、版本不符或缺字段的行视为损坏。
- 追加兼容末行无换行的合法文件；临时文件刷盘或发布失败时保留原文件。每次追加为 O(n) 读写，适用于当前小型串行经验库。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `ExperienceStoreError` | 存储层异常基类 | — | — | 继承 `RuntimeError` |
| `DuplicateExperienceError` | 重复 `experience_id` | — | — | 继承 `ExperienceStoreError` |
| `CorruptExperienceError` | 损坏行/版本不符/缺字段 | — | — | 继承 `ExperienceStoreError`，带 `path`、`line_number` |
| `ExperienceStore` | 绑定一个存储根目录 | `root: Path` | 实例 | — |
| `ExperienceStore.append` | 追加一条并去重 | `experience: Experience` | `Path`（写入文件） | `DuplicateExperienceError`；`ExperienceStoreError`（IO 失败） |
| `ExperienceStore.read_all` | 读取全部记录 | — | `tuple[Experience, ...]` | `CorruptExperienceError` |
| `ExperienceStore.get` | 按 ID 取一条 | `experience_id: str` | `Experience \| None` | `CorruptExperienceError` |
| `ExperienceStore.contains` | 是否存在 | `experience_id: str` | `bool` | `CorruptExperienceError` |
| `read_experiences` | 读取任意 JSONL 文件 | `path: Path` | `tuple[Experience, ...]` | `CorruptExperienceError`；`FileNotFoundError` |
| `write_experiences` | 原子写入整个文件 | `path: Path`；`experiences: Iterable[Experience]` | `Path` | `DuplicateExperienceError`；`ExperienceStoreError` |

`write_experiences` 用于测试夹具和从其他来源整批导入；正常追加用 `ExperienceStore.append`。

## 4. 最小可运行示例

```python
from pathlib import Path

from skillevo.experience import build_experience
from skillevo.experience_store import ExperienceStore
from skillevo.runlog import read_task_runs

store = ExperienceStore(Path("data/s5/experiences"))
for run in read_task_runs(Path("logs/s4")):
    if not store.contains(f"exp:{run.run_id}"):
        store.append(build_experience(run))

print(len(store.read_all()))
```
