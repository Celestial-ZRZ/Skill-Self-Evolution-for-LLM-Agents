# 四条失败前缀的 ALFWorld 离线回放

这是[质量门控配对分析](S7-COURSE-GATE-ANALYSIS-2026-12-19.md)的机制诊断，不是第二轮模型实验。序号对应[正式逐关表](S7-COURSE-PAIRS-2026-12-15.md)。选取两组结果相反且成功侧有可核验替代动作的例子，检查失败侧的某个中途状态是否仍可在剩余预算下完成。替代后缀事后从对侧成功轨迹人工选取，不根据模型采样，也不让测试反馈进入 Skill 库。

| 首评关卡 | 回放哪组 | 保留前缀 | 原始终局 | 新后缀的关键改动 | 离线终局 |
|---:|---|---:|---|---|---|
| 9 加热杯子 | C1 | 5 步 | 20 步限步 | 到达并打开微波炉后直接 `heat`，再放边桌 | 第 8 步 `won=true` |
| 11 灯光看盒子 | C2 | 17 步 | 20 步限步 | 少一次折返并直接去餐桌取盒，再回已亮灯旁 | 第 20 步 `won=true` |
| 29 清洗黄油刀 | C2 | 12 步 | 20 步限步 | 改查 4 号台面而非继续开抽屉，取正确物体再清洗放置 | 第 19 步 `won=true` |
| 40 两张 CD | C2 | 3 步 | 第 4 步非法 | 放入第一张后，选合法列表中从书桌取第二张的动作 | 第 5 步 `won=true` |

这些验证对相应中途状态成立，不意味着模型知道后缀，不改变两组正式成功率，也不能把差异因果归给 L1 或 L2。回放在现有 Linux 禁网容器完成，四次均逐项核对前缀反馈、胜利标志与终止标志；后缀每步校验当前动作可用且未结束。真实 API 请求 0。保留集数据准备见[原实验计划](S7-COURSE-PLAN-2026-12-14.md)。

在项目根目录使用支持 heredoc 的 shell 运行：

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python - <<'PY'
import json
from pathlib import Path
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.runlog import read_task_runs
from skillevo.taskpool import TaskPool

root = Path('logs/s7-course-r1')
groups = json.loads((root / 'first-summary.json').read_text(encoding='utf-8'))['groups']
pool = TaskPool.model_validate_json(Path('data/s7/pool-test-course-60.json').read_text(encoding='utf-8'))
cases = [
    (9, 'C1', 5, ['heat mug 1 with microwave 1', 'go to sidetable 1', 'move mug 1 to sidetable 1']),
    (11, 'C2', 17, ['go to diningtable 1', 'take box 1 from diningtable 1', 'go to sidetable 3']),
    (29, 'C2', 12, ['go to countertop 4', 'take butterknife 2 from countertop 4', 'go to sinkbasin 1',
                    'clean butterknife 2 with sinkbasin 1', 'go to drawer 1', 'open drawer 1',
                    'move butterknife 2 to drawer 1']),
    (40, 'C2', 3, ['take cd 2 from desk 1', 'move cd 2 to drawer 1']),
]
for index, group, prefix, suffix in cases:
    rid = groups[group]['run_ids'][index - 1]
    run, = read_task_runs(root / group / rid / 'run.jsonl')
    env = PooledAlfworldEnvironment(Path('configs/alfworld-pool.yaml'), pool)
    try:
        state = env.reset(run.task)
        assert state.text == run.initial_observation
        for step in run.steps[:prefix]:
            assert not state.done and step.action in state.admissible_actions
            state = env.step(step.action)
            assert (state.text, state.won, state.done) == (step.observation_after, step.won, step.done)
        for action in suffix:
            assert not state.done and action in state.admissible_actions
            state = env.step(action)
        assert state.won and prefix + len(suffix) <= 20
        print(index, group, 'observed=', run.result.termination_reason, 'replay won=', state.won,
              'steps=', prefix + len(suffix))
    finally:
        env.close()
PY
```
