# S6 文档更新清单 — 2026-11-16

> 基线：此前交付的 `Skill-Self-Evolution-for-LLM-Agents-S6-docs-2026-11-12.zip`。本包保留完整原 `docs/` 树；仅补充“同模型生成/评审风险”与 Golden Cases 校准边界。**没有项目源码或真实模型运行结果。**

> 以下“修改 / 新增 / 原样保留”清单描述**原始 11 月 16 日 ZIP 相对 11 月 12 日包**的差异，不是本次相对 main 的提交清单。发布核对已确认原始包 30 个文件完整一致，并按负责人本次授权将 TASK 004 更新为 Ready；相对 main 与原始包的完整文件对照见 [发布记录](reviews/S6-DOCS-PUBLISH-2026-11-16.md)。

## 本次修改

- `docs/ARCHITECTURE.md`
- `docs/DECISIONS.md`
- `docs/PROGRESS.md`
- `docs/S6_CODEX_HANDOFF.md`
- `docs/S6_IMPLEMENTATION_SPEC.md`
- `docs/TASKS/004-S6-SKILL-EVOLUTION.md`
- `docs/reviews/S6-DESIGN-2026-11-12.md`

## 新增

- `docs/S6_REVIEWER_CALIBRATION.md`：角色隔离、Mock 与真实 Reviewer 校准的区别、示例案例、误判观察及升级条件。
- `docs/S6_DOCS_UPDATE_2026-11-16.md`：本变更清单。

## 原样保留（逐字节未改）

- `docs/ENVIRONMENT.md`
- `docs/EXPERIMENT_PLAN.md`
- `docs/HANDOFF-S5.md`
- `docs/PROJECT_REQUIREMENTS.md`
- `docs/ROADMAP.md`
- `docs/TASKS/002-S4-AGENT-LOOP.md`
- `docs/TASKS/003-S5-STATIC-SKILL.md`
- `docs/TASKS/README.md`
- `docs/TASKS/_TEMPLATE.md`
- `docs/TEAM_WORKFLOW.md`
- `docs/modules/README.md`
- `docs/modules/evidence.md`
- `docs/modules/experience.md`
- `docs/modules/experience_store.md`
- `docs/modules/retrieval.md`
- `docs/modules/skill.md`
- `docs/modules/skill_store.md`
- `docs/modules/static_skill.md`
- `docs/reviews/S5-2026-11-09.md`
- `docs/reviews/S6-PLANNING-2026-11-09.md`
- `docs/reviews/reproduce_s5_review.py`

## 使用提示

- 解压后将 `docs/` 合并覆盖项目原 `docs/`；本包不触及仓库根目录或源码。
- `docs/modules/` 仍为 S5 原始接口契约，**全部逐字节保留**；新增 S6 API 在 T6.0 核实真实代码后才写入。
- 原始包生成时 `TASK 004` 为 Draft；发布时在核实前置条件后已按明确授权更新为 Ready，未开始实施。真实 DeepSeek Reviewer 的 Golden Cases 评审不包含在离线零 API 验收中，需另行授权。
