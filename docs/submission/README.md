# 大模型智能体的 Skill 自进化｜代码实现

**演示从一个失败的任务开始。** 智能体需要把两盒纸巾放上茶几，却拿起了已经放好的那一盒。系统能从这次失败中提炼出什么规则？当提案引用的动作并没有让任务成功时，谁来拦下这条证据？下方三次运行可以逐步检查这两个问题。

[观看演示视频](../../reports/s8/video/alfworld-skill-evolution.mp4) · [依赖与关卡](依赖环境说明.md) · [开源引用与七项创新](开源引用与创新点说明.md) · [技术创新报告](../../reports/s8/技术创新报告.md) · [项目仓库](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents)

## 从哪里开始

| 想核查的内容 | 打开或运行 |
|---|---|
| 看系统如何工作 | 先看[演示视频](../../reports/s8/video/alfworld-skill-evolution.mp4)，全长约 5 分 46 秒，无旁白。第 4 分钟起对比两次报纸关，第 5 分钟起复算实验数据。 |
| 检查自主实现 | 在 `src/skillevo/` 与 `scripts/` 中搜索 `创新点 1` 至 `创新点 7`，对应[报告第 4.6 节](../../reports/s8/技术创新报告.md)表 11。 |
| 动手复现 | 打开 `项目源码` 文件夹，在该目录启动 PowerShell，按下方顺序执行。首次准备镜像见[依赖环境说明](依赖环境说明.md)。 |
| 直接查成绩 | 查看[逐关首评 CSV](../../reports/s8/data/first-evaluations.csv)、[统计表](../../reports/s8/data/metrics.json)与[实验结果及原因分析](../../reports/s8/实验结果与原因分析.md)。 |

仓库使用者从仓库根目录执行下列命令。课程交付版顶层仅保留 `项目源码/`、`演示视频.mp4` 和 [依赖环境说明.md](依赖环境说明.md)。交付版已在环境说明里填好版本号，无需 Git，按该文件的步骤操作即可。

## 按视频顺序复现

[演示脚本](../../reports/s8/tools/live_demo.py)使用 `MockClient` 重放 S7 归档的模型动作及评审输入，读取原始提案。Agent Loop 重新向 ALFWorld 发送动作，读取环境反馈，再由本地代码核验证据、作出门控决策、发布快照并记录日志。无需 API Key。下列命令禁止拉取镜像，运行时容器断网。

### 1. 准备本次运行

在同一个 PowerShell 窗口执行以下各段。若本机尚无镜像，先按[环境说明](依赖环境说明.md)构建一次。

```powershell
$py = @('compose','-p','skill-self-evolution-for-llm-agents',
        '-f','docker-compose.yml','-f','docker-compose.offline.yml',
        'run','--rm','--no-deps','--pull','never','-T','app','python','-B','-u')
$take = Get-Date -Format 'yyyyMMdd-HHmmss'
$record = @('--take',$take,'--revision',(git rev-parse HEAD))
```

### 2. 运行第 15 关，检查一次退修

```powershell
docker @py reports/s8/tools/live_demo.py @record learn
```

纸巾关在 20 步用尽时仍未完成，日志显示 `step_limit`。查看终端的 `CITATION` 行。初稿引用的 `move soapbottle 1 to cart 1` 是第 3 关的第 4 步，这一关到第 18 步才获胜。第 4 步不能作为任务完成的证明。即便初稿有三项通过，门控仍要求修订。

```text
GATE | REVISE | 3/5 | REQUEST_REVISION
REVISION_GATE | REVISE | 5/5 | ACCEPT
```

随后检查 `alfworld-two-objects` 是否从 v1 更新到 v2。这里的 `ACCEPT` 表示修订稿获准写入技能库，纸巾关的结果仍为失败。

### 3. 运行第 21 关，对比第 8 步与第 9 步

```powershell
docker @py reports/s8/tools/live_demo.py @record play --max-steps 8
docker @py reports/s8/tools/live_demo.py @record play --max-steps 9
```

| 上限 | 最后一个动作 | 环境判定 |
|---|---|---|
| 8 步 | `go to sofa 1`，拿着第二份报纸到达沙发 | `won=False`，达到步数上限 |
| 9 步 | `move newspaper 2 to sofa 1`，放好第二份报纸 | `won=True`，任务成功 |

演示省略第 16 至 20 关，直接复用刚发布的快照。两次都使用 v2，前 8 步相同。这段对照说明环境如何判定任务完成，无法据此推断 v2 比 v1 的成功率高。

### 4. 查看本次生成的文件

```powershell
$demo = "artifacts/s8-live/$take/demo"
Get-Content -LiteralPath "$demo/gates.jsonl" -Encoding UTF8 |
    ForEach-Object { $_ | ConvertFrom-Json } |
    Select-Object revision_attempt, decision | Format-Table
Get-ChildItem -LiteralPath "$demo/runs" -Filter run.jsonl -Recurse |
    ForEach-Object { (Get-Content -LiteralPath $_.FullName -Raw -Encoding UTF8 | ConvertFrom-Json).result } |
    Sort-Object step_count | Format-Table step_count, success, termination_reason
```

`active.json` 指向当前技能快照，`snapshots/` 保存更新结果。重新演示时从第 1 步开始，生成新的 `$take`，避免与上次记录混在一起。

## 独立复算正式实验

以下命令只读取既有实验归档，不依赖演示是否运行成功。用上面的 `$py` 变量执行。

```powershell
$r = docker @py scripts/analyze_s7_course.py | Out-String | ConvertFrom-Json
$r.groups.PSObject.Properties | ForEach-Object {
    "{0}  {1}/{2}  {3:P2}" -f $_.Name, $_.Value.success, $_.Value.n, ($_.Value.success / $_.Value.n)
}
docker @py reports/s8/tools/test_metrics.py -v
```

课程轮从 `valid_seen` 独立留出 60 个任务，六类各 10 个。按首评统计，A 无技能 26/60，B 静态技能 38/60，C1 动态无质量门控 37/60，C2 动态有质量门控 37/60。两组动态方案成功数持平，总步数分别为 733 和 618。三次视频演示均为训练关复现，未计入这 240 条首评。

## 源码导航

- [环境适配](../../src/skillevo/alfworld_env.py) → [Agent Loop](../../src/skillevo/agent.py) → [执行日志](../../src/skillevo/runlog.py)。可逐步查看动作、观察和终止原因。
- [历史检索](../../src/skillevo/dynamic_skill.py) → [提案结构](../../src/skillevo/evolution.py) → [评审与更新](../../src/skillevo/evolution_loop.py) → [会话持久化](../../src/skillevo/evolution_store.py)。可沿一次更新追到原始证据。
- [实验配置](../../configs/s7-course-r1.example.yaml)、[复算脚本](../../scripts/analyze_s7_course.py)、[自动化测试](../../tests/)和[图表索引](../../reports/s8/README.md)用于进一步核验。正式实验脚本可能访问付费服务，本页的演示和复算均不需要启动这些脚本。
