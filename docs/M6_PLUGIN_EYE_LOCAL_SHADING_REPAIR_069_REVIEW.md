# 069 独立复核 · 眼下颜色变了，接缝与后续表情还要单独核验

2026-12-04。保留风持、Yunhex 两份隔离着色稿供看图和量测。两份均能重开，登记姿态下只改了获准着色方向。继续在文件上做新表情时发现同一个缺陷。当前在 Blender 中继续编辑这两份文件，应先关闭修改器里的 `Local Shading`。正式桌面仍运行 006。[风持实物](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/wind/delivery/lift-shading-069-wind.blend) · [Yunhex 实物](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/yunhex_normal_only/delivery/lift-shading-069-yunhex_normal_only.blend)

## 两次独立重开后实际加一笔

把两份封存件分别复制到临时目录，由新的 Blender 5.2 进程打开。在登记状态，风持 17 个面角、Yunhex 12 个面角的着色方向实际改变。其他 109,671 / 111,400 个角的存储编码和求值方向保持，坐标、三角、硬边和 UV 保持。风持原有提拉键仍可独立关闭。随后在相同材质、远离登记三角的位置新建形态键，沿世界 X 移动一个点 1 毫米。另用独立的原生位移修改器，在着色层之前对同点做一笔。每次读取实际求值网格。[独立重开和操作](../verification/m6_eye_shading_069_review/reopen_next_edit.py) · [实测与文件指纹](../verification/m6_eye_shading_069_review/NEXT_EDIT.json)

| 真实副本 | 到登记三角的距离 | 新形态键，着色关 / 开 | 上游位移，关 / 开 |
| --- | ---: | ---: | ---: |
| 风持 | 28.935 mm | 1.000 / 0.000 mm | 1.000 / 0.000 mm |
| Yunhex | 59.980 mm | 1.000 / 0.000 mm | 1.000 / 0.000 mm |

开着着色时，点的原始形态键值仍为 1。再关着色，新形变逐点准确回来。代码可解释这个结果。打开开关后，修改器把创建试稿时复制的整份几何送到输出端。复制时已经存在的形态键通过驱动同步其权重，新加的键和修改器不在驱动内。这里查的是两种真实后续操作。任意拓扑编辑、其他姿态及游戏引擎导出仍待验证。[受测产品源码](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/candidate_002/src/human_eye_plugin/local_refine_shading_native.py:299)

在同一副本做了两个修法对照。用 Blender 的 Data Transfer 限定顶点组传着色，新的 1 毫米形变能显示，但另有 27,209 / 23,972 个区外角的原生编码变化。把已核实的 17 / 12 行着色编码直接写入正在编辑的网格，新形态键和上游位移均能显示 1 毫米。登记姿态的许可方向与 069 成品一致，区外原生编码和方向逐位保持，撤回保住了用户的上游位移。这是内存试验，持久开关、冲突处理和另存后的实际编辑交给 070 验证。[两种对照原数](../verification/m6_eye_shading_069_review/NEXT_EDIT.json) · [Blender 原生数据传递说明](https://docs.blender.org/manual/en/5.1/modeling/modifiers/modify/data_transfer.html)

## 修中间与接顺周边有两份不同的成绩

**风持。** 我们从两份独立重开的原生射线与材料点重算双眼曲面，069 的着色没有移动 068 的几何。251/377 处共同可比，中央横线相对对侧仍多凹 0.27359 毫米。近景强明暗跳变从 129 对减到 117 对，但平均跨边亮差基本持平，正面和斜侧也没有一致改善。这份稿支持局部着色确实发生了改变，整片皮肤更顺仍待美术判断。[原形、几何稿、着色稿同机位近景](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/appearance/wind_001/ordinary_wind/closeup_local_pair.png) · [原生横线复算](../verification/m6_eye_shading_069_review/REVIEW.json)

**Yunhex。** 健康、法线异常、保存件及重复渲染按相同像素的原生首层和深度对齐。正面 4,967、斜侧 4,261 个许可像素的 RGB 均方根误差分别从 10.484 降到 4.258、从 10.273 降到 4.198（8 位色阶）。十二个面角本身的最大误差 55.308°→0，另外 263 个已知异常角保持原状。独立检查这十二角与相邻未修角之间的 8 条原生网格边，在相邻面内分计 16 个两端方向转角。健康平均 7.38°，损伤稿 16.54°，全量精确校正十二角后 33.69°。相对健康过渡的均方根误差 14.31°→28.80°，其中 12 项变差超过 1°，4 项改善超过 1°。这是同一面内相邻点的着色方向变化，和渲染中跨两个面的亮度差是不同读数。它为模型观察到的星状折痕提供了可验证的解释，未单独证明每条画面折痕的成因。[逐边复算](../verification/m6_eye_shading_069_review/review.py) · [修前近景](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/yunhex_normal_only/selected/closeup_before.png) · [试稿近景](D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/ordinary/physical_002/yunhex_normal_only/selected/closeup_preview.png)

用封存数组把十二角各自仅转到原方向与参照方向的中间，计算预测的中央方向误差 50.23°→25.12°，交界过渡误差 14.31°→8.69°。这是看过该案例以后的数值预测，没有产生 Blender 稿或照片。下一轮用事先固定的半量候选验证实际编码、实际图像和独立条件。两个位置的读数均来自拍摄或原生几何，没有用健康稿中的 263 个角作为输入。[预测和分母](../verification/m6_eye_shading_069_review/REVIEW.json)

## 模型为什么仍会选错建模层

逐条匹配了生产图片原字节和同回合模型输入。异常格收到 6 张 1440×1440 图，有据选着色，看到星状明暗后撤回。仅换光格收到 6 张 512×512 概览，把问题归给几何，仍保留原稿。两格都收到三点的原生坐标，中心相对两端连线向外 0.25183 毫米，两次终答都说成了向内。健康目标深度在两份回包均为空。这一处静态读数也不足以解释换光前后的外观变化。插件应同时给出参照、方向词、量值及是否有足够证据判因。两格共 11 次实际业务，输入 370,299、缓存 300,288、输出 3,218 token，均无模型保存件。[模型原图与量测复算](../verification/m6_eye_shading_069_review/REVIEW.json)

## 去留

普通隔离笔触与两份实物保留。070 先交能继续做表情的本地着色层，并检验减弱一笔能否同时改善中心与交界。风持只有局部历史参考，健康眼形、整片理想曲面和最终喜好分别记录。066 的内置形状先验在整个留出角色的四项主试验中均未达标。更值得用小模型尝试的是在指定区域内给候选原因和复查位置排序，以独立制作来源、纯换光、健康、混合异常及可拒答情形检验；原生取证和落笔保护沿用。M4 继续做取景与下一处关注。070 完成后回到跨案例的诊断与成品，不以某个着色数值的连续微调代替整体进展。[066 独立复核](M6_PLUGIN_EYE_SURFACE_RECONSTRUCTION_066_REVIEW.md) · [070 实施任务](M6_PLUGIN_EDITABLE_SHADING_TRANSITION_070_TASK.md)

核对全部 2,515 份封存原件、1,442,350,608 字节，以及实际加载的 190 条身份记录与固定产品 Git 内容。原运行登记共 191 个模块文件，这与身份清单的统计范围不同。复核未改源文件，额外试验仅在两个临时副本。复核脚本初版只识别“已评估”的状态，补读同一实际回包的“决定保持”后正确还原第二格，无新模型会话。[069 实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_eye_local_shading_repair_069/REPORT.md) · [复核结果](../verification/m6_eye_shading_069_review/REVIEW.json)
