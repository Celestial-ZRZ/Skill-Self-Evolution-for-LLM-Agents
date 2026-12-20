# `scripts.analyze_s7_course` 接口契约

## 1. 职责

只读复算归档的 `s7-course-r1`。区分原始首评、技术补跑及学习开销。无需 ALFWorld 安装数据、模型连接或密钥。

## 2. 数据结构

- 输入仓库根目录应包含 `logs/s7-course-r1/`、`data/s7/pool-test-course-60.json`、`data/s7-course-r1/sessions/`，仅支持这一轮归档。
- 返回可 JSON 序列化字典：`groups` 四组各 60 关的首评汇总；`by_type` 六类各 10 对的 C1/C2 汇总；`pairs` 全部配对及双成功、单边成功、双失败四类；`nontechnical` 排除含技术故障的整对；`with_retry` 唯一技术故障替换口径；`bootstrap` 房间分簇配对的探索区间；`phase_roles` 分阶段、按请求角色的已知用量及未知请求数；`evolution` 学习终局及门控统计；`tasks` 保留清单顺序的逐关指标。
- Token 单位为服务返回的 Token 数；整关累计量仅相加已知用量，缺失单列为 `unknown`，无可用首步输入为 `null`。步数是决策尝试数，实际交互另列 `executed_steps`。配对差值均为 C2 减 C1；空分层只返回 `n: 0`。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `analyze_course` | 校验并统计归档 | `root: Path`，必传，仓库根目录 | 上述字典 | 文件不可读报 `OSError`；无效 JSON、摘要或配对校验不一致报 `ValueError`；缺少归档字段报 `KeyError` |

## 4. 最小可运行示例

在项目根目录：

```python
from pathlib import Path
from scripts.analyze_s7_course import analyze_course

report = analyze_course(Path('.'))
print(report['groups']['C2']['success'])  # 37
```

命令行 `python scripts/analyze_s7_course.py [--root PATH]` 等价；`--root` 默认当前工作目录，JSON 输出到 stdout，不写入归档。
