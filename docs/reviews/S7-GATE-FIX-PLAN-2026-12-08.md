# S7：质量门控问题的修改方案（待批准，未实施）

> 前置诊断见 [S7-GATE-HARM-ANALYSIS-2026-12-08.md](S7-GATE-HARM-ANALYSIS-2026-12-08.md)。
> 本文档只给方案，**不改任何已批准机制**；所有改动均通过**配置开关默认关闭**实现，保证既有 S6/S7 结果可复现。
> 需要项目负责人批准的项集中在第 6 节。

## 0. 问题与目标（一句话版）

诊断结论有两条并发原因：

| 编号 | 原因 | 证据 |
|---|---|---|
| **R1** | 门控对「泛化性」不起作用：D2=PARTIAL 共 15 次，14 次仍 ACCEPT | `--group C2` 的 D2×决策交叉表 |
| **R2** | 被放行的 Skill 把**实例级命令**固化成文本（87 处引号命令 vs C1 的 0 处），模型照抄后触发 `invalid_action` 立即终止 | `look_at` 重放：C2 非法 5/8，C1 非法 0/8 |

目标（可测量的验收标准）：

| 指标 | 当前 C2 | 目标 |
|---|---|---|
| `look_at_obj_in_light` 成功率 | 0/8 | ≥ 3/8（不低于 C1 的 5/8 的一半） |
| `pick_two_obj_and_place` 成功率 | 0/8 | ≥ 2/8 |
| 全组 `invalid_action` 率 | 27.1%（13/48） | ≤ 23%（不高于 C1） |
| 注入内容中的引号命令数 | 87 | **0** |
| 总体成功率 | 52.1% | ≥ 58.3%（不低于 B） |

## 1. 方案 P0-A：D2 设为阻断维度（治 R1）

### 改动点

| 位置 | 改动 |
|---|---|
| `src/skillevo/evolution_loop.py:1198` `decide_gate` | 新增参数 `blocking_dimensions: tuple[str, ...] = ()` |
| `src/skillevo/evolution_loop.py:1247` `gate_proposal` | 透传该参数 |
| `src/skillevo/evolution_loop.py:209` `S6Settings` | 新增字段 `blocking_dimensions: tuple[Literal["d1","d2","d3","d4","d5"], ...] = ()` |
| `src/skillevo/evolution_loop.py` `LearningSession._gate` | 传入 `self.settings.blocking_dimensions` |
| `configs/s7-experiment*.yaml` | 新增 `blocking_dimensions: [d2]` |

### 判定逻辑（插在现有 `pass_count` 判断之前）

```python
# 阻断维度：即使整体 PASS 数达标，也必须在修订后全 PASS
blocked = [
    key for key in blocking_dimensions
    if getattr(l2, key).status != "PASS"
]
if blocked:
    # 已有不可修复 FAIL 的情况已在上面 REJECT，这里只处理 PARTIAL / 可修复 FAIL
    return "REQUEST_REVISION" if revision_attempt == 0 else "REJECT"
```

- 默认 `()` → 现有 `tests/test_s6_gate.py` 的 34 项测试与 D028 的既有权衡**完全不变**。
- 只在 S7 实验配置里开启，属"实验参数"，不改变 S6 的默认契约。
- `l2_pass_threshold` 保留：D2 阻断生效后，阈值只决定"非阻断维度"的宽容度，建议维持 3。

### 兼容性与测试

- 兼容：默认空元组，`S6Settings` 的其他字段不变；旧配置无需修改。
- 新增测试（`tests/test_s6_gate.py`）：
  1. `blocking_dimensions=("d2",)` + D2=PARTIAL + 其余全 PASS + 首轮 → `REQUEST_REVISION`；
  2. 同上但 `revision_attempt=1` → `REJECT`；
  3. `blocking_dimensions=()` + 场景同 1 → 仍 `ACCEPT`（回归保护）；
  4. 非法维度名（如 `"d6"`）→ `ValidationError`。

### 风险与代价

- **吞吐下降**：更多提案进入修订，单任务请求数上升（预算 12 次/任务不变，可能更早触发 `BUDGET_EXHAUSTED`）。需在复跑时统计 `REQUEST_REVISION` 次数与暂停率；若暂停率 > 20%，回到第 6 节讨论是否放宽预算（**这属于已批准参数，需单独批准**）。
- 若 D2 判定本身不稳定（真实 Reviewer 在 D2 上 PARTIAL 达 54%），阻断可能导致大量提案被拒 → 这一风险只能在复跑中观测。

## 2. 方案 P0-B：禁止实例级命令字面量（治 R2，核心）

### 关键决策：不改 Schema（避免快照 digest 全体失效）

`SkillSnapshot.digest`（`src/skillevo/skill.py:81`）是对 `skill.model_dump(mode="json")` 的规范化 SHA-256。**新增任何字段都会让 `skills/seed-v1` 及所有历史快照的 digest 变化**，导致 `load_snapshot` 校验失败、S6 会话不可复现。

因此**不给 `Skill` 加 `examples` 字段**，改为在 L0 直接禁止该类文本进入 `procedure/pitfalls/description`。

### 校验规则（已用真实数据验证零误伤）

```python
# src/skillevo/evolution_loop.py 内新增常量
_INSTANCE_COMMAND = re.compile(
    r"""['"][^'"]{0,60}\b(go to|take|move|examine|use|open|close|put)\b[^'"]{0,60}['"]""",
    re.IGNORECASE,
)
```

在 `validate_l0`（`evolution_loop.py:778`）末尾，对 `proposal.skill_draft` 的合并文本加一条规则：

```python
text = " ".join([draft.description, *draft.procedure, *draft.applicable_conditions, *draft.pitfalls])
match = _INSTANCE_COMMAND.search(text)
if match:
    issues.append(_issue(
        "SKILL_INSTANCE_COMMAND",
        f"skill_draft 含实例级命令字面量：{match.group(0)[:60]}；改为原则描述",
        field="skill_draft",
    ))
```

**实测区分度**（对三份真实 Skill 集合跑该正则）：

| 语料 | Skill 数 | 命中 |
|---|---|---|
| `skills/seed-v1`（人工种子） | 5 | **0** |
| C1 最终快照（重放 8/8 合法） | 6 | **0** |
| C2 最终快照（重放 5/8 非法） | 6 | **87** |

即该规则在已知"好"语料上零误伤，在已知"坏"语料上全命中。若希望更宽松（允许 `'go to <receptacle>'` 这类占位符模板），可改用变体 V3（只拦无占位符者，C2 命中 43）。**建议先用 V1 严格版**。

### 配套：提示词与修复消息（`PROPOSAL_PROMPT_VERSION` v5 → v6）

在 `GENERATOR_SYSTEM`（`evolution_loop.py:~104`）加入：

```
procedure, applicable_conditions and pitfalls must state PRINCIPLES only.
Never include concrete instance commands or quoted action strings such as
'go to desk 1' or 'examine mug 3'; object instances and receptacle numbers
change between rooms and copied commands are rejected by the validator.
Write "navigate to the receptacle holding the target" instead of "go to desk 1",
and "pick up the target object" instead of "take mug 3 from countertop 1".
```

`_REPAIR_RULES` 同步加同一句，让格式修复能定向纠正（该 issue 走 `format_repairs` 一次）。

### 兼容性与测试

- 兼容：L0 新增 issue 码 `SKILL_INSTANCE_COMMAND`；`L0Result.issues` 结构不变（`L0Issue` 已有 `code/message/field`）。
- **默认行为**：与 P0-A 一样用开关控制 —— `S6Settings.forbid_instance_commands: bool = False`。开启时才追加该 issue，避免影响历史 S6 黄金案例与 34 项 gate 测试。
- 新增测试（`tests/test_s6_proposal.py`）：
  1. 含 `'go to desk 1'` 的草稿 → L0 issues 含 `SKILL_INSTANCE_COMMAND`（开关开）；
  2. 开关关 → 同草稿通过（回归保护）；
  3. 纯原则描述（seed-v1 原文）→ 通过（防误伤，直接复用 seed 文本做语料）；
  4. 提示词包含 `PRINCIPLES only` 与示例反例（提示词契约测试）。

### 预期效果

直接消除 87 处危害源；`look_at` 的重放非法率应从 5/8 降到 0–1/8。

## 3. 方案 P1-A：`invalid_action` 允许一次纠正（可选，改动 S4 语义）

现状：`src/skillevo/agent.py:157-159`，动作不合法即 `failed("invalid_action", "action_not_admissible")` 并终止整关。

方案（默认关闭）：`AgentLoop.__init__` 增加 `max_invalid_action_retries: int = 0`。

- 当 `max_invalid_action_retries > 0` 且动作非法时：向同一 run 追加一条 user 纠正消息（列出必须逐字选择的 `admissible_actions` 前 N 项），重试；重试次数耗尽才终止。
- 记录口径：`StepRecord` 不新增字段，重试的 `usage` 累加到该 step（`total_usage` 已按 step 汇总）；`finish_reason`/`response_model_id` 取最后一次。
- **代价**：改动 S4 已验收语义（33+ 项测试、`contracts.py` 的 `TerminationReason` 语义"一次非法动作即终止"）。需在 `ARCHITECTURE.md` 第 5.3 节与 `DECISIONS` 记录；需重跑 S4 回归。
- **建议**：放在 P0 之后单独评估；若 P0-B 已能消除危害，可不做。

## 4. 方案 P1-B：给 Reviewer 提供同类型多房间证据（可选，治 D2 判定质量）

- 在 `run_l2`（`evolution_loop.py:1112`）的 payload（`evolution_loop.py:1143`）中新增 `same_type_runs`：从**已提交历史**中挑 2–3 条同 `task_type`、不同 `task_id` 的 TaskRun/Experience 摘要。
- 由 `LearningSession` 在构造 `ProposalContext` 时聚合（`_source_sets` 已有类似逻辑，`evolution_loop.py` 内）。
- 约束：只允许已提交历史（不泄漏未来任务）；体积上限建议 3 条 × 精简字段（只给 `task_id`、`result`、`steps[].action`）。
- 预期：D2 的判断从"只看单条证据"变为"跨房间可比"，PARTIAL 的含义更精准。
- 风险：payload 变大（当前 generator 输入已达 26KB），可能推高成本与格式失败率 → 需在同一轮实验里监控 `UPDATE_ERROR`。
- 同样用开关：`S6Settings.reviewer_cross_room_evidence: bool = False`。

## 5. 实验矩阵：用 2×2 消融把两个原因分开

当前已有 {open style} × {naive, gated} 两格，补齐另外两格即可构成四格：

| 组 | skill_style | gate | blocking_d2 | 用途 | 已有结果 |
|---|---|---|---|---|---|
| C1 | open | naive | — | 现状基线 | 64.6% |
| C2 | open | gated | 否 | 现状门控 | 52.1% |
| **C3** | principles | naive | — | 隔离"文本风格"单独效果 | 待跑 |
| **C4** | principles | gated | 是 | 修好后的门控 | 待跑 |

判读方式：

- `C1 → C3`：文本风格的影响（预期 `invalid_action` 显著下降）。
- `C2 → C4`：修复后门控是否翻正。
- `C3 vs C4`：在**风格固定**的条件下，门控到底有没有价值（这才是"质量门控是否有效"的干净答案）。

每组 36 关学习 + 48 关评估，与现有口径完全一致；预算与时长同前（单组约 50 分钟）。

## 6. 需要批准的事项（逐条）

| # | 事项 | 为什么需要批准 |
|---|---|---|
| 1 | 新增 `blocking_dimensions` 配置并在实验组开启 `[d2]` | 改变 Gate 决策表语义（虽默认关闭） |
| 2 | 新增 `forbid_instance_commands` 校验 + L0 新 issue 码 | 新增 L0 规则 |
| 3 | 提示词 v5 → v6（禁止实例命令） | 触及 D028「不随意调 Prompt」的约束，需说明这是新发现的格式/风格规则而非指标调参 |
| 4 | 是否允许把 `format_repairs` 从 1 提到 2 | 已由 `test_config_cannot_raise_approved_caps` 锁定，需显式批准；否则新规则只能靠"一次修复" |
| 5 | P1-A（invalid_action 可恢复）是否要做 | 改 S4 已验收语义 |
| 6 | P1-B（Reviewer 多房间证据）是否要做 | 改 L2 输入契约与成本 |
| 7 | 新增两组实验（C3/C4）的 API 预算 | 真实调用授权 |

**未获批前我不会动这些代码。**

## 7. 实施顺序（获批后按小步提交）

| 步骤 | 提交内容 | 验收 |
|---|---|---|
| S1 | `blocking_dimensions` + 4 项测试 | 现有 330 项全过；新增 4 项过 |
| S2 | `forbid_instance_commands` + 4 项测试 | 同上 + seed/C1 零误伤断言 |
| S3 | 提示词 v6 + 提示词契约测试 + 文档同步（`docs/modules/evolution_loop.md`、`docs/modules/skill.md` 说明、`DECISIONS` 新条目） | 同上 |
| S4 | 新增 `configs/s7-experiment-r3.yaml`（开启上述开关） | `--dry-run` 配置校验 |
| S5 | 跑 C3、C4，产出 `logs/s7-r3/` | 结果表 + 图表 |
| S6 | 更新实验记录文档与图表，回填 TASK 005 | 数据与日志一致 |

## 8. 回滚与兼容承诺

- 三个开关默认关闭 → `git revert` 单步即可恢复；历史 C1/C2 结果与 `logs/s7-deepseek-r2` 完全不受影响。
- 不修改 `Skill`/`SkillSnapshot` Schema，不触碰 `seed-v1` digest。
- 不修改 `l2_pass_threshold` 默认值（5）、不修改预算默认值、不修改校准示例配置（保持 v1 预注册口径）。
