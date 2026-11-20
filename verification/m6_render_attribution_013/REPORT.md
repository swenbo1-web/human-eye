# M6-RENDER-ATTRIBUTION-013 · 固定凹陷终态后的图像归因

**在这两个视角和两种凹陷终态下，换入原正常区误改较大的 B 坐标都提高了整图误差。** 两视合计，固定 A 的受损点时增加 **55,663**，固定 B 时增加 **4,990**。交互项为 **−50,673**。四张端点控制图逐像素重现，四组技术检查均通过。 [结论和逐项结果](RESULTS.json) [固定合同](CONTRACT.md)

## 固定来源与四组实际保存

本次只用 012 固定归档的 Spot。重算正常与受损保存件独立回读的原生坐标差，得到 **S=66** 个原受损点。可改域其余 **U=82** 个原正常点，域外 **2,782** 点。字母第一位指 S 的供体，第二位指 U 的供体。AB、BA 仅从原保存坐标逐位拼合，域外取原受损初态。用 Blender 原生 float32 数组直接写入，每份混合件独立重开。没有坐标插值、幅度归一或接缝平滑。 [分区与规则](PLAN.json) [历史输入](HISTORY_BEFORE.json)

| 组合 | S 供体 | U 供体 | I RMS/ℓ | U RMS/ℓ | 实际保存及回读 |
| --- | --- | --- | ---: | ---: | --- |
| AA | A | A | 0.085000 | 0.007104 | [012 A 保存件](../m6_local_repair_pair_012/private/candidates/A/saved/model.blend) · [回读](../m6_local_repair_pair_012/private/candidates/A/reopened/readback.npz) |
| AB | A | B | 0.087232 | 0.027281 | [混合保存件](private/configurations/AB/model.blend) · [独立回读](private/configurations/AB/reopened/readback.npz) |
| BA | B | A | 0.082708 | 0.007104 | [混合保存件](private/configurations/BA/model.blend) · [独立回读](private/configurations/BA/reopened/readback.npz) |
| BB | B | B | 0.085000 | 0.027281 | [012 B 保存件](../m6_local_repair_pair_012/private/candidates/B/saved/model.blend) · [回读](../m6_local_repair_pair_012/private/candidates/B/reopened/readback.npz) |

四组独立回读的 S、U 和域外与对应来源逐位一致。源 ID、顶点次序、原生多边形、三角形、矩阵、场景、材质以及保护点均保持。两份混合件的总 RMS 为各块原坐标自然组合的结果。原 012 清单 171 份、10,092,768 字节和 31 个 Git 文件实施前后均通过校验，历史评分及 1/1 分母保留。 [坐标与重开证据](CONFIGURATIONS.json) [实施后历史核验](HISTORY_AFTER.json)

## 逐视角分数与条件差

同一 Workbench 渲染脚本从四份真实保存件输出原有 +45°／−45° 两视，每视 640×640×3，合计 2,457,600 个通道样本。四张原端点重渲与 012 对应原图的解码 RGB 完全一致，像素差、通道差和相对参考图的绝对误差差值均为 0。历史 Blender 收据与本批均记载 5.2.1 LTS 和同一可执行文件路径，历史二进制 SHA 未留存。两批实际渲染脚本字节相同。 [渲染及相机回执](RENDERS.json) [端点复现](RESULTS.json)

| 整图 RGB 绝对误差 | AA | AB | BA | BB |
| --- | ---: | ---: | ---: | ---: |
| +45° | 119,689 | 158,347 | 188,436 | 192,127 |
| −45° | 115,356 | 132,361 | 142,098 | 143,397 |
| 两视合计 | **235,045** | **290,708** | **330,534** | **335,524** |

| 视角 | 固定 S=A，U B−A | 固定 S=B，U B−A | 交互（后列 U 差减前列） | 固定 U=A，S B−A | 固定 U=B，S B−A |
| --- | ---: | ---: | ---: | ---: | ---: |
| +45° | +38,658 | +3,691 | −34,967 | +68,747 | +33,780 |
| −45° | +17,005 | +1,299 | −15,706 | +26,742 | +11,036 |
| 两视合计 | **+55,663** | **+4,990** | **−50,673** | **+95,489** | **+44,816** |

两视图在两个固定 S 条件下均能观察到换入 B 正常区坐标后的误差上升。固定 U 时，B 的受损点坐标同样使误差上升。负交互表示两块同时更换时的误差增量低于以 AA 为基准的两个单独增量之和。整图分数可以包含由接缝、光照和投影产生的像素变化，无法把变化定位到单个顶点，也无法用固定份额拆分 AA 与 BB 的误差差。

## 接缝与技术检查

S–U 接缝共 35 条边、37 个关联三角形。下列为相对受损初态的绝对边长变化比例、关联面法向旋转和绝对二面角变化，每列给出 p95／最大值。两份混合件相对各供体端点的同类统计也保留。 [接缝统计和质量原件索引](RESULTS.json)

| 组合 | 相对边长变化 p95／最大 | 面法向旋转 p95／最大 | 二面角变化 p95／最大 |
| --- | ---: | ---: | ---: |
| AA | 2.084%／2.179% | 3.577°／3.770° | 2.022°／2.221° |
| AB | 3.324%／3.781% | 5.145°／5.444° | 4.528°／5.627° |
| BA | 7.249%／8.732% | 8.585°／9.894° | 4.142°／7.259° |
| BB | 2.891%／3.612% | 4.124°／4.272° | 1.605°／2.278° |

每组沿用 012 的 22 项共同技术检查。相对同一受损初态，未检测到新增翻转、退化、额外接触或接触关系改变，四组解释门均成立。接缝变化保留在测量中，尤其是 BA 的边长和法向变化。结论限于这个 Spot 局部和这两个固定视角。 [AA 技术原件](private/quality/AA.json) · [AB 技术原件](private/quality/AB.json) · [BA 技术原件](private/quality/BA.json) · [BB 技术原件](private/quality/BB.json)

## 分段时间与实际图像

| 013 外层实测阶段 | 墙钟秒 | 本机树 CPU 秒 |
| --- | ---: | ---: |
| 绑定历史来源与分区 | 0.726 | 0.453 |
| 拼合保存与独立重开 | 5.570 | 2.609 |
| 四组真实渲染及 PNG 净化 | 8.279 | 4.984 |
| 技术、接缝与整数评分 | 1.735 | 1.594 |
| 合计 | **16.309** | **9.641** |

八个 Blender 工作者均一次完成，共 12.618 秒，包含在外层拼合和渲染内。实际产出四张混合图和四张端点复现图。外层采样峰值 464,953,344 字节。新增模型会话、训练、付费调用、资产、候选优化和产品部署均为零。本例归因研究到此结束。固定提交保存规则、汇总及校验索引，本机同工作树清单保留所有原件。 [分段成本](COSTS.json) [交付核验 29/29](DELIVERY.json) [原件清单](MANIFEST.json)

- 参考图 [＋45°](../m6_local_repair_pair_012/private/public/references/view_plus.png) · [−45°](../m6_local_repair_pair_012/private/public/references/view_minus.png)
- AA [＋45°](private/renders/AA/neutral/view_plus.png) · [−45°](private/renders/AA/neutral/view_minus.png)
- AB [＋45°](private/renders/AB/neutral/view_plus.png) · [−45°](private/renders/AB/neutral/view_minus.png)
- BA [＋45°](private/renders/BA/neutral/view_plus.png) · [−45°](private/renders/BA/neutral/view_minus.png)
- BB [＋45°](private/renders/BB/neutral/view_plus.png) · [−45°](private/renders/BB/neutral/view_minus.png)
