# 029 独立复核　模型亲自选了两份眼下稿，整片仍有欠修

在两个允许“先轻轻提一点，满意再留”的任务中，模型各自调用插件生成了真实稿件，在拿到同稿的斜侧局部、正面和全脸原图后决定保留。两个 Blender 文件另进程重开都能调节形态键。第三题明确限定轻档且要求一次到位，工具算出两个目标所需的总位移超过额度，模型保留了原形。029 达到这项操作的隔离验收条件。028 的两道候选实改题均停在测量；两轮分别实发，样本用于说明打通的步骤。正式桌面继续使用 006。[实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_partial_light_stroke_029/REPORT.md) · [独立逐格复算](../verification/m6_partial_light_stroke_029_review/RESULTS.json)

| 模型选稿 | 第一个标记实际外提 | 第二个标记实际外提 | 收到同稿原尺寸局部和全脸 | 看图后第一次表达保留 |
| --- | ---: | ---: | ---: | ---: |
| Yunhex | 0.1883 mm | 0.0712 mm | 152.33 秒 | 179.72 秒，附条件为核验通过 |
| Face | 0.3241 mm | 0.2522 mm | 115.44 秒 | 156.99 秒，已看过同稿复量与核验 |

- **Yunhex。** 模型收到的是原斜侧和全脸，自述细微变化的肉眼辨别受材质与渲染噪声影响。工程另用同一斜侧方向、16 mm 画幅真实重渲。两点实际投影从 1.147、0.433 个原生像素增加到 5.519、2.086 个。正式模型没有索取这组近景。模型文件独立重开后，两点与工程稿的全部坐标相同。该角色未标皮肤中只有 8 个可比顶点，修前全部在容差内。[模型选稿](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/runtime/formal_001/s01/delivery/lift-guided-197821f5e7a18f7db1321c80041654c7.blend) · [模型实收斜侧修前](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/runtime/formal_audit_001/s01/view_07/target_angle_before.png) · [实收斜侧成品](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/runtime/formal_audit_001/s01/view_07/target_angle_preview.png) · [工程近景修前](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/engineering/live_002/holdout/SELECTED_CLOSEUP/closeup_before.png) · [工程近景成品](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/engineering/live_002/holdout/SELECTED_CLOSEUP/closeup_preview.png)
- **Face。** 模型第 138.50 秒用插件重新测量了自己看到的这份稿。相对封存的正常参照，第一处从凹入 2.7791 mm 降到 2.4550 mm，第二处尚凹 1.9765 mm。它们原本的造型意图只要求朝目标走一部分。141 个可比的未标点，其深度均方根从 1.4782 降到 1.3844 mm，超过 0.105 mm 容差的点从 138 个到 138 个。同份总位移按普通固定笔触分配的数值对照为 1.3836 mm，差异小于两次比较的 0.006 mm 误差。当前证据支持向外提了指定点，整片皮肤仍需处理。[模型选稿](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/runtime/formal_001/s02/delivery/lift-guided-4df17ed1f8772e871f8440736e6407a5.blend) · [实收斜侧修前](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/runtime/formal_audit_001/s02/view_09/target_angle_before.png) · [实收斜侧成品](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/runtime/formal_audit_001/s02/view_09/target_angle_preview.png) · [实收全脸](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/runtime/formal_audit_001/s02/view_09/portrait_preview.png)
- **严格轻档。** 插件给出 1.109778 mm 的必要总位移下界，轻档只允许 1.098919 mm。该数值是全笔各点移动距离之和。模型得到结果后没有发送预览或保存，原始网格和形态键逐项相同。[逐格原始行为](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/runtime/formal_001/INDEPENDENT_MODEL_ADJUDICATION.json)

复核重新读取了两版各 158 个源码、2,381 件原件、29 条真实业务请求及三条模型回合的原始事件。两份选稿在选择前都收到六张同稿全套图片，加上随后两张变化图。对两个保存件，从文件重渲的正面、斜侧、全脸三张成品图与模型实收的 PNG 逐字节一致。两次保存的写进程、另进程重开和规划取数所用的独立评分进程身份不同。睑缘、对侧眼与笔触外的坐标逐位保持；已知正常区无超过 0.003 mm 的误移。原回执的终态翻面与接触核验通过。产品受测姿态之外的表情和美术偏好仍待相应证据。三格总窗口 503.58 秒，输入 1,583,270 token、其中缓存 1,420,032，输出 10,036。独立复核全部使用封存件。[复核程序](../verification/m6_partial_light_stroke_029_review/review.py) · [原始文件清单](D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/RAW_INVENTORY.json)

## 一笔轻提能修到哪里

在 029 Face 的 **141 个未标点**上，即使允许每个点独立外移，先放宽 0.003 mm 量测误差，把所有点都拉回容差仍至少需要 165.58 mm 的顶点位移总和。原稀疏轻档整笔上限 18.12 mm。实际用量 10.97 mm；即使全用在这 141 个点上且预先知道每处正常深度，均方根的乐观下限仍是 1.3561 mm。这项下限忽略了标记、边缘、峰值与接触所需的余量。单靠这份轻档授权无法交付整体复原。独立评分还发现全模型中有 30 个受硬保护的下眼睑点与正常参照相差超过 0.108 mm。此数用到了封存答案，只能用于判断本实验能证明什么。[原生复核和额度下界](../verification/m6_partial_light_stroke_029_review/RESULTS.json)

另一个跟实际使用更接近的问题是，已有一稿中心满意，周围还能安全补多少。为此另取 023 **两臂都可用、同姿态且获认可的整片参照**。这是与 029 两点造型不同的任务。Face 原有 210 个有对应关系且位于名义可写区的点。旧笔触既受沿网格距离的范围约束，又受硬边和边缘过渡约束。修前 178 个超差点里，34 个在旧笔触之外。源中已有根据参照深度、单点位移上限和相邻点允许高差计算一笔形状的实现。用独立的边约束逐轮传播法重算，轻档结果与 024 真实 Blender 保存件的全部 29,299 个坐标相同，中档与 025 保存件同样逐点相同。[现有修复计算](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_plugin/local_refine_measure.py) · [独立计算](../verification/m6_partial_light_stroke_029_review/regional_probe.py)

在**保持原笔触内每个点不动**的前提下，另行假设用户明确许可补同一已登记区域的周边。逐点只用公开参照中同层对应有效、仍欠修、与原作用面连通且在原硬边以内的皮肤计算。旧中心和所有原笔触顶点保持旧稿原值，相邻边继续限幅。由此得到两项值得实测的结果。

| 参照和原稿 | 原稿仍超差 | 补周边后预计仍超差 | 预计额外顶点位移之和 | 原稿中心 |
| --- | ---: | ---: | ---: | --- |
| Face，中档 | 125 / 210 | 111 / 210 | 3.512 mm | 仍凹 1.761 mm |
| 雷彻，已有欠修输入，中档 | 4 / 4 | 3 / 4 | 0.829 mm | 仍凹 0.576 mm |

Face 的 14 点在两端都越过量测误差带，对应按源三角分摊约 13.11 mm²。其余 20 个漏点仍受边界限制。雷彻处的网格很稀，只有一个新点可测，不能据此推断整片外观。把旧稿整笔位移总量固定，简单把扩大后的整笔按比例缩小，两个角色的区域均方根反而变差。额外收益来自有依据且另行允许的周边位移。上述新稿只做过数值计算；穿插、法线、实际可见改善、模型是否愿意留，均要在实际 Blender 同稿上检验。[各档、同总量对照及可达范围](../verification/m6_partial_light_stroke_029_review/REGIONAL_LIMITS.json) · [030 实施约定](M6_PLUGIN_REFINE_KEEP_CENTER_030_TASK.md)
