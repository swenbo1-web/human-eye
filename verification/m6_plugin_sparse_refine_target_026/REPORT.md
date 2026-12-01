# 026 · 少数造型目标可以指导局部试笔

**结论**。Face 的三个指定点均达到造型容差。Yunhex 的两个指定点仅一个达到容差，三个原本明显凹陷的可写点中还有两个超差。两例未标区相对于同剂量固定笔触的改善均小于配对量测误差。候选只支持已登记目标的一次有界试笔。留出工程门失败，三个正式模型格均未投递。

## 来源与范围

- 基线验收 `857aa2b9de859980562ee4392a5a876e6b44e9ef`，原产品 `8fb8c5bf440548518543c8417f6c7f799f371fc6`。产品首版 `3b122b74bf089745e4c4911ba103bd5bdf6a4403`。最终隔离版本 `dadfd748756df30c27b8bfa80c153effbab3a531`，产品源码摘要 `bcac612050fb9e57f4e4c27f2884803044782cb052eb0169f889766011a0a8b4`。
- 025 Face 同源损伤用于开发回归。Yunhex 019 的已资格皮肤与视角是第二来源。本轮只在同源副本制造一次浅凹，保留未造样的正常态。Richie 原登记范围只支持三个原生控制点，留档为输入资格不足。构造和选源在候选结果前冻结。 [公开输入](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/fixture_026a/PUBLIC_INPUTS.json)
- Face 三个模拟目标分别将原健康轴向差指定至四分之一行程。Yunhex 两个模拟目标依据扣留对应点制作。候选仅收到当前资产、许可范围、双机位和少点的原生面、重心、目标像素窗。健康全表面仅在独立出题、评分、整面参照对照中读取。每个工程条件只有一次中档试笔，授权半径 8.5 毫米，峰值上限 1.020 毫米。
- 插件在 `human_eye_local_refine` 新增按登记目标的 `measure_sparse` 和 `repair_sparse`。把固定机位的原像素窗换成有符号的外移区间，再沿原笔触包络分配位移。只有低界越过 0.105 毫米、区间足够窄且同层射线能查证时才按目标外移。用安全侧的低界处理像素误差，因而仍可能欠到位。原美术提拉与整面参照意图可继续使用。用户没有给出风持目标。

## 原生取证与成品

独立核对以原 Blender 正投影和真源面为准。Face 正面轴向变化为 0 像素/毫米，斜侧约 9.96 像素/毫米。原图每轴半窗 0.5 像素，登记目标量化到 1/8 像素。Face 三个外移区间约为 0.650–0.751、0.507–0.607、0.565–0.665 毫米。Yunhex 两个区间约为 0.379–0.543、0.145–0.309 毫米。Face 和 Yunhex 首登记点都在整脸画面右侧。角色左侧来自各自的朝向登记。近面、边界、裁窗换算、过期引用、双视相同、冲突、精度不足、错层与遮挡均有独立反例或控制。 [原生投影证据](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/projection_readonly_004/INDEX.json)

| 实际工程结果 | Face | Yunhex |
| --- | ---: | ---: |
| 造型指定点在 0.105 毫米内 | 3/3 | 1/2 |
| 中心轴向健康残差，修前 → 少点一笔 | 2.779 → 2.131 毫米 | 0.468 → 0.141 毫米 |
| 固定中档 / 整面参照中档中心残差 | 1.784 / 1.761 毫米 | −0.031 / 0.005 毫米 |
| 原本明显凹陷的可写点仍超差 | 183/183 | 2/3 |
| 少点 / 同剂量固定的未标区平均绝对误差 | 1.119603 / 1.120957 毫米，138 点 | 0.001023 / 0.001152 毫米，8 点 |
| 未标区改善 / 配对量测误差 | 0.001354 / 0.006 毫米 | 0.000130 / 0.006 毫米 |
| 实际发生位移的控制点 / 峰值 | 144 / 0.720 毫米 | 10 / 0.391 毫米 |
| 原生边缘最大斜率 | 0.340 | 0.104 |
| 明显剩余凹陷面积 / 生成超差过填面积 | 168.21 / 0 平方毫米 | 36.13 / 0 平方毫米 |

Yunhex 整面参照使原有 3/3 超差点归入容差，先于少点写入完成独立重开并证明一笔可达。Yunhex 的 8 个未标可比点中，原有显著凹陷为 0 个。Face 在同一峰值上限下本来就无法一次完全恢复。少点总位移分别为 23.84155 与 1.06408 毫米。等剂量基线用独立原生浮点复算，将固定笔触的幅度调到同样总量。固定中档的真实落盘另有原件。等剂量复算未另外写盘或检查接触。 [Face 逐点评分](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/face_sparse/truth_026/INDEPENDENT_SCORE.json) · [Yunhex 逐点评分](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/holdout_sparse/truth_026/INDEPENDENT_SCORE.json)

两份工程成品均经正常插件另存，再由独立 Blender 重开核有效坐标、基形和可编辑形态键，评分另用独立进程。硬保护和笔触外坐标逐值相等。Face 和 Yunhex 已知正常点分别检查 29,012 和 26,811，超过 0.003 毫米的误移均为零。Face 340 个变动三角进入终态检查，2,393 对窄相。Yunhex 37 面，307 对。两份均无新增横穿、新边界接触、翻面和未决接触对。过程扫掠、其他姿态和用户审美未测。

| 研究成品 | 可编辑文件 | 正面全脸修前和当前 | 斜侧局部修前和当前 |
| --- | --- | --- | --- |
| Face | [打开 .blend](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/face_sparse/delivery/lift-engineering-026.blend) | [修前](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/face_sparse/COMPLETE_VIEW/portrait_before.png) · [当前](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/face_sparse/COMPLETE_VIEW/portrait_preview.png) | [修前](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/face_sparse/COMPLETE_VIEW/target_angle_before.png) · [当前](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/face_sparse/COMPLETE_VIEW/target_angle_preview.png) |
| Yunhex | [打开 .blend](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/holdout_sparse/delivery/lift-engineering-026.blend) | [修前](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/holdout_sparse/COMPLETE_VIEW/portrait_before.png) · [当前](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/holdout_sparse/COMPLETE_VIEW/portrait_preview.png) | [修前](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/holdout_sparse/COMPLETE_VIEW/target_angle_before.png) · [当前](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_002/holdout_sparse/COMPLETE_VIEW/target_angle_preview.png) |

## 客户端、修复与成本

真实 Blender＋普通生产 stdio 的正常、冲突、无目标三项控制均停在原样。025 四种错参在等价轻档现场 4/4 不写入。实际按回复执行合法读取，并在明确撤回轻档后试了合规复测。另稿引用保持原字节并被拒绝。实际隔离 Codex 客户端 2/2 零模型通过，目录与生产服务一致，一项取得有限深度、一项收到无目标结论。端到端两格合计 25.189 秒，两条实际客户端读取分别 307.878 与 236.990 毫秒。没有从预飞取得模型视觉判断。 [参数回放](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/arguments_003/argument_replay/RESULT.json) · [真实客户端](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/runtime/app_qualification_001/RESULT.json)

| 同一普通入口的实际一笔 | Face | Yunhex |
| --- | ---: | ---: |
| 少点全窗，含开启、读取、求解、制图、另存、收尾和产品独立重开 | 20.568 秒 | 23.343 秒 |
| 已记录的不互叠普通 RPC 等待 | 17.416 秒 | 19.680 秒 |
| 候选预览内投影 / 求解 | 56.40 / 40.82 毫秒 | 67.47 / 38.52 毫秒 |
| 修前渲染 / 当前首看渲染处理 / 完整六图复用 | 3.538 / 4.266 / 0.029 秒 | 4.883 / 5.399 / 0.067 秒 |
| 终态几何检查 / 产品独立重开 | 0.620 / 1.342 秒 | 0.130 / 1.266 秒 |
| 首看 PNG / 完整复看 PNG | 1,437,198 / 4,481,683 字节 | 4,675,258 / 8,579,002 字节 |
| 固定中档 / 整面参照全窗 | 19.872 / 20.504 秒 | 23.369 / 48.197 秒 |

上表的子阶段已包含在全窗。四条对照加五条最终处理总窗合计 178.612 秒。首版还保留 21.715 秒的三条普通控制。两次成功错参回放另计 19.006 和 20.061 秒。源夹具制作、原生读回、独立评分、导出和取证的各子进程见原始清单。取证窗口有重叠，逐项数据不解释为整批总钟。模型正式投递 0/3，实际输入、缓存、输出、付费调用、训练均为零。 [分段与线包](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/ENGINEERING_RESULT.json) · [正式格决议](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/runtime/MODEL_DECISION.json)

首版为了取同机位射线临时把原场景对象链接到演播场景。真实普通 GUI 中只读后的下一条请求误触发外部编辑保护。最终版用与渲染器同一相机位姿数学，在当前原生视图层做射线读取。渲染和视图层可见网格集合不一致时返回未知。新旧原件均保留。恢复保持固定笔触和整面参照的求解代码。第一轮参数回放驱动的旧路径变量错误、Face 自写原生射线预飞的三个失败及 Wind 保存态编辑模式首查拒绝都入账。未观察到可用的本对话 Agent Learning 绑定。 [首版普通反例](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/engineering/live_001/holdout_normal_control/PREVIEW.json) · [只读副作用修复控制](/D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026/projection_readonly_004/INDEX.json)

风持只读核对三视首个射线都命中同一原生主皮肤面。正面与全脸在已登记方向均为 0 像素/毫米，斜侧为 10.704 像素/毫米。位置在画面右侧。相机表的角色侧标注与历史任务称呼不同，未独立确认解剖侧。投影说明了哪些角度可量形状，薄层、纹理和着色仍可影响所见。风持的两份匿名稿保持原样，本轮未登记目标、未写网格。正式桌面、部署、远端和原资产无变更。
