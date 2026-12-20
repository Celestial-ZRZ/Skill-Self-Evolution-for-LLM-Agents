# `scripts.prepare_s7_expansion` 接口契约

## 1. 职责

在已安装官方 ALFWorld 文本资料的仓库中复现并验证门控扩样任务池及文件校验表。仅在禁网容器中探测目标文本，不执行环境动作，不发起模型请求。

## 2. 数据结构

- 输入：在仓库根目录运行，需具备 `data/alfworld/full/json_2.1.1/{train,valid_seen}`、先前任务池涉及的 ALFWorld 文本文件及 S3 冒烟文件。
- 输出：`data/s7/pool-test-gate-expansion-48.json`、`data/s7/pool-train-gate-expansion-r1-36.json`、`data/s7/pool-train-gate-expansion-r2-36.json` 均符合 `TaskPool`；`docs/reviews/S7-GATE-EXPANSION-FILES.tsv` 记录 `pool`、仓库相对 `path`、文件 `sha256`。已有文件相同则保留，有差异立即报错，不覆盖。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `main` | 生成尚不存在的冻结清单，或逐个验证已有清单 | CLI `--check` 可选；缺省允许创建，提供时只校验 | `None`，stdout 输出已核验路径 | `OSError`：依赖文件缺失或权限不足；`ValueError`：任务不够、环境身份、目标或清单不同；非法 CLI 参数退出 2 |

## 4. 最小可运行示例

在已备齐完整数据的仓库根目录：

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python scripts/prepare_s7_expansion.py --check
```
