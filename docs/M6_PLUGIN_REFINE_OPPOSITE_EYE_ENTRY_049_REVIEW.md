# 049 独立复核　风持三份存稿都能直接用插件比较双眼

**通过已登记存稿的只读验收。** 打开风持修前、轻微档或轻档，普通插件的一次复核请求就能给出眼下两侧同位置的凹凸差。对照来自各自独立重开的 Blender 网格。用户指定左眼下作参照，本轮没有做新一笔修形。[逐稿复算](../verification/m6_opposite_eye_entry_049_review/RESULTS.json) · [截面原图](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/BILATERAL_SECTION_7MM.png)

| 打开的稿件 | 右侧中心比左侧多凹 | 右侧靠鼻处高出自身端点连线 | 请求至收到回包 | 含宿主准备与退出的整格 |
| --- | ---: | ---: | ---: | ---: |
| 修前 | 0.765 毫米 | 0.046 毫米 | 0.706 秒 | 9.173 秒 |
| 轻微档 | 0.559 毫米 | 0.141 毫米 | 0.671 秒 | 9.623 秒 |
| 轻档 | 0.307 毫米 | 0.256 毫米 | 0.672 秒 | 9.450 秒 |

中心与靠鼻处都取自同一条 7 毫米横线。左右各用自己的两个端点连线作为凹深的零位。左侧中心在连线外约 0.250 毫米。右侧中心的凹深从 0.515 减到 0.057 毫米，同一段上离中心约 1.965 毫米的原有凸起也增高了约 0.210 毫米。两处形状变化都可复核。改变眼角标点和比较位置后，轻档两侧中心差在已试组合中为 0.182–0.608 毫米。它描述位置敏感性，理想的修形量仍未知。[轻档实际回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049/ordinary/candidate_001/light/OPPOSITE_EYE.json)

### 复核所用的证据

- 逐件验过 049 的 1,234 件原件，又从 048 的 393 件原件重算三份网格形状并核对 312 条 Blender 射线。按实际请求编号配对普通插件的收发字节，核实三次从工具目录取得当次参照，单次回包分别为 4,972、4,979、4,977 字节。两侧中心、差值、最深点的深度、鼻侧凸起及其位置、登记扰动范围各端点共八项，最大偏差小于 0.000001 毫米，低于事前的 0.008 毫米容差。按启动回包核对了运行身份，并从导出的 168 份 Python 源重新算出同一摘要。[复核程序](../verification/m6_opposite_eye_entry_049_review/review049.py) · [逐项结果](../verification/m6_opposite_eye_entry_049_review/RESULTS.json)
- 将回包中 13 行可用区间逐一展开，对照独立的逐点记录，三个状态都只有 251/377 个位置能在双侧可靠比较。7×3 毫米整片覆盖 66.6%，未达到 80%。两次真实遮挡各只影响被挡的一侧。插件仍给出另一侧读数，把双侧差值留为未知。拿上一稿的引用去问下一稿，两次都被拒绝。换成错误的皮肤层也不能取得数值。[实际遮挡](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049/ordinary/foreground_001/FOREGROUND_RESULT.json) · [错层原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049/ordinary/wrong_layer_001/RESULT.json)
- 各主样本读前读后的全部 28,318 个顶点、拓扑、变换和形态键一致。旧编辑入口收到左眼粗定位面 16730 的真实绑定请求，在写入前拒绝。交付目录为空，试笔、业务另存和模型会话均为零。[原编辑入口保护](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049/ordinary/baseline_guard_001/RESULT.json)

首次规划侧复算误把始终指向修前的 `comparative.blend` 当作各格实际打开的文件。改为从 Blender 启动原回执读取 `native/input.blend` 后，三份哈希分别与实际业务回包和上轮独立重开吻合。此次纠正只重算归档。原实施的源码导出准备失败、旧保护检查误判也保留。[实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_opposite_eye_entry_049/REPORT.md)

### 对下一笔的意义

受测源码 `b7ff0f0a9` 只在已保存文件的只读会话开放双眼比较。登记档预先列出了三份文件、网格和形态键的摘要。插件对当前几何实际求值，但模型在普通可编辑会话里刚试一笔、还未保存时，无法用这个入口给自己的新稿做同样的检查。眼下需要让模型在保留或撤回前看见中心和鼻侧的两种变化。下一轮只验证这一步。真人选择方向仍是独立的人机测试，届时确需本人操作再联系。[050 实施任务](M6_PLUGIN_REFINE_LIVE_OPPOSITE_EYE_050_TASK.md)
