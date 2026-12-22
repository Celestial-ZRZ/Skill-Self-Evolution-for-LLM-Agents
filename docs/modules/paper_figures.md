# paper_figures

## 1. 职责

从 S8 汇总及课程轮归档生成论文版图和课程轮配对区间，不运行实验。

## 2. 数据结构

图表规格：`(文件名主干, 高度毫米, 绘图回调, 标题, 图注)`。课程轮区间记录：`(参考组, 对照组, 点估计, 下界, 上界)`，均为成功率差（百分点），区间为探索性房间成簇 95% 区间。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `FIGURES` | 图表规格清单 | —；绘图回调接收匹配宽高的 Matplotlib `Figure` 或 `SubFigure`，返回 `None` | 10 个规格的列表，不应修改 | 回调可能抛 `ValueError`（汇总不一致）、`KeyError`（缺键） |
| `OUT` | 输出论文图目录 | — | 绝对 `Path` | — |
| `WIDTH` | 图表统一宽度 | — | 英寸，等于 172 mm | — |
| `configure` | 设置制图字体与样式 | 无；`S8_PAPER_FONT` 可指定已安装中文字体族，否则从宋体等候选字体中选取 | `None` | `RuntimeError`（没有可识别中文字体） |
| `room_intervals` | 读取并核验课程轮配对区间 | 无 | 六条区间记录的列表 | `OSError`（归档不可读）、`ValueError`（无效 JSON 或核对失败）、`KeyError`（缺字段） |
| `main` | 覆盖生成论文图 PNG/PDF、合订 PDF 与 `paired-room-intervals.csv` | 无；字体设置同 `configure` | `None` | 同 `configure`、`room_intervals`；依赖不可用抛 `ImportError`，输出不可写抛 `OSError` |

## 4. 最小可运行示例

在有 Matplotlib、NumPy、中文字体和汇总数据的仓库根目录运行：

```sh
python -m reports.s8.tools.paper_figures
```
