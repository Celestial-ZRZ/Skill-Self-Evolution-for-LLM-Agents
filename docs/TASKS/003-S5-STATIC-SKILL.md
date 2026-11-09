# TASK 003 — S5 Experience、Skill Library 与静态 Skill

> **状态：In Review**（2026-11-09 提交审查）。主负责人：蒋豪。TASK 002 已验收并合并 main，前置条件满足。实现与验证记录见第 7 节，分支 `feat/s5-static-skill` 已推送；按负责人要求**不合并 main**，等待同伴审查。

## 1. 基本信息（项目负责人维护）

- 对应阶段：S5；主负责人：**蒋豪**。
- 推荐分支：`feat/s5-static-skill`；从最新 `main` 新建。
- 前置依赖：S4 已交付稳定的 `TaskSpec`、`StepRecord`、`TaskRun`、JSONL 原始轨迹、可选结构化上下文接口及相应测试。
- 任务状态：In Review（2026-11-09；实施分支 `feat/s5-static-skill` 已推送，按授权不合并 main）。
- 费用边界：默认使用 Mock/已有学习任务轨迹开展开发；任何新增付费 API 调用须先获明确预算授权。

## 2. 目标

将 S4 的**原始事实记录 `TaskRun`**转化为独立、可追溯的 `Experience`，并建立静态 `Skill` 存储、检索、注入及不可变快照机制。实现 **无 Skill 与静态 Skill 两种模式** 的可控运行，为 S6 的自动演化提供稳定的数据和调用接口。

**原则：`TaskRun` ≠ `Experience` ≠ `Skill`。** Experience 的分析性结论必须标注来源和验证状态，不能把 LLM 推测当作环境确认的事实。

## 3. 工作范围（设计已确认，具体实现待批准）

### T5.1 Experience Schema 与持久化

- [ ] 设计 `Experience`：`experience_id`、`run_id`、`task_id`、`dataset_split`、`success`、`summary`、`lessons`、`analysis_source`、`verification_status` 等字段。
- [ ] 通过 `run_id` 可追溯到原始 `TaskRun`，不复制或覆盖完整原始动作轨迹。
- [ ] 明确环境观测事实、规则派生事实、模型推测的区别；失败反思默认不可视为已验证原因。
- [ ] 使用 JSON/JSONL 保存和加载，添加格式/ID/空数据/损坏数据等必要测试。

### T5.2 Skill Schema、存储与版本

- [ ] `Skill` 至少包括 `skill_id`、`skill_name`、`description`、`applicable_conditions`、`procedure`、`source_experience_ids`、`version`、`status`；可含 pitfalls 和其他扩展字段。
- [ ] Skill 描述通用可复用策略，避免硬编码 ALFWorld 场景中的具体对象编号。
- [ ] 设计稳定的 ID/版本、来源追溯及只读的 `SkillSnapshot`；快照标识能够固定**具体 Skill 版本集合**。
- [ ] 支持按配置加载指定快照，运行时保证原始快照不被更新；为 S6 留出候选与版本扩展点，不在 S5 实施动态演化。

### T5.3 确定性 Skill 检索与注入

- [ ] 初版采用任务目标文本和可用任务类型信息的关键词匹配/排序，不要求向量数据库或 Embedding API。
- [ ] 排序需有确定性 tie-break（如 Skill ID），相同输入、相同快照和相同配置应得相同结果。
- [ ] Top-k 由配置指定，调试默认值可以为 3，但**正式值未确定**。
- [ ] 将检索结果转换为 S4 规定的 `InjectedContext`：包含给 LLM 的 Skill 文本、来源、快照 ID 和实际注入 Skill ID；`TaskRun` 如实记录注入元数据。
- [ ] 保证无 Skill 模式沿用 S4 基线，不受 Skill 库存在与否的影响。

### T5.4 静态快照建立和最小验证

- [ ] 从**学习任务来源**清楚的 Experience 构建一个小型种子 Skill 快照；可采用预先明确的离线整理/人工编写种子用于测试，但需如实标注，不得声称是自动自进化。
- [ ] 验证给定冻结快照可以检索/注入并运行任务；证明**流程可执行**，不要求在 S5 证明大规模成功率提升。
- [ ] 增加数据与接口的 Mock 测试，以及在批准预算范围内的小规模真实环境联调。

## 4. 交给 S6 的公共接口

| 数据或接口 | S5 必须保证 | S6 如何复用 |
|---|---|---|
| `TaskRun` Reader | 正确读取 S4 原始 JSONL 与错误记录 | 读取真实执行证据 |
| `Experience` Store | ID 唯一、run_id 来源可追溯、验证状态明确 | 从经验自动提取候选 |
| `Skill` Store | 结构化 schema、来源、稳定版本、可读写持久化 | 新增/修订 Skill 版本 |
| `SkillSnapshot` | 只读、版本可追溯、可复制为隔离库 | 创建和冻结不同实验组快照 |
| `Retriever` | 可复现 Top-k 排序及上下文渲染 | 检索当前 Active Skill |
| Agent 注入 | 仅通过 S4 `InjectedContext` | 复用执行内核、不修改核心循环 |

## 5. 明确不包含

- 不要求自动把每条新轨迹提取成 Skill，也不实现 LLM 质量门控、ALFWorld 候选对照验证和自主修订/淘汰（留给 S6）。
- 不提前使用正式保留测试集来选 Skill、调检索参数或验证候选。
- 不开展 S7 正式三组实验，不引入不必要的向量数据库、Web UI 或 MCP。

## 6. 验收条件（待项目负责人确认）

- [ ] 能从 S4 的真实或 Mock `TaskRun` 生成/保存/读取可溯源 Experience，保留推测/事实区分。
- [ ] Skill Schema 与版本字段可校验，SkillSnapshot 可冻结和回放，加载快照时不改写库数据。
- [ ] 同任务同快照的关键词检索结果确定可复现，并可配置 Top-k。
- [ ] 通过 `InjectedContext` 在 S4 Agent 上运行静态 Skill 模式；S4 无 Skill 模式保持通过。
- [ ] 用单元测试覆盖脏数据、无匹配 Skill、重复 ID、空快照和失败 TaskRun。
- [ ] 记录 Seed Skill 来源、真实执行结果和限制，不使用保留测试集。
- [ ] 更新 `ARCHITECTURE.md`、`DECISIONS.md`（若更改方案）、`PROGRESS.md` 和 TASK 实施记录；PR 通过其他组员审查并由项目负责人验收合并。

## 7. 实施与验证记录（阶段负责人 / Coding Agent 更新）

| 子任务 | 状态 | 关键实现 / 验证 | Commit |
|---|---|---|---|
| T5.1 Experience | 完成（Mock 验证） | `skillevo.experience` + `experience_store`：确定性派生、`run_id` 追溯、JSONL 去重/脏数据报错；16 项单测 | `c46f42c` |
| T5.2 Skill Store/Snapshot | 完成（Mock 验证） | `skillevo.skill` + `skill_store`：Skill Schema、冻结快照、排序无关 digest、篡改拒绝；25 项单测 | `d16052d` |
| T5.3 Retriever/Injection | 完成（Mock 验证） | `skillevo.retrieval`：关键词打分、确定性 tie-break、Top-k、`InjectedContext` 渲染与零命中兜底；14 项单测 | `41ddc49` |
| T5.4 静态模式验证 | 完成（流程验证） | `skillevo.static_skill` + `configs/s5-static.yaml` + `skills/seed-v1`（人工种子，5 条）+ `scripts/run_static_skill.py`；**真实 ALFWorld train 关卡**以 `mode=static_skill`、快照 `seed-v1`、注入 3 条技能运行并落库；另用回放脚本复现 1 条 `success=true` 案例；容器内 100 项测试全过 | `ab80e17`、`88cd34a`、`67bce51` |

- 模块契约：`docs/modules/` 六个模块四段式文档；`test_module_api.py`（5 项）与 `test_boundaries.py`（4 项）校验 `__all__`、文档、依赖方向。Commit `57b5e28`、`a5fd9fc`。
- 测试命令（宿主机，无需 ALFWorld/Docker）：
  `PYTHONPATH=src python -m unittest tests.test_s5_experience tests.test_s5_skill_store tests.test_s5_retrieval tests.test_s5_static_loop tests.test_module_api tests.test_boundaries`
- 宿主机实测：67 项通过、1 项跳过（日志测试因无 `fcntl`，仅 Linux 可跑）。
- 容器内实测（2026-11-09，Docker Desktop 4.98.0 / Engine 29.9.2 / Linux，Python 3.11.18）：
  `docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests` → **Ran 100 tests, OK（无跳过）**。
- 容器内 S4 基线：`python -m skillevo.baseline` → run_id `645199d0-b688-42aa-a578-4f730ee828b3`，真实 train 关卡 4 步后 `step_limit`，JSONL 已写入 `logs/s4/`。
- 容器内快照自检：`python -m skillevo.static_skill --config configs/s5-static.yaml --check` → `seed-v1`、5 条、`digest=24fecadc…97fc34`。
- 容器内真实静态模式运行（失败案例）：`python scripts/run_static_skill.py` → `run_id=5b961e30-b549-4f33-8459-c70fcf00d85a`，`mode=static_skill`，`skill_snapshot_id=seed-v1`，注入 `alfworld-place-object / alfworld-locate-object / alfworld-take-object`，真实 train 关卡 4 步后 `step_limit`（Mock 策略，仅证明流程可执行）。日志：`logs/s5/static/<run_id>/run.jsonl`。
- 容器内真实静态模式运行（成功案例，oracle 回放）：`python scripts/run_static_skill.py --script configs/s5-static-success-demo.json` → `run_id=73c48498-8d73-4994-aadc-4b0ce51cb842`，`success=true`、`termination_reason=success`、4 步、`policy=scripted-oracle`。**只证明流水线能产出成功记录，不代表模型能力或 Skill 贡献。**
- 由 3 条真实 TaskRun 生成 3 条 Experience（2 条 `step_limit`、1 条 `success`），均 `dataset_split=train`、`analysis_source=rule_derived`、`verification_status=unverified`，落盘 `data/s5/experiences/experiences.jsonl`。
- 已知限制：`skills/seed-v1` 为**人工整理**种子，不是自动演化产物；Top-k 正式值留给 S7；真实关卡静态模式成功率未测。
- Commit：`c46f42c`、`d16052d`、`41ddc49`、`ab80e17`、`a5fd9fc`、`88cd34a`；PR：未创建（按授权不合并 main）。

### 2026-11-09 — 分支建立与状态变更

- 负责人授权：将本任务由 `Draft` 改为 `In Progress`，从最新 `main`（`bdf8bf6`）创建分阶段分支 `feat/s5-static-skill`。
- 本次变更范围：仅任务状态、分支与实施记录；未修改 S4 代码、未新增依赖。
- Git 约束：只向 `origin/feat/s5-static-skill` 推送；未经负责人允许不合并到 `main`，不修改 `main` 内容。
- 下一步：按第 3 节顺序实现 T5.1 → T5.4，每步补测试与接口文档后再提交。

## 8. 最终验收（项目负责人更新）

- 审查者：待指定（建议李子坤或赵睿哲）。
- 审查、测试与验收结果：待审查。证据包 `artifacts/s5-evidence/`（4 次运行、1 成功、3 失败、3 条 Experience、快照 digest）。
- 合并记录：**不合并**（负责人明确要求；仅保留分支与草稿 PR）。
- 草稿 PR 标题：`S5：Experience、静态 Skill 与证据归档`
- 草稿 PR 链接（需人工点击创建，仓库未配置 `gh`）：<https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/compare/main...feat/s5-static-skill?expand=1>

PR 描述草稿：

```text
目标：交付 S5（Experience + 静态 Skill），不修改 S4 已验收代码，不引入新依赖。
内容：Experience/Skill/Snapshot 契约与 JSONL 存储；确定性关键词检索；静态模式服务与真实关卡执行入口；证据归档模块。
验证：容器内 `python -m unittest discover -s tests` → Ran 108 tests, OK（无跳过）；真实 ALFWorld train 关卡 3 次静态运行（2 Mock step_limit + 1 oracle success）；S4 no_skill 基线 1 次；3 条真实 TaskRun → 3 条 Experience；快照 seed-v1 digest 运行前后不变。
证据：`artifacts/s5-evidence/`（summary.json / runs.jsonl / cases.json / experiences.jsonl / snapshot/manifest.json）。
限制：仅 1 个 train 关卡；无真实模型静态运行；成功率统计属 S7；种子 Skill 为人工整理，非自动演化。
合并说明：按负责人要求不合并 main，PR 仅用于审查。
```
- 交给 S6：待填具体 Experience / Skill Schema、Snapshot 规则、Retriever 与调用示例。
