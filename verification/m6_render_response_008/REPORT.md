# M6-RENDER-RESPONSE-008 实施报告

2026-11-20。起点 `9047f179c01de3f699a61a6ffda5a9aab45645bf`，合同 `b5655706975f1f1469e9f274fc9b8e9105973bb8`。复用 007 的 cat_transfer 个案、源 ID、编辑边界、相机与隔离后台 Blender。固定提交和一次规划回报回执记录在提交后交接。

## 结果与去留

两张斜视图生成的首版提案通过实际保存回读质量门槛。受损 43 点的 RMSE 下降 **35.0684%**，F384 下降 **33.0603%**，正常可编辑 231 点误改 RMS 为 **0.00524680ℓ**，低于 0.01450608ℓ 限值。技术保护和接触检查 22/22 通过。两张拟合图的整图 RGB 误差下降 7.6582%，留出正面图下降 1.7094%。

采用编译版探针 PNG 解码。实际求解进程用时 7.799233 → 0.464207 秒，减少 94.05%。12 张完整 RGB 数组、响应数组、位移与实际保存回读一致。这个采用决定限于该开发个案的研究入口。跨谱系盲测、原生 A/B 和小模型选型留待独立复核决定。 [STAGE_DECISION.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/STAGE_DECISION.json>)

## 输入、权重与预登记

固定 pair `cat_reference_roi0_c0_r0_a0_pair`，属于 007 既有开发反例及此前使用过的验证材料。7207 点、14410 三角、F384、I274，B0/B1 分别 53/57 点。单位为 source_native，物理比例未标注，沿用固定局部均边长 ℓ=0.002567906610453878 和单次、累计位移预算 ℓ。

生成输入为实际当前几何、F/I 和边界、冻结的两斜视相机及四张 007 匹配 PNG。生成阶段重新计算逐视图可见性、注意力及区域，实际数值读取清单只有当前 packet 和两斜视 PNG。沿用 007 导出/渲染器时，将只读当前 blend 用作 worker 保护哨兵，生成过程未打开原始正常模型。此前三个视角的聚合结果、原提案、格点反演、正常 3D/受损标签均未进入生成。 [INPUTS.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/INPUTS.json>) [EXECUTION_FREEZE.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/EXECUTION_FREEZE.json>)

先用两视图像素中心深度栅格取可见三角，固定 DN2 门槛，像素差按顶点入射可见面积归一。小于 16 像素的入射面积按比例衰减，各顶点取两视最大稳健值。I 内正值按降序及源 ID 位次限 69 个核心。q90 截断平方根种子，经两轮相邻平均，每轮保留 0.5 自值。I 外强制零，靠边权重再乘 0.5，最大权重归一至 1。附近零注意力支持点用于诊断，保留范围 0.032 source-native。 [PLAN.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/PLAN.json>) [WEIGHTS.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/WEIGHTS.json>)

|两视图范围|点数|TP|FP|FN|
|---|---:|---:|---:|---:|
|side 可编辑可见|257|43|214|0|
|45° 可编辑可见|263|43|220|0|
|side 可编辑正注意力|65|43|22|0|
|45° 可编辑正注意力|60|43|17|0|
|可编辑正注意力并集 / 核心|67|43|24|0|
|正权重 / 实际保存变化点|131|43|88|0|

两视改动像素分别为 2,734 和 3,104，均有栅格归属。扩散使 64 个零注意力点具有正权重，正常区影响由 RMS、p95 和最大值实测。452 个附近低差可见几何支持点均不属于 S43，作为诊断而未改变权重。

## 实际探针与解

从同一保存初态沿世界 X/Y/Z 分别施加正负 h，h=0.08ℓ=0.00020543252883631024，单个点按权重缩放。六份隔离保存分别磁盘重开导出和渲染两张 640×640 斜视图，共 12 张。拟合掩膜取当前可见且入射正权重顶点的三角像素，再以 Chebyshev 半径 4 像素膨胀。side 取样 21,115 像素，45° 19,622 像素，两视共 122,211 个 RGB 标量，等权保留有符号通道。

以 (I₊−I₋)/(2h) 构造响应，拟合参考减当前的残差，按峰值相对阈值 0.08 及 h 步长下的响应 RMS ≥0.05 DN 截断。h 步长尺度的奇异值为 915.923609、751.587945、690.909729 DN，对应 RMS 2.620017、2.149932、1.976360 DN，三方向均保留，条件数 1.325678。右奇异向量见求解证据。相同响应矩阵与秩的零残差控制返回 [0,0,0]。

有界解 d=[−0.0000625856344372, −0.000104618297706, +0.0000446214665333] source-native，‖d‖=0.05055449ℓ，未触发 0.35ℓ 径向限幅。拟合样本的线性预测残差 RMS 为 2.973098 → 2.497149 DN，MAE 为 0.996612 → 1.000584 DN。实际保存结果以独立整图和私有几何评价。131 点位移均为 wᵢd，冻结后才绑定正面 PNG 并渲染最终三视图。 [PROBES.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/PROBES.json>) [SOLUTION.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/SOLUTION.json>) [PROPOSAL_FREEZE.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/PROPOSAL_FREEZE.json>)

## 独立评价

基线为 007 已保存、回读和渲染的 no-op。评估器先按冻结载荷重建完整 float32 原生坐标并验证实际回读，随后打开前视 PNG，再读取私有正常 3D 和 S43。每图误差覆盖 1,228,800 RGB 标量。整图 MAE 由整数绝对误差和除以对应分母。

|范围|no-op RGB 绝对和|最终 RGB 绝对和|分母|最终 MAE DN|下降|
|---|---:|---:|---:|---:|---:|
|forearm_side|67836|60132|1228800|0.048935546875|11.356802%|
|forearm_45|54308|52658|1228800|0.042853190104|3.038226%|
|forearm_front|70026|68829|1228800|0.056013183594|1.709365%|
|拟合两视图|122144|112790|2457600|0.045894368490|7.658174%|

下表列实际回读 RMSE / p95 / max。正常 341 和 I231 基线误差均为 0，最终正常域误差与误改位移相同。

|区域|基线 source-native|最终 source-native|最终 /ℓ|
|---|---:|---:|---:|
|support_43|0.000191901669 / 0.00037125766 / 0.000398009508|0.000124604778 / 0.000248123576 / 0.000299819478|0.0485238744 / 0.0966248441 / 0.116756379|
|observation_384|6.42166089e-05 / 0.000138152464 / 0.000398009508|4.29863857e-05 / 7.6537452e-05 / 0.000299819478|0.0167398555 / 0.0298053877 / 0.116756379|
|normal_341|0 / 0 / 0|1.10892665e-05 / 2.46403939e-05 / 9.31455373e-05|0.00431840724 / 0.00959551792 / 0.0362729458|
|normal_editable_231|0 / 0 / 0|1.34733012e-05 / 3.4807969e-05 / 9.31455373e-05|0.00524680344 / 0.013554998 / 0.0362729458|

所有域外原生 float32 坐标逐位保持。源 ID、矩阵、拓扑、UV/材质及其他场景对象通过保护验收。无新增退化、翻转和额外接触对，精确扫描记录关系变化 0。实际最大位移 0.0001298188260 source-native（0.05055434ℓ）。874 条 incident 边梯度 p95=0.01550306、max=0.10869582，116 条域边界边的梯度 p95=0.00102285、max=0.00394085。受影响面法线角 p95=1.17071°、max=5.05328°。各域位移分布、XYZ 分量和完整技术记录随独立评价交付。 [EVALUATION.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/EVALUATION.json>)

冻结后通过私有目标计算固定权重连续诊断。在正常误改及位移范数限值内，几何最优共享向量的 S43 改善上限为 48.2136%，同一实际方向仅放大时为 48.1881%。诊断忽略接触和量化，未回填生成器，也未执行额外放大试验。

## 单变量优化和完整成本

首版 12 张探针 PNG 解码耗时 7.503627 秒，SVD 和残差拟合约 0.007448 秒。只将这 12 次解码替换为本地编译 Pillow 13.0.0，保留源 SHA、CRC、RGB 格式和扫描行约束。四张原始 PNG 仍走首版权重入口，求解和全部实际保存证据保持。优化重算使用同一保存探针图，未再次调用 Blender。

独立等价校验 55/55 通过。12 对完整 RGB 共 14,745,600 个标量逐位相同，掩膜、响应和残差数组、SVD、d 与载荷均一致。优化载荷重构了现有完整原生回读，并复用同一三张最终 PNG 和相机身份。两版独立输出和源冻结保留。 [OPTIMIZATION_PLAN.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/OPTIMIZATION_PLAN.json>) [OPTIMIZATION_EQUIVALENCE.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/OPTIMIZATION_EQUIVALENCE.json>)

|监控根|首版/优化|墙钟 s|树 CPU s|峰值树 RSS B|
|---|---|---:|---:|---:|
|bind_001|首版输入绑定|2.331000600|0.421875|79200256|
|execution_freeze_001|首版预登记|0.394136000|0.203125|160038912|
|weights_001|首版权重|3.412137800|3.265625|124116992|
|probes_001|首版六个探针|5.390292500|4.500000|481619968|
|solve_001|首版实际求解|7.799233300|7.625000|65830912|
|proposal_freeze_001|首版提案冻结|0.172129200|0.125000|43159552|
|bind_holdout_001|首版留出绑定|0.174011900|0.109375|43085824|
|final_001|首版最终保存/读/渲染|1.720560000|1.500000|459886592|
|eval_001|首版独立验收|1.214133000|1.062500|144846848|
|optimized_solver_001|优化实际求解|0.464206600|0.375000|66691072|
|compare_optimization_001|优化独立等价验证|7.966056800|7.875000|53772288|
|weights_reuse_001|身份复用权重|0.446246900|0.281250|72175616|
|final_reuse_001|身份复用最终输出|0.233791900|0.171875|45834240|

首版冷路径串行监控根合计 22.607634300 秒、树 CPU 18.812500 秒。将实测优化求解替入首版合计得到 15.272607600 秒的冷路径估算，优化后的整条冷路径未重跑。系统文件缓存状态未测。优化解码体 0.114510 秒、CPU 0.125 秒，完整求解树 RSS 从 65,830,912 增至 66,691,072B。两次精确复用均新增 Blender 0。

本批新增两个 Blender 进程，共 21 个逻辑操作（7 写、7 读、7 渲染），15 张实际渲染图（12 探针、3 最终）。探针进程墙钟 5.070372 秒，最终进程 1.512600 秒，合计树 CPU 5.000000 秒，最高 Blender 进程树 RSS 432,996,352B。写、读、渲染均由同 PID 重开磁盘文件，worker 继承的 fresh-process 首行文案与本次实际执行区分。分步 CPU 和墙钟增量已包含在进程范围内。

源码预检发现定位查询和 CIM 字符串引号错误，均在首版执行冻结前修正。实际监控任务均成功，未触发实际写入恢复。已有文件复用核验了绑定身份。新增模型、训练、付费 API、正式部署均为 0。全任务 CPU/RSS、宿主及协作模型用量、供应商费用保持未知。 [COSTS.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/COSTS.json>) [IMPLEMENTATION_NOTES.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/IMPLEMENTATION_NOTES.json>)

## 运行与交付

实际运行通过 `run_measured.py` 启动各组件。首版依次用 `weights.py bind`、`freeze_response.py execution`、`weights.py weights`、`engine.py probes`、`solver.py`、`freeze_response.py proposal`、`freeze_response.py holdout`、`engine.py final`、`evaluate_response.py`。独立评价参数绑定实际 writer/reader/render 回执，全部运行命令随各监控根保存。优化在新输出命名空间运行 `optimized_solver.py`，用 `verify_optimization.py` 核验。已有完整批次可调用 `engine.py final` 核验并复用，冻结求解结果作为证据保留。

最终交付核验 100/100。007 清单中 1,151 个历史成员的 77,518,920B 全部保持原字节。008 清单包含本批本地隔离工件，原 007 大数据经引用绑定，固定 Git 仅登记根层可交付文件。默认 Git 格式检查保留逐行 CRLF 提示。cr-at-eol 检查仅报告三份冻结求解相关源码的 EOF 空行，实际执行字节完整保留。 [DELIVERY_VERIFICATION.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/DELIVERY_VERIFICATION.json>) [MANIFEST.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/MANIFEST.json>) [HANDOFF.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/HANDOFF.json>)

- 最终实际模型与独立回读。 [保存模型](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/private/f/final/model.blend>) [实际回读](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/private/f/final/batch_attempts/read00/readback.npz>) [冻结位移载荷](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/private/solution/weighted_delta.npz>)
- 最终两张拟合图和留出正面图。 [current_forearm_side](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/private/f/final/batch_attempts/render00/images/forearm_side.png>) [current_forearm_45](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/private/f/final/batch_attempts/render00/images/forearm_45.png>) [current_forearm_front](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_response_008/private/f/final/batch_attempts/render00/images/forearm_front.png>)
