# 系统架构（规划版）

> TASK 001 已通过官方 `AlfredTWEnv` 验证文本交互。入口见 [环境冒烟测试](../tests/test_alfworld_smoke.py)。下列项目模块仍处于设计阶段。

## 1. 目标

构建在 ALFWorld Text-only 环境中可运行、可观测、可复现的 Agent，并让 Skill 的产生、存储、检索、注入、更新和评估能够独立验证。后续可将 Skill 能力暴露给其他 Agent，但本阶段不开发通用服务接口。

## 2. 模块

| 模块 | 职责 | 第一阶段约束 |
|---|---|---|
| Environment Adapter | `reset` / `step` / 任务反馈及成功判定 | 首先适配 ALFWorld Text-only |
| LLM Client | 调用固定模型、记录配置/错误/用量 | 不硬编码模型 ID 和密钥 |
| Agent Loop | 读取观察、模型决策、执行动作、循环直至结束 | 限步数、处理非法动作与超时 |
| Experience Logger | 保存任务、动作、观察、终止状态与反馈 | 结构化 JSONL，不能记录密钥 |
| Skill Library | Skill 持久化、检索和版本信息 | JSON/JSONL 起步 |
| Skill Evolution | 提取、门控、修改/合并/淘汰 | 后续选一个机制重点研究 |
| Experiment Runner | 执行对照组、统计、保存日志 | 模型/任务/预算尽量一致 |

## 3. 数据流

```text
任务 + 初始观察
       │
       ▼
检索 Skill（按实验模式可关闭） ──── Skill Library
       │                              ▲
       ▼                              │
   Agent Loop ── LLM Client         Skill Evolution
       │                              ▲
       ▼                              │
Environment Adapter                  │
       │                              │
       └── 观察 / 动作轨迹 / 成败结果 ── Experience Logger
```

实际实现时需区分“单任务内 Agent Loop”与“跨任务 Skill 演化”。任何来自测试集的信息不得不经声明写回后续测试的技能库。

## 4. 关键解耦约束

- Skill 核心只依赖**通用任务、经验、反馈结构**，不要 import ALFWorld 内部模块。
- Environment Adapter 封装 ALFWorld 的实际调用方法与返回格式；先查官方 API，再实现接口。
- 配置由统一入口加载；日志保存模型、提示词版本、Skill 快照及任务 ID。
- 实验组之间的数据和技能快照必须可隔离，防止前组污染后组。
- AI 编程工具不是实验 Agent，不应直接影响实验评价。

## 5. 后续待设计接口

- 环境对象：`reset()`、`step(action)`、`is_success()` 的精确定义。
- Experience 数据 Schema：任务、动作、观察、分数、终止原因、版本、时间戳。
- Skill Schema：`skill_id`、`skill_name`、`description`、`applicable_conditions`、`procedure`、`source_experience_ids` 等候选字段。
- Retriever 排序、Top-k 与冲突处理。
- Evolution 质量评估与更新门控。

上述字段是设计候选，不是课程强制 Schema；确定后更新 `DECISIONS.md` 和测试。
