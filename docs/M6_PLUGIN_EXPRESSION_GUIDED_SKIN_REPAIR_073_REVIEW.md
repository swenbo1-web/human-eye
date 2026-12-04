# 073 独立复核 · 着色斑已经能自动选区，真实凹陷的笔触需要照顾邻面

实施交付 `95fd6dd63ee2eddeea090422aa2778a0c7d7e8d4`。规划侧逐件验过 2,514 份原件、747,271,501 字节。普通着色保存与模型实际使用 `1e474096f2a661aa349fdd26f3be6ee662d0f406`，几何与风持保护复查使用 `725668b89a0222b5b7cffc951dee2f93db3e4424`。两个加载清单各 201 个有摘要的产品源已与相应 Git 对象逐一核对。以下把工程存稿、模型亲自完成的动作和规划侧重新打开 Blender 的计算分别记账。 [复核原件](../verification/m6_expression_skin_073_review/REVIEW.json) · [实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_expression_guided_skin_repair_073/REPORT.md)

## 从粗区到可继续编辑的着色稿

在有 790 个许可皮肤顶点的大范围里，插件从原生首个提名 #16606 自行找出 18 个异常面角。冷重开全量稿，开关前后实际改变的法线编码与求值方向正好是这 18 个角。其余 173,490 个角、29,299 个网格点保持。用同机位原图与独立持有的健康对照重算，正面原有 768 个像素、斜侧 691 个像素超过 2/255，修后两视的目标像素全部吻合。健康和只换灯均无提议。这个来自旧 072 的受控例已经把“人工圈到每个角”推进到“插件在粗范围内选择”。它验证了一种确切的着色损伤。风持当稿存在未确认的变换，结论仍是局部证据不足。 [可编辑着色全量稿](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/shading/ordinary/ordinary_001/face/delivery/lift-native-face-073-automatic-corners.blend) · [斜侧修前](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/shading/ordinary/ordinary_001/face/chosen/target_angle_before.png) · [斜侧修后](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/shading/ordinary/ordinary_001/face/chosen/target_angle_preview.png)

正式模型遇到同一类问题时选对了着色层，实际试的是半量。普通服务在最初诊断发了 2 个图片块，随后两次看稿发了 8 个图片块，全程含 6 种不同 PNG。两次看稿的真实客户端调用都只取回包中的文本，正式模型图像输入为 **0**。终答两条可打开的链接均指向修前。它还把相对局部两端连线向外的 0.2044 毫米说成浅凹。第 13 次请求是保存，前 12 次的限额已经用完，实际没有模型成品。复核时先按“看稿图片块”为全程断言得到失败，再按同一份真实请求及回复的操作名分组，得到诊断 2、看稿 8。工程能保存、模型尝试保留、用户收到选稿是三个不同的结果。 [实际客户端逐事件](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/consumer/app_formal_001/s01/app_protocol/RX.jsonl) · [模型原答](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/consumer/app_formal_001/s01/turn_1/FINAL.txt)

## 笑脸几何为什么停在试稿

普通粗定位的第一处覆盖 73 张真伤面中的 64 张。实际修形在粗框内按自己的双视与许可规则绑定 #18641。65 个宽许可顶点中，原笔触有 34 个具备两视证据，31 个位于实际求解孔径。纯几何方法最终只从当稿取得 5 个足够明显的局部下陷点。用真实试稿全坐标重新算 63 张未作标注的受损面，面积 42.702 平方毫米。中心平均凹深 0.884→0.719 毫米，未标面均方根误差 0.23532→0.22371 毫米，改善 0.01161，原门为 0.018。把实际端点、三角面和健康对照重新连起来，有三条新增超限折边。最明显一条的**边上两端都没移动**，相邻面的另外顶点移动使夹角从 5.87° 升到 20.27°。只查保护点坐标或笔触峰值会漏掉这种问题。原稿已精确撤回。 [原生试笔与撤回](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/ordinary_geometry/live_001/smile/local_geometry/RESULT.json) · [折边逐项复算](../verification/m6_expression_skin_073_review/SURFACE_PROBE.json) · [实际试稿斜侧对照](D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/ACTUAL_PREVIEW_IMAGE_AUDIT/oblique_before_left_rejected_right.png)

用普通入口的笔心和 137 个环带点重做四个方向的留出检验，482 张局部有向三角相符。八份同角色其他表情，只有 anger 的误差 0.529 毫米过 0.55 毫米门。其次 laugh 0.815，cry 2.985。原方案需要至少四份，整圈几何拟合自身的误差也达到 1.362 毫米。早期离线笔心的 179 个环带点和 629 张三角属另一组记录。这个新位置的结果不支持把另一表情直接当作缺失皮肤的目标；同角色、同拓扑仍有真实的表情差异。066 的小模型在留出角色也未取得可写收益。本轮不加大模型容量，把局部连续修形作为独立可验证的能力推进。 [八表情复算](../verification/m6_expression_skin_073_review/REVIEW.json) · [066 学习留出结果](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/learning/HOLDOUT_SCORE_001.json)

## 规划侧已在 Blender 试算的改法

把旧笔从当前网格测得的五个位移作为输入，在同一笔触内部沿原生邻边做一次受约束的位移分配。取每个点的位移与原值之差，以及相邻点位移之差的平方和最小，孔径外位移固定为零。用当前网格检查全部相邻面的夹角；健康稿和隐藏区域只用于结果评分。局部邻接可以用来维持编辑过渡，这里选择的一步均匀权重计算仅是本项目的小范围研究实现。[局部网格编辑原始研究](https://igl.ethz.ch/projects/Laplacian-mesh-processing/Laplacian-mesh-editing/) · [可重算的先导](../verification/m6_expression_skin_073_review/surface_probe.py)

下表各列用同一笑脸、同一许可和同一独立健康对照。后两列实际在独立 Blender 5.2.1 临时形态键上求值，关掉回到原始坐标。没有通过普通插件写笔、另存或自然模型选稿。

| 同域实测 | 073 原笔 | 新笔，同总量 | 新笔，同峰值 |
|---|---:|---:|---:|
| 总位移 / 峰值，毫米 | 0.807 / 0.379 | 0.807 / 0.151 | 2.021 / 0.379 |
| 中心仍凹，毫米 | 0.719 | 0.791 | 0.651 |
| 未标区域误差，毫米，修前 0.23532 | 0.22371 | 0.21509 | 0.18528 |
| 超出 0.15 毫米的面积，平方毫米，修前 15.003 | 14.945 | 14.260 | 12.968 |
| 新增超限折边 / 最大折角增加 | 3 / 14.41° | 0 / 2.63° | 0 / 6.77° |
| 原本健康的点移动超过 0.003 毫米 | 0 | 1，最大 0.00360 毫米 | 4，最大 0.00902 毫米 |

同总量的分配首次在这个已知样本越过原整片改善门，中心抬得比旧笔少。同峰值方案用了约 2.50 倍总位移，中心与覆盖改善更大，但多带动了几处健康点。两项均在原有 31 点内，未出现新的超差外凸或翻面；本先导未重复产品的连续可见性、接触与实际用户视觉检验。试算后原文件摘要和所有点恢复。 [独立 Blender 求值](../verification/m6_expression_skin_073_review/NATIVE_PROBE.json) · [重现入口](../verification/m6_expression_skin_073_review/blender_check.py)

为检验通用性，另核过 017 衣身凹陷的三份公开场景摘要。修前与受损网格 27,304 点、53,264 张有向三角和原边对应；已有普通观察定位了衣身内部的局部下陷。该处真实改动 46 点，峰值 20.674 毫米，另有原本正常的衣褶与真前景作对照。它与笑脸的大小、表面和拓扑都不同。只把旧公开观察作为下一轮的粗定位来源，健康对照、损伤清单和制作配方留在评分侧。衣身的合法写入范围和实际收益尚待验。 [017 原观察](D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/scene/runtime/live_engineering_001/ud60bbde51fa4/B/CLIENT_ACTION_09.json) · [074 实施方案](M6_PLUGIN_CONTINUOUS_SURFACE_STROKE_074_TASK.md)
