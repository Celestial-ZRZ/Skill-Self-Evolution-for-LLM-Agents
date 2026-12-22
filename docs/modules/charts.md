# charts

## 1. 职责

使用 S8 汇总生成 10 张投影用 PNG。不会重跑实验或改动汇总数据。

## 2. 数据结构

输入是已有的 `reports/s8/data/metrics.json`（见 [collect](collect.md)）。输出到 `reports/s8/figures/`，同名 PNG 会被覆盖，尺寸为 1920 × 1080。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `main` | 生成全部投影图 | 无；环境变量 `S8_FONT`、`S8_FONT_BOLD` 为常规和粗体字体路径，默认 `msyh.ttc`、`msyhbd.ttc` | `None` | `ImportError`（缺 Pillow）、`OSError`（输入、字体或输出不可用）、`ValueError`（无效 JSON 或文字超出画布）、`KeyError`（汇总缺键） |

## 4. 最小可运行示例

在已配好 Pillow、字体和汇总的仓库根目录运行：

```sh
python -m reports.s8.tools.charts
```
