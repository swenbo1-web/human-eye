# 061 独立验收 · 岩屹眼下有局部位移，整片修复未通过

**这份 Blender 稿能打开、能关闭细节层，三处眼下标点也确实向外动了。标点之间的皮肤只有一小块受益，整片仍然凹。到此结束这套四点细化方法。** 已逐件校验公开的 176 份原件和独立评分的 5 份原件，重新计算了独立 Blender 重开时的网格与实际 PNG。此次复核使用封存记录，新增模型会话和试笔均为零。[可编辑研究稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061/research/detail_001/detail.blend) · [三视开关对照](D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061/presentation/DETAIL_COMPARISON.png) · [独立复算及原件指纹](../verification/m6_yanyite_surface_detail_061_review/RESULTS.json)

## 到底修到了哪里

| 岩屹眼下 | 造型标注指定向外 | 独立重开实际向外 |
| --- | ---: | ---: |
| 中间 | 0.321–0.433 毫米 | 0.064 毫米 |
| 靠鼻侧 | 0.264–0.377 毫米 | 0.148 毫米 |
| 靠外侧 | 0.225–0.338 毫米 | 0.048 毫米 |

第四个点位于三个标点之间，向外动了 0.198 毫米。四点合计 0.459 毫米。仅三个造型目标的下界合计已达 0.810 毫米，超过本次四个独立控制点共用的 0.531 毫米额度。对应的 27,304 个原控制点逐值保持，12 个新三角面发生形变。按橙线在六张原生面上的十段真实走向复算，活动区域的内部与橙线没有交叠。实际收发中，普通精修插件尝试以原登记面绑定细化后的零幅网格，因来源不匹配拒绝。交付层级是可编辑的 Blender 研究稿。[实施与可见性检查](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_yanyite_surface_detail_061/REPORT.md) · [普通入口原回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061/audit/ACTUAL_ORDINARY_REFUSAL_001.json)

## 为什么调同一笔也解决不了整片

用独立健康稿上的相同皮肤位置作评分，按表面积计算位置误差的均方根，也就是让每平方毫米对结果有同样的权重。扣除直接用于标注和保线的面，27 个可比面共 97.479 平方毫米。修前误差 3.681449 毫米，修后 3.680465 毫米，只改善 **0.000984 毫米**。超过 0.105 毫米容差的面积前后均为 97.479 平方毫米。另有 51.055 平方毫米缺共同可见证据。再扣除与输入共角的面，留下的 13.108 平方毫米完全没动。已测域里的正常皮肤面积不足以估算正常区的一般误改率。[原生面积评分](D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061-PRIVATE-SCORE/baseline/ACTUAL_SCORE_001.json)

独立重开显示，97.479 平方毫米里只有 **1.116 平方毫米**受这一笔影响，约占 1.14%。这里唯一能带动皮肤的是第四个点，影响从该点线性减到三个子面固定的边。假设把整笔 0.531 毫米都给它，允许任意方向，暂且放宽斜率和三标点要求，整片误差改善的数学上限仍只有 **0.002919 毫米**，低于事前采用的 0.006 毫米判别线。这个上限只适用于本次固定细化方式、评分面积与额度。局部确有收益，其中一个原生面的误差下降 0.019805 毫米。[上限推导与独立积分代码](../verification/m6_yanyite_surface_detail_061_review/review061.py)

## 放大看与关闭细节时分别发生什么

从实际网格重算，最明显的相邻三角面夹角变化为 **39.30°**。从实际同机位照片逐像素重算，开启相对关闭，正面、斜侧和整脸分别只有 6、13、1 个像素达到至少 4/255 的颜色变化。这两项分别描述几何折角和特定视图的显色，本次没有视觉得分能证明外观更自然。实施侧的端点检查没有检出新增穿插、接触或翻面。[高清斜侧原图](D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061/research/detail_001/states/detail/target_angle.png) · [实际像素复算](../verification/m6_yanyite_surface_detail_061_review/RESULTS.json)

在独立重开的文件中，把形态键（控制这层细节强弱的滑块）从 1 调到 0 再回到 1，三态数据与保存时逐项相同。关掉时仍保有细分网格，表面距原始三角的最大偏差为 0.000024 毫米，整脸有两个孤立像素的差异达到 4/255。原始网格另行完整保存在同一文件内。实施侧的试笔至保存回收为 166.76 秒，其中约 162.32 秒用于等待核验；另进程重开为 2.67 秒。封存提交 `f2d3b1d1f8df04da42fe5c871ec255c76ac7f092`。[重开及三态凭据](D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061/research/detail_cold_001/EXACT_COLD_CUSTODY_001.json) · [公开证据索引](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_yanyite_surface_detail_061/EVIDENCE.json)

**下一轮回到模型实际使用的插件。** 060 的普通插件先查三角面能不能写，发现固定角就结束，结果连已看清的三个标点也没有返回读数。把可见位置、用户所标的目标和当前工具能做到的幅度说清，模型才有依据决定该继续、该补看，还是该停手。062 先在同一原网格验证这个判断，再用确实可做的例子检验模型能否给出相反的正确决定。[062 实施方案](M6_PLUGIN_REFINE_PRESTROKE_TARGET_CHECK_062_TASK.md)
