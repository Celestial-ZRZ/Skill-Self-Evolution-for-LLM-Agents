# build_slides

## 1. 职责

生成 17 页 S8 答辩 PPTX 与对应讲稿，不生成 PDF，不运行实验。

## 2. 数据结构

版式为 16:9。输出位于 `reports/s8/slides/`：`结项答辩PPT.pptx`（含备注）与 UTF-8 `答辩讲稿.md`。顺序为正文 01–14、备份 B4/B5、结尾页。依赖 `reports/s8/figures/` 内的 01、03、05 号投影 PNG。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `build` | 覆盖写入 PPTX 和讲稿；重复调用覆盖同一对文件，不追加页 | 无 | `None` | `ImportError`（缺 python-pptx）、`ValueError`（无效图片）、`OSError`（素材不可读或输出不可写） |

## 4. 最小可运行示例

在已安装 python-pptx、已准备投影 PNG 的仓库根目录运行：

```sh
python -m reports.s8.tools.build_slides
```
