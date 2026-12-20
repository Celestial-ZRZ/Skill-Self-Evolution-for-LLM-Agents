# `scripts.analyze_s7_topk` 接口契约

## 1. 职责

只读复算 Top-k 验证与正式实验。以两份实验身份、检索参数、逐关环境反馈和冻结 Skill 快照为依据，重放确定性检索和上下文渲染。无需 ALFWorld 游戏文件、API Key 或联网。脚本不读取原统计报告作为计算输入。

## 2. 数据结构

输入为 `logs/s7-topk-v1-pilot/`、`logs/s7-topk-v1-main/` 和 `skills/seed-v1/`。脚本读取每个评估组的 `evaluation.json` 和 `run.jsonl`，以及适用的快照和两阶段请求、用量账本。返回字典包含以下字段。

- `validation_gate` 保存 12 关的逐关明细和两项验证门槛。
- `topk_report` 保存五组正式结果、六类成功数与八个配对比较。成功由环境的 `won` 判定。
- `budget` 分开报告输入、输出、请求角色、输入与输出合计预留 Token 及美元预留金额。
- `same_k3_k5_injection` 为 K=3 和 K=5 在同一快照上注入相同有序 Skill 列表的正式任务数。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `analyze_topk` | 复算冻结 Top-k 归档 | `root: Path`，仓库根目录 | 上述字典 | 文件读写失败为 `OSError`，身份、配对、注入或用量不一致为 `ValueError`，缺少字段为 `KeyError`，快照加载失败为 `SkillStoreError` |

## 4. 最小可运行示例

从项目根目录使用已有镜像执行。默认输出 JSON。加上 `--out artifacts/topk-audit` 可在新目录生成两份 JSON、两份 Markdown 和一份预算 JSON。已有目录会触发 `FileExistsError`，可另选空闲名称。

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python scripts/analyze_s7_topk.py
```

在禁网容器中运行 `python -m unittest tests.test_s7_topk_analysis tests.test_s7_topk_plan -q` 可将两份重算 JSON 与归档逐字段比较，并核对选关清单。Markdown 为重新排版的复算件。
