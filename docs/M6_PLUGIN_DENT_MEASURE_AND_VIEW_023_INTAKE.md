# 现有看稿图里能看清什么

规划复核从 021-R1 和 022 的真实客户端 PNG 出发，重新读取了修前与选稿的原生网格、相机和裁剪范围。下表只描述这两份已经保存的稿件。023 的模型看稿实验另外计数。[本批任务](M6_PLUGIN_DENT_MEASURE_AND_VIEW_023_TASK.md) · [可复算的逐图数据](../verification/m6_dent_measure_view_023_review/ARCHIVED_VIEWS.json)

| 原稿与机位 | 客户端实际图 | 顶点在画面上最大移动 | 移动至少 1 个像素的顶点 | 修前、修后 PNG 合计 |
|---|---:|---:|---:|---:|
| 风持已选轻微档，全脸 | 1440 × 1440 | 0.00017 像素 | 0 / 59 | 3,558,576 字节 |
| 同一稿，正面眼下 | 408 × 360 | 0.00036 像素 | 0 / 59 | 405,859 字节 |
| 同一稿，斜侧眼下 | 408 × 360 | 1.21 像素 | 4 / 59 | 405,053 字节 |
| Face 固定提拉，正面局部 | 408 × 360 | 小于 0.00001 像素 | 0 / 143 | 155,762 字节 |
| 同一稿，斜侧局部 | 408 × 360 | 2.28 像素 | 23 / 143 | 155,297 字节 |

风持选稿沿几乎正对镜头的方向动了最多 0.248 毫米，所以正面图上主要能看明暗和表面过渡。复核时直接看了原材质全脸、正面和斜侧。两版全脸神态很接近，局部图中下睑下方的块状边界在选稿上仍可见。它的成因和理想轮廓还需要其他依据。两台相机的标记面在被检查的角色网格中均是该处最靠镜头的面，计算时未求透明度或其他对象的遮挡。[全脸原图对照](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/fixture/client_comparisons/portrait_comparison.png) · [正面局部](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/fixture/client_comparisons/front_comparison.png) · [斜侧局部](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/fixture/client_comparisons/target_angle_comparison.png) · [风持原可编辑稿](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/runtime/primary_002/delivery/lift-r1-keep-001.blend)

Face 还有另一种限制。固定提拉后，登记位置距原正常面的缺口由 2.779 毫米降至 2.115 毫米，这是评分方在同一源面位置沿登记方向独立量得的值。实际客户端返回的两张斜侧图中，虽然有 10,500 个像素的颜色发生变化，但红、绿、蓝任一通道的最大变化只有 5 个灰阶（满幅 255）。我直接查看这对图时，只看到很浅的明暗变化，很难凭图判断凹陷还剩多少。像素变化大小和几何位移均不能代替模型实际识别。这一例保留为检查取景、光照和模型是否如实报告“看不清”的依据。[修前原图](D:/HumanEye/runs/M6-PLUGIN-DENT-REPAIR-022/runtime/face_lift_001/VIEW_target_angle_before.png) · [修后原图](D:/HumanEye/runs/M6-PLUGIN-DENT-REPAIR-022/runtime/face_lift_001/VIEW_target_angle_preview.png)

023 的独立验收会看三个事实。模型作决定前是否真的收到该稿的全脸与局部图，能否指出摘要未透露、原图中确有的变化，以及在零改或证据不足时能否避免编造问题。相同画面的原尺寸复看、实际图像字节和完整等待时间分别记录。美术取舍以用户对真实稿件的意见为准。[复算程序](../verification/m6_dent_measure_view_023_review/archived_views.py)

## 已有两份风持旧稿可作外观参考

016 的 2 号还有一段可以核对的看稿决定。同一会话的客户端在提问后 432.777 秒收到初稿的原材质眼周图，434.531 秒收到几何对照图，两份回包各有一个实际图像块。模型在 448.664 秒说第一次预览让下眼睑形成过强的台阶，随后把已编辑顶点相对修前的位移乘以 0.25 并保存，客户端在 455.103 秒收到成功回执。493.683 秒和 494.767 秒又分别收到减弱稿的材质图和几何图。用户后来在两份匿名成品中选择了这份减弱稿。这个个例建立了看局部图、指出副作用、实际减弱和重看的顺序。初稿与减弱稿没有由用户做同对盲评，全脸默认送达对这次决定的独立贡献也未测得。[原会话图片、原话与实际修改](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/engineering/audit/live_r1/s03_attempt_001/interaction/RESULT.json) · [实际保存几何及用户选择](M6_PLUGIN_FENGCHI_NATIVE_REFINE_016_R1_REVIEW.md)

用户曾在 016 两稿中选择保留 2 号，在另一场 017 中评价 1 号相对修前“稍微有些改善”。将两份实际重开文件与 021-R1 当前选稿复核，三者的对象矩阵、帧、28,318 个源顶点身份、原多边形角点顺序及登记眼下的源面均可对应。016 有 14 行三角划分不同，均在本次可写区之外。在相同标记点上，016 和 017 相对 021-R1 的轻微选稿，沿登记的朝外方向分别多出 0.908 和 1.318 毫米。两个旧文件相对 021-R1 修前分别有 125 和 47 个本轮硬保护顶点的位置差超过 0.001 毫米。这些是文件间差异，包含版本差异，无法都归因于旧试笔。

这两稿可以在相同机位下给模型作造型比较，也提醒我们整张脸及睑缘应当一起看。两份评价都没有确定 021 当前稿还应再抬多少。几何评分、自动写入和用户的外观目标需要分别标明依据。本次只读核对旧件，023 的盲题和研究合同继续按原约定执行。[016 的用户选择](M6_PLUGIN_FENGCHI_NATIVE_REFINE_016_R1_REVIEW.md) · [017 的实际反馈](M6_PLUGIN_SCENE_FIND_LOCAL_PULL_017_REVIEW.md) · [旧稿逐项对照](../verification/m6_dent_measure_view_023_review/PRIOR_WIND.json)
