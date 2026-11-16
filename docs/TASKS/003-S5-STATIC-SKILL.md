# TASK 003 — S5 Experience、Skill Library 与静态 Skill

> **当前状态同步（2026-11-16）：TASK 003 Done。** 使用者已确认 S5 验收和 PR 合并；本次刷新远端，核实 [PR #1](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/1) 合并提交 `0d8d50c73eea55c84af01157dc3dcdea90cb8b32` 位于 `origin/main`，包含修复 `bfe27af`、复验文档 `b8a98ee` 和审核推送记录 `35825ff`。主负责人仍为蒋豪。**以下保留 2026-11-09 的历史正文与当时的 In Review 状态，不表示当前仍待合并，也不重写原测试事实。** 本次仅静态核对文档和接口，未重跑业务测试。

> **最新技术验证：R1–R8 已修复并通过审核**（2026-11-09，修复代码截至 `bfe27af`，复验交付版本 `b8a98ee`）。139 项回归与真实训练关卡离线复验通过，见 [修复记录](../reviews/S5-2026-11-09.md#7-后续修复记录)。实际 PR 合并后再标记 Done。

## 1. 基本信息（项目负责人维护）

- 对应阶段：S5；主负责人：**蒋豪**。
- 推荐分支：`feat/s5-static-skill`；从最新 `main` 新建。
- 前置依赖：S4 已交付稳定的 `TaskSpec`、`StepRecord`、`TaskRun`、JSONL 原始轨迹、可选结构化上下文接口及相应测试。
- 任务状态：In Review（2026-11-09；实施分支 `feat/s5-static-skill`，负责人审核通过，修复已推送，待 PR 合并）。
- 费用边界：默认使用 Mock/已有学习任务轨迹开展开发；任何新增付费 API 调用须先获明确预算授权。

## 2. 目标

将 S4 的**原始事实记录 `TaskRun`**转化为独立、可追溯的 `Experience`，并建立静态 `Skill` 存储、检索、注入及不可变快照机制。实现 **无 Skill 与静态 Skill 两种模式** 的可控运行，为 S6 的自动演化提供稳定的数据和调用接口。

**原则：`TaskRun` ≠ `Experience` ≠ `Skill`。** Experience 的分析性结论必须标注来源和验证状态，不能把 LLM 推测当作环境确认的事实。

## 3. 工作范围（已按第 7 节授权实施）

### T5.1 Experience Schema 与持久化

- [x] 设计 `Experience`：`experience_id`、`run_id`、`task_id`、`dataset_split`、`success`、`summary`、`lessons`、`analysis_source`、`verification_status` 等字段。
- [x] 通过 `run_id` 可追溯到原始 `TaskRun`，不复制或覆盖完整原始动作轨迹。
- [x] 明确环境观测事实、规则派生事实、模型推测的区别；失败反思默认不可视为已验证原因。
- [x] 使用 JSON/JSONL 保存和加载，添加格式/ID/空数据/损坏数据等必要测试。

### T5.2 Skill Schema、存储与版本

- [x] `Skill` 至少包括 `skill_id`、`skill_name`、`description`、`applicable_conditions`、`procedure`、`source_experience_ids`、`version`、`status`；可含 pitfalls 和其他扩展字段。
- [x] Skill 描述通用可复用策略，避免硬编码 ALFWorld 场景中的具体对象编号。
- [x] 设计稳定的 ID/版本、来源追溯及只读的 `SkillSnapshot`；快照标识能够固定**具体 Skill 版本集合**。
- [x] 支持按配置加载指定快照，运行时保证原始快照不被更新；为 S6 留出候选与版本扩展点，不在 S5 实施动态演化。

### T5.3 确定性 Skill 检索与注入

- [x] 初版采用任务目标文本和可用任务类型信息的关键词匹配/排序，不要求向量数据库或 Embedding API。
- [x] 排序需有确定性 tie-break（如 Skill ID），相同输入、相同快照和相同配置应得相同结果。
- [x] Top-k 由配置指定，调试默认值可以为 3，但**正式值未确定**。
- [x] 将检索结果转换为 S4 规定的 `InjectedContext`：包含给 LLM 的 Skill 文本、来源、快照 ID 和实际注入 Skill ID；`TaskRun` 如实记录注入元数据。
- [x] 保证无 Skill 模式沿用 S4 基线，不受 Skill 库存在与否的影响。

### T5.4 静态快照建立和最小验证

- [x] 从**学习任务来源**清楚的 Experience 构建一个小型种子 Skill 快照；可采用预先明确的离线整理/人工编写种子用于测试，但需如实标注，不得声称是自动自进化。
- [x] 验证给定冻结快照可以检索/注入并运行任务；证明**流程可执行**，不要求在 S5 证明大规模成功率提升。
- [x] 增加数据与接口的 Mock 测试，以及在批准预算范围内的小规模真实环境联调。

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

## 6. 验收条件（功能审核通过，PR 合并项待完成）

- [x] 能从 S4 的真实或 Mock `TaskRun` 生成/保存/读取可溯源 Experience，保留推测/事实区分。
- [x] Skill Schema 与版本字段可校验，SkillSnapshot 可冻结和回放，加载快照时不改写库数据。
- [x] 同任务同快照的关键词检索结果确定可复现，并可配置 Top-k。
- [x] 通过 `InjectedContext` 在 S4 Agent 上运行静态 Skill 模式；S4 无 Skill 模式保持通过。
- [x] 用单元测试覆盖脏数据、无匹配 Skill、重复 ID、空快照和失败 TaskRun。
- [x] 记录 Seed Skill 来源、真实执行结果和限制，不使用保留测试集。
- [ ] 更新 `ARCHITECTURE.md`、`DECISIONS.md`（若更改方案）、`PROGRESS.md` 和 TASK 实施记录；PR 通过其他组员审查并由项目负责人验收合并。

## 7. 实施与验证记录（阶段负责人 / Coding Agent 更新）

| 子任务 | 状态 | 关键实现 / 验证 | Commit |
|---|---|---|---|
| T5.1 Experience | 修复已验证，负责人审核通过 | `skillevo.experience` + `experience_store`：确定性派生、`run_id` 追溯、JSONL 原子逻辑追加，损坏及写盘失败保护 | `c46f42c`；修复 `a81f808` |
| T5.2 Skill Store/Snapshot | 修复已验证，负责人审核通过 | `skillevo.skill` + `skill_store`：冻结快照、排序无关 digest、严格 Schema 与完整版本集合核验 | `d16052d`；修复 `6f7f191` |
| T5.3 Retriever/Injection | 修复已验证，负责人审核通过 | `skillevo.retrieval`：确定性关键词 Top-k、零命中兜底；注入完整内容须匹配快照，拒绝重复命中 | `41ddc49`；修复 `6f7f191` |
| T5.4 静态模式验证 | 修复已验证，负责人审核通过 | 静态运行复用 S3/S4；CLI 预算与分组优先级正确、故障非零退出；证据关联校验与批次保护；139 项全量回归及三次真实 train 离线运行通过 | 初版 `ab80e17`、`88cd34a`、`67bce51`；修复 `12be531`、`bfe27af` |

以下早期测试与运行记录保留历史事实；最新验证与修复提交见下一小节。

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
- Commit：`c46f42c`、`d16052d`、`41ddc49`、`ab80e17`、`a5fd9fc`、`88cd34a`；当前已核对 PR #1 引用，审查见下，未合并 main。

### 2026-11-09 — 按审查意见修复与复验（交付时记录）

后续负责人审核与推送确认见第 8 节；以下保留修复交付时的证据和状态。

- 使用者授权修复 R1–R8，保持现有范围和分支；不修改 S6 目标或验收标准。
- R3 已实现并验证：缺少末尾 LF 的合法文件可追加，损坏尾行拒绝，临时文件刷盘/发布失败保留原内容。禁网容器 `python -m unittest tests.test_s5_experience tests.test_module_api tests.test_boundaries -v`：29 项通过。
- 全部修复和最终复验明细见 [修复记录](../reviews/S5-2026-11-09.md#7-后续修复记录)。
- R3 修复提交：`a81f808`。R5/R6 已完成实现验证：Skill Schema/版本集合严格校验，渲染核对完整内容且拒绝重复。禁网容器 `python -m unittest tests.test_s5_skill_store tests.test_s5_retrieval tests.test_s5_static_loop tests.test_module_api tests.test_boundaries -v`：57 项通过。
- R5/R6 修复提交：`6f7f191`。R1/R2/R7 已完成实现验证：归档核对 Experience 来源及事实字段、拒绝重复 Run/Experience ID、保护旧证据包。`python -m unittest tests.test_s5_evidence tests.test_module_api tests.test_boundaries -v`：禁网容器 30 项通过；每批导出需使用不存在或为空的目标目录。
- R1/R2/R7 修复提交：`12be531`。R4/R8 已完成实现验证并提交 `bfe27af`：CLI > S5 配置，错误/清理失败有非零退出码及可读日志，原始配置错误值不回显。`python -m unittest tests.test_s5_cli tests.test_s5_static_loop tests.test_s4_runlog -v`：禁网容器 26 项通过；此前一次命令因自动审批额度错误未执行，正常重试后已通过。
- 最终全量：`docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests -v` → **139 项通过、无跳过，7.749s**。比初审新增 31 项回归，S3/S4 与接口边界检查通过。
- 审查脚本现复用正式回归测试，`python docs/reviews/reproduce_s5_review.py` → **8/8 通过**；初始诊断脚本保留在 `d1e0e1d`。修复前的报告与原始日志未覆盖。
- 真实训练关卡离线复验（代码 `bfe27af`）：Mock 默认预算 20 步限步、S5 配置预算 1 步限步、CLI 覆盖 oracle 4 步成功。日志 `logs/s5-fixes/`，3 条对应 Experience 与独立证据包 `artifacts/s5-fixes/evidence/`；归档与原始 Run 完整字段、来源事实、划分及快照清单独立核对通过。完整命令/Run ID 见修复记录。
- 本次 0 次付费请求；未改 S4 内核或 S6 正式目标/验收标准，未 Push 或合并。以上是实现验证，不替代非主要实现者复审及负责人验收。

### 2026-11-09 — 初次技术审查与独立复跑（历史记录）

以下为修复前的初审结论；当前验证结果以上一小节为准。

- 审查提交 `7d771af`；远端 `refs/pull/1/head` 与之相同。当前结论为**需修改后复审**，不是最终验收，也未在 GitHub 提交审批。
- 禁网容器全量回归 **108 项通过、无跳过**。新增审查诊断复现 8 个边界问题，完整输入、实际结果和修复断言见 [审查记录](../reviews/S5-2026-11-09.md)；原诊断脚本可用 `git show d1e0e1d:docs/reviews/reproduce_s5_review.py` 查看。
- R1/R2/R7：证据归档缺少 Experience 来源/划分校验、重复 Run 处理及旧输出隔离；R3：末行无换行的经验文件追加后损坏；R4/R8：CLI 配置覆盖与故障退出码；R5/R6：注入内容及清单版本未与快照严格对应。以上尚未修改产品代码，需补正式测试。
- 新增真实 train 复跑：Mock `ff7b8c92-64b5-44fc-b015-cc58b27d505d`（4 步限步），oracle `ad8b1717-139f-4e86-b11a-22a5212329cf`（4 步成功）。Reader 和元数据断言通过，快照摘要不变，0 次付费调用。证据为 `artifacts/s5-review/current-evidence/`；旧开发证据包未随 Git 提供，不冒充已核验。
- 本次交付为审查资料及文档同步；修复、PR 复审与负责人最终验收仍待执行。

### 2026-11-09 — 分支建立与状态变更

- 负责人授权：将本任务由 `Draft` 改为 `In Progress`，从最新 `main`（`bdf8bf6`）创建分阶段分支 `feat/s5-static-skill`。
- 本次变更范围：仅任务状态、分支与实施记录；未修改 S4 代码、未新增依赖。
- Git 约束：只向 `origin/feat/s5-static-skill` 推送；未经负责人允许不合并到 `main`，不修改 `main` 内容。
- 下一步：按第 3 节顺序实现 T5.1 → T5.4，每步补测试与接口文档后再提交。

## 8. 最终验收（项目负责人更新）

- 审核确认：2026-11-09，使用者明确表示“push吧，审核通过”，确认修复交付版本 `b8a98ee`；此处记录会话中的负责人确认，不代替 GitHub 的审查按钮操作。
- 审查、测试与验收结果：负责人审核通过；R1–R8 修复已通过 139 项回归及离线联调，证据包 `artifacts/s5-fixes/evidence/`，见第 7 节与审查记录。功能及验证项据实勾选，含 PR 合并的最后一项保留待办。
- 推送记录：`git push origin feat/s5-static-skill:feat/s5-static-skill` 成功，远端由 `7d771af` 更新至 `b8a98ee`；本次审核记录另建文档提交，随同一分支推送。
- 合并记录：未合并。使用者在 GitHub 完成 PR 操作后再核对合并版本并标记 Done；本次未授权 Agent 代为合并。
- 草稿 PR 标题：`S5：Experience、静态 Skill 与证据归档`
- PR 链接：[PR #1](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/1)（修复已推送至同一功能分支；GitHub 审批/合并操作由使用者完成）。

PR 描述草稿：

```text
目标：让 S4 TaskRun 可派生为可追溯 Experience，并以冻结 Skill 快照检索、注入、运行和归档，供 S6 接入。
内容：Experience/Skill/Snapshot 契约、JSONL 原子存储、确定性关键词检索、静态运行入口、证据归档。校验经验来源及快照版本/内容，保护旧证据批次；CLI > S5 配置控制预算和分组，执行故障返回非零。S4 内核与依赖保持原状。
验证：禁网容器 `python -m unittest discover -s tests -v` → Ran 139 tests, OK（无跳过）；新增 31 项回归，R1–R8 审查断言 8/8 通过。真实 ALFWorld 单个 train 关卡：Mock 默认 20 步、配置 1 步均限步，oracle 4 步成功；3 条 TaskRun → 3 条 Experience，归档来源核对通过，seed-v1 digest 不变。
证据：`artifacts/s5-fixes/evidence/`（summary.json / runs.jsonl / cases.json / experiences.jsonl / snapshot/manifest.json）；Run ID、复现命令和四个修复提交见 docs/reviews/S5-2026-11-09.md 第 7 节。生成材料被 Git 忽略，需单独提供给评审。
限制：仅 1 个 train 关卡；无真实模型静态运行；成功率统计属 S7；种子 Skill 为人工整理，非自动演化。
审核说明：负责人已于 2026-11-09 确认审核通过，待 GitHub PR 合并；Agent 本次仅按授权推送功能分支。
```
- 交给 S6：具体接口、只读历史要求、Active 过滤和 dynamic mode 边界见 [HANDOFF-S5](../HANDOFF-S5.md)。S5 修复合并后才能接力；S6 已确认先 Mock，真实预算另批，细则见 [讨论稿](../reviews/S6-PLANNING-2026-11-09.md)。
