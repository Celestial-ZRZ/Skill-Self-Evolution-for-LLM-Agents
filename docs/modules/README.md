# 模块公开面索引（S5–S7）

> 本目录是 S5–S7 模块与分析工具的**接口契约**，只写"对外承诺"，不写实现思路。
> 每个模块必须：在源码中声明 `__all__`；在本目录有同名文档；文档的接口表与 `__all__` 双向一致。
> 自动校验见 `tests/test_module_api.py`。

## 分层与依赖方向

```text
core      experience.py, skill.py, evolution.py, taskpool.py
                                                         纯数据契约，只依赖 pydantic 与 S4 contracts
infra     experience_store.py, skill_store.py, evolution_store.py
                                                         JSON/JSONL 持久化、快照冻结与会话目录
domains   retrieval.py, dynamic_skill.py                 确定性检索、动态 Active 视图与历史检索
service   static_skill.py, evidence.py, evolution_loop.py 静态运行、证据归档与 S6 Proposal/L0 服务
```

依赖只能自下而上：`core ← infra ← domains ← service`。
禁止 core 导入 infra/domains/service，禁止任何新模块在导入期依赖 `skillevo.alfworld_env`（需要时在函数内延迟导入）。

## 模块清单

| 模块 | 文档 | 层 | 一句话职责 |
|---|---|---|---|
| `skillevo.experience` | [experience.md](experience.md) | core | 从 S4 `TaskRun` 派生可追溯的 `Experience` |
| `skillevo.skill` | [skill.md](skill.md) | core | `Skill` 结构、版本/状态字段与不可变 `SkillSnapshot` |
| `skillevo.experience_store` | [experience_store.md](experience_store.md) | infra | Experience 的 JSONL 读写、去重与脏数据报错 |
| `skillevo.skill_store` | [skill_store.md](skill_store.md) | infra | 快照目录的保存/加载与摘要校验 |
| `skillevo.retrieval` | [retrieval.md](retrieval.md) | domains | 关键词排序（确定性 tie-break）与 `InjectedContext` 渲染 |
| `skillevo.static_skill` | [static_skill.md](static_skill.md) | service | 静态模式一次性运行，产出 `TaskRun` |
| `skillevo.evidence` | [evidence.md](evidence.md) | service | 汇总运行/经验/快照为可交付证据包 |
| `skillevo.evolution` | [evolution.md](evolution.md) | core | S6 会话、Active、检查点、历史与溯源契约 |
| `skillevo.evolution_store` | [evolution_store.md](evolution_store.md) | infra | 每会话独立目录、Active 指针、检查点、历史与溯源 |
| `skillevo.dynamic_skill` | [dynamic_skill.md](dynamic_skill.md) | domains | 只注入 Active 的动态上下文、运行溯源与历史检索 |
| `skillevo.evolution_loop` | [evolution_loop.md](evolution_loop.md) | service | S6 配置、Proposal 生成、格式修复/重试与共同 L0 |
| `skillevo.api_budget` | [api_budget.md](api_budget.md) | service | S6 三角色共享持久化真实请求/Token/费用预留预算 |
| `scripts.analyze_s7_topk` | [analyze_s7_topk.md](analyze_s7_topk.md) | offline tool | 从逐关记录与冻结快照复算 Top-k 验证门槛、五组首评及两阶段用量 |
| `skillevo.taskpool` | [taskpool.md](taskpool.md) | core | S7 关卡→TaskSpec 与 trial_dir 的任务池数据契约 |
| `scripts.analyze_s7_course` | [analyze_s7_course.md](analyze_s7_course.md) | offline tool | 从课程归档复算配对效率及分角色用量 |
| `scripts.analyze_s7_history` | [analyze_s7_history.md](analyze_s7_history.md) | offline tool | 复算门控历史轮次、实际 L2、技术补跑与分项用量 |
| `scripts.analyze_s7_expansion` | [analyze_s7_expansion.md](analyze_s7_expansion.md) | offline tool | 核验扩样两轮原始证据并复算配对、失败阶段、延迟与成本 |
| `scripts.prepare_s7_expansion` | [prepare_s7_expansion.md](prepare_s7_expansion.md) | offline tool | 固定补实验任务池与文件校验表 |
| `reports.s8.tools.collect` | [collect.md](collect.md) | offline tool | 核验冻结首评并导出 S8 汇总 |
| `reports.s8.tools.charts` | [charts.md](charts.md) | offline tool | 生成答辩用 PNG |
| `reports.s8.tools.paper_figures` | [paper_figures.md](paper_figures.md) | offline tool | 生成论文版图与课程轮房间配对区间 |
| `reports.s8.tools.build_slides` | [build_slides.md](build_slides.md) | offline tool | 生成 17 页答辩 PPT 与同步讲稿 |

## 与 S4 的边界

- S5/S6 只读 S4 的 `TaskRun` 与公共接口（`run_logged_task`、`InjectedContext`），**不修改** `agent.py` / `contracts.py` / `runlog.py`。
- 成功与否以环境反馈 `won` 为准；Experience 的分析性结论必须标注来源与验证状态。
- S5 不实现动态演化：`Skill.status` 的 `candidate/probation/retired` 仅为 S6 预留，S5 只产出 `active` 快照。
- S6 的动态执行只注入冻结快照中的 `status="active"` Skill；`static_skill` / `render_context` 的静态语义保持不变。
