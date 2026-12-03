# 用真实案例验收 Figure 1，而不是只比整图相似度

这三张图来自[227 篇论文的验证记录](study/README.md)。左栏是作者发表的图；右栏从空白画布出发，分别装配实图、标注和可检索文字，不用整张原图垫底。交付时两栏各按该论文的原始图宽排版。这里的“真实案例”包括实拍实验，也包括论文真实发表的生成结果，不等于我们重新运行了模型。

| 模板 | 可独立编辑什么 | 不能声称什么 |
|---|---|---|
| [FreeInit · ECCV 2024](freeinit/README.md) | 四组案例、32 个帧位、8 个行名及两条分界线 | 发表帧序不是完整原视频的时间戳 |
| [6D 姿态追踪 · ICLR 2025](pose6d/README.md) | 示范视频、检索网格、姿态叠图、机器人四格及其标题 | 出版轨迹已嵌入图像，不是恢复了原始 3D 轨迹 |
| [Desigen · CVPR 2024](desigen/README.md) | 四张底图、八个虚线框、下方原生说明文字 | 案例是生成模板而非实拍；发表时的非方形显示不是错误 |

## 重建和使用自己的素材

在仓库根目录安装本目录的 `requirements.txt`。如有匹配的正式论文 PDF，可直接放入 `--source-dir`，分别命名为 `freeinit.pdf`、`pose6d.pdf`、`desigen.pdf`。否则显式运行 `fetch`；它只读取固定的官方来源，摘要错误时不替换已有文件。构建本身离线，并要求一个不存在的新输出目录。

```sh
python3 cases/verified_rebuilds/review.py fetch --source-dir demo/output/verified-rebuilds/sources
python3 cases/verified_rebuilds/review.py build --source-dir demo/output/verified-rebuilds/sources --out demo/output/verified-rebuilds/proof
```

打开 `proof/figureflow-case-comparison.pdf`。每篇一页，等页宽、页高随原图调整，以免通过拉伸或过量留白把三种构图强行统一。点击右下角回到论文原页。三张完整的 240 dpi 页面预览、每例的独立候选和源图、逐位置验收明细 `acceptance.json` 均在同一输出目录中。只有通过三例的正常检查、五种挑战实验及最终拼版回读才交付；失败不会把半套文件留在最终输出目录。预期极小的字体、颜色或抗锯齿差异仍保留在明细里，不把“验收通过”偷换成“所有阅读器下逐像素相同”。

2026-12-04 的实测：使用 MuPDF 1.27.2.2，按 240 dpi 比较独立原图和候选的 RGB。85 mm / 178 mm 下，FreeInit 分别有 5 / 4 个像素不同，6D 姿态追踪为 0 / 0，Desigen 为 2 / 10。三个案例的 12 次故障注入均被预期规则拒绝，3 次无损重组均通过；最终报告中的六个图面与各自单独挂载的版本也逐像素一致。要在自己的环境中验证真实三篇而非只跑合成测试，可设置 `FIGUREFLOW_VERIFIED_PDFS` 为上述源目录，再运行 `python3 -m pytest tests/test_verified_evidence.py tests/test_verified_rebuild_book.py`。

要做新论文，先选对应布局，复制所需模板，替换素材和来源记录，逐项确认标签与槽位；新内容不能继承原论文的身份、测量结果或“1:1”结论。通用的 [PDF 证据约定](../../skill/design-research-figures/references/verified-evidence.md) 不依赖这三个作者的文件；有参考 PDF 时还可从 `compare_replication.py` 直接调用。上游思路和没有采纳的部分见[实证依据](study/README.md)。

仓库发布代码、可编辑模板、出处和检查记录。论文、下载的图像、字体子集、含原画的 PDF 和预览只在本地按需生成，不随 FigureFlow 的 MIT 许可再分发。
