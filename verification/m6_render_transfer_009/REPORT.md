# M6-RENDER-TRANSFER-009 迁移验证

2026-11-20。固定父提交 `f2fdaeebf459a13796de73f24878bb858a363c4a`，合同 `33556dceb2f4969b4d3b1bcc316de2a4b4f06215`。固定提交及唯一规划回报见交接。

**本轮按约定通过，损伤 2/2、正常对照 2/2。** Horse 和 face 损伤案实际回读的全部受损点 RMSE 分别下降 37.77% 和 40.23%。两个正常案全源原生坐标逐位保持，实际修改为零，独立正常基线与最终三视图 RGB 整数差全部为零。四案技术检查各 22/22 通过。

face 的三视图误差均增加，前视留出增加 8.56%。horse 前视留出改善 2.61%，两张拟合图合计误差增加 138。几何验收与实际图像表现按各自指标记录。两组曾参与 DATA001 开发，正常图也曾被观察。此次范围为这两个固定谱系的四个条件。 [STAGE_DECISION.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/STAGE_DECISION.json>)

## 冻结输入与回归

按 DATA001 冻结索引 SHA256 取原顺序第 0 和第 192 项，分别为 `horse_reference_roi0_c0_r0_a0_pair` 和 `face_reference_roi0_c0_r0_a0_pair`，各用同组正常观测作独立对照。每案分别真实构造、保存、独立进程回读并渲染参考与当前。F384，I 由 F 内局部边的边界端点和一环剔除，各案 ℓ 从保存后的当前网格内 F 边重算。源单位为 source_native，物理比例未标注。

|案例|源点 / 三角|F / I|B0 / B1|ℓ source-native|S / 正常可编辑|
|---|---:|---:|---:|---:|---:|
|horse_damage|8431 / 16843|384 / 217|88 / 79|0.021698840816969|31 / 186|
|horse_normal|8431 / 16843|384 / 217|88 / 79|0.021707063543382|0 / 217|
|face_damage|29299 / 57836|384 / 220|86 / 78|0.10016311552311|35 / 185|
|face_normal|29299 / 57836|384 / 220|86 / 78|0.10015414181049|0 / 220|

每案按实际当前 F 的中心、平均单位顶点法向、切向 PCA 和 1.5 倍局部范围构造匹配三视图。数据准备端封存正面图与三维目标。生成入口只接当前几何、ROI/编辑边界及两对斜视图。两个正常案的参考与当前为各自独立保存、独立进程渲染。四份提案整体封存后才进入最终前视处理和私有评价。 [PLAN.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/PLAN.json>) [SOURCE_FREEZE.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/SOURCE_FREEZE.json>) [EXECUTION_FREEZE.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/EXECUTION_FREEZE.json>) [ALL_PROPOSALS_FREEZE.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/ALL_PROPOSALS_FREEZE.json>)

新四案前，归档 008 数值回放 30/30 通过，22 个权重数组、8 个拟合数组和 2 个载荷数组及其归档逐字节相同，完整实际原生回读按相同载荷重建。评价与零载荷预检 38/38 通过，含原 008 非零实际模型、技术与几何评分和三视图误差等价，及合法最小 I 占位、错误 ID、伪造非零载荷和空支持等条件。零支持的误差、召回及恢复百分比记未定义。量化到零或超出 I 的注册损伤点仍保留在分母，本批 31 和 35 个损伤点均未发生该情况。 [ALGORITHM_PREFLIGHT.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/ALGORITHM_PREFLIGHT.json>) [ZERO_CAT_PREFLIGHT.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/ZERO_CAT_PREFLIGHT.json>)

## 生成与实际保存

固定 008 数值方法。斜视像素中心按可见三角归属，DN2 门槛、面积稳定、69 点核心上限、q90 截断平方根种子、两轮 0.5 邻接扩散和边界衰减保持。0.032 source-native 支撑半径只用于诊断。六个独立探针为 ±0.08ℓ 的世界轴扰动，拟合掩膜为当前正权重可见三角像素外扩 4 像素，保留有符号 RGB。截断 SVD 相对阈值 0.08，探针步长下平均响应阈值 0.05 DN，向量限幅 0.35ℓ。四案保持单次/累计预算 ℓ 和正常可编辑 RMS 限 0.014506080599458708ℓ。12 张探针沿用 008 编译 PNG 解码，原始四张图仍用 008 权重入口的原解码。

|案例|正注意力 I / 核心 / 正权重|RGB 拟合样本|秩|世界 d，source-native|‖d‖/ℓ|实际改动 TP/FP/FN|
|---|---:|---:|---:|---|---:|---:|
|horse_damage|50 / 50 / 121|153414|3|[-0.000681625322, 0.000857166458, 7.0028907e-05]|0.050573389|31 / 90 / 0|
|horse_normal|0 / 0 / 0|0|0|[0, 0, 0]|0|0 / 0 / 0|
|face_damage|51 / 51 / 121|108780|3|[-0.00421846006, 0.000267628136, 0.00639654352]|0.0765450845|35 / 86 / 0|
|face_normal|0 / 0 / 0|0|0|[0, 0, 0]|0|0 / 0 / 0|

四案同矩阵零残差控制均为精确零。两个正常案权重全零、实际信号秩零，写入器收到最小可编辑源 ID 与精确三分量零载荷，仍完成实际保存、磁盘重开、回读及三视图最终渲染。每个损伤案分别保存 121 个提交源点，域外原生坐标全源验证。各案实际回读保持源 ID、矩阵、拓扑、其他对象及 UV/材质。新退化、翻转、额外接触对和关系变化均为零。

## 独立评价

|案例|S RMSE 下降|F RMSE 下降|正常 I RMS / ℓ|正常 I p95 / ℓ|正常 I 最大 / ℓ|技术|合同验收|
|---|---:|---:|---:|---:|---:|---|---|
|horse_damage|37.771805%|34.599587%|0.00516766136|0.0136110038|0.0315161152|pass|通过|
|horse_normal|未定义|未定义|0|0|0|pass|通过|
|face_damage|40.225097%|35.329396%|0.00776567138|0.0206322989|0.0425379145|pass|通过|
|face_normal|未定义|未定义|0|0|0|pass|通过|

三域门槛同时要求全部 S 点 RMSE 下降至少 30%、F RMSE 严格下降，且正常 I 位移 RMS 在限内。正常对照使用全源原生保持、零实际修改、与独立正常参考的三图精确 RGB 零差及技术通过。以下为全部四域基线和结果的 RMSE / p95 / max。正常区域的目标误差在四案均等于其实际误改位移。

|案例|评价域|基线 source-native|最终 source-native|最终 /ℓ|
|---|---|---:|---:|---:|
|horse_damage|support_31|0.00136505677 / 0.00263157305 / 0.0031317418|0.000849450192 / 0.00177601633 / 0.00229050522|0.0391472613 / 0.0818484427 / 0.105558875|
|horse_damage|observation_384|0.000387851921 / 0.000579949343 / 0.0031317418|0.000253656758 / 0.000370915209 / 0.00229050522|0.011689876 / 0.0170937799 / 0.105558875|
|horse_damage|normal_353|0 / 0 / 0|8.13953697e-05 / 0.000151027041 / 0.000683863166|0.00375113908 / 0.00696014329 / 0.0315161152|
|horse_damage|normal_editable_186|0 / 0 / 0|0.000112132261 / 0.000295343006 / 0.000683863166|0.00516766136 / 0.0136110038 / 0.0315161152|
|horse_normal|support_0|未定义 / 未定义 / 未定义|未定义 / 未定义 / 未定义|未定义 / 未定义 / 未定义|
|horse_normal|observation_384|0 / 0 / 0|0 / 0 / 0|0 / 0 / 0|
|horse_normal|normal_384|0 / 0 / 0|0 / 0 / 0|0 / 0 / 0|
|horse_normal|normal_editable_217|0 / 0 / 0|0 / 0 / 0|0 / 0 / 0|
|face_damage|support_35|0.00724505389 / 0.0145846471 / 0.0155539736|0.00433072395 / 0.00808569106 / 0.00918787523|0.0432367137 / 0.0807252352 / 0.0917291279|
|face_damage|observation_384|0.00218730845 / 0.00264697388 / 0.0155539736|0.00141454559 / 0.00356345546 / 0.00918787523|0.01412242 / 0.0355765238 / 0.0917291279|
|face_damage|normal_349|0 / 0 / 0|0.000566317503 / 0.00128083922 / 0.00426073005|0.00565395255 / 0.0127875337 / 0.0425379145|
|face_damage|normal_editable_185|0 / 0 / 0|0.00077783384 / 0.00206659534 / 0.00426073005|0.00776567138 / 0.0206322989 / 0.0425379145|
|face_normal|support_0|未定义 / 未定义 / 未定义|未定义 / 未定义 / 未定义|未定义 / 未定义 / 未定义|
|face_normal|observation_384|0 / 0 / 0|0 / 0 / 0|0 / 0 / 0|
|face_normal|normal_384|0 / 0 / 0|0 / 0 / 0|0 / 0 / 0|
|face_normal|normal_editable_220|0 / 0 / 0|0 / 0 / 0|0 / 0 / 0|

完整逐案证据还记录基线 /ℓ、域位移分布、活动和两视图注意力覆盖、迭代零控制、边界梯度、接触及 XYZ 分量。此处为最后保存文件相对于独立初态的实测。

|案例|side 整数差|45° 整数差|拟合合计整数差|前视留出整数差|
|---|---:|---:|---:|---:|
|horse_damage|56863 → 57902|25102 → 24201|81965 → 82103|50888 → 49560|
|horse_normal|0 → 0|0 → 0|0 → 0|0 → 0|
|face_damage|44846 → 45832|14460 → 14629|59306 → 60461|57377 → 62289|
|face_normal|0 → 0|0 → 0|0 → 0|0 → 0|

单视图的整图误差分母为 1,228,800 个 RGB 标量，拟合两图合计 2,457,600。独立 Pillow 重算保留各项 MAE。两正常案的独立初态和参考三视图整数误差分母相同且分子均为零，归一比记未定义。

## 实际运行成本

|案例|准备墙钟 s|生成墙钟 s|最终与评分 s|完整算法冷路径 s|冷路径树 CPU s|冷路径峰值树 RSS B|实际复用 s|
|---|---:|---:|---:|---:|---:|---:|---:|
|horse_damage|8.780782|11.753182|3.599036|15.352218|15.578125|565272576|0.666031|
|horse_normal|8.821249|11.364467|3.021873|14.386339|14.640625|558366720|0.664737|
|face_damage|10.369213|13.967493|5.743121|19.710614|20.671875|616632320|0.731152|
|face_normal|9.554659|13.680235|4.220860|17.901095|19.140625|621346816|0.730348|

实测采用编译探针解码的完整算法冷路径，四案实际生成与最终评价的非重叠分段墙钟合计 67.350267 秒，另计独立准备后合计 104.876171 秒。四案封存带来的等待及其他案件的运行在各案的真实跨度中另列。此处冷指各案输出和解码缓存从空开始，系统文件缓存未控制。四次复用验证仅核验已保存绑定，新增 Blender 均为零。

|案例|权重与原图 s|6 探针 s|求解进程 s|内层 PNG 解码 s|提案冻结 s|最终写/读/渲染 s|独立评价 s|
|---|---:|---:|---:|---:|---:|---:|---:|
|horse_damage|5.372699|4.845551|0.668118|0.092636|0.391576|2.059613|1.263343|
|horse_normal|5.093661|4.822105|0.611225|0.092683|0.390962|2.006200|0.736379|
|face_damage|3.127637|9.118311|0.744091|0.109141|0.513795|2.807517|2.659900|
|face_normal|3.042145|9.118317|0.616753|0.094446|0.450958|2.872087|1.021401|

32 个真实 Blender 进程均成功，其中准备 24、探针批处理 4、最终批处理 4。总计 108 个逻辑作业步骤，准备 24，算法 84。84 张真实渲染图包含准备 24、探针 48、最终 12，输入目录中的斜视图副本按原图身份绑定。准备读回采用独立进程。算法读回和渲染在同一拥有进程逐步从磁盘重开，旧 reader 的首行说明按冻结字节保留。Blender 进程合计 68.454480 秒、树 CPU 51.453125 秒、峰值树 RSS 500,957,184B。阶段监控树包含其子进程，嵌套的分步墙钟或资源快照不再累加。

008 归档算法预检 001 在求解完成后因 WindowsPath 元数据序列化失败，修正后 002 因前次缓存的 PLAN 条件标签已改变而拒绝复用。两个失败监控、首版中间输出和后续 003 完整成功均保留。四案主流程及所有 Blender 作业未失败。揭晓后四案只做身份复用检查。全任务 CPU/RSS、根和协作用量、供应商费用未测。模型、小模型、Pro、训练、付费调用及正式部署均为 0。 [COSTS.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/COSTS.json>) [IMPLEMENTATION_NOTES.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/IMPLEMENTATION_NOTES.json>)

## 入口、结果与范围

共用入口为 `run_measured.py` 监控 `run_case.py generate --case <id>`，在 `freeze_transfer.py seal` 之后运行 `run_case.py finish --case <id>`。已有结果的只读身份复用用 `run_case.py reuse --case <id>`。准备入口为 `assets_prepare.py <id>`。清单留存实际调用、数据、源码及回执。

交付完整性核验 136/136。本轮只有固定算法的迁移，原生 A/B、小模型选型、针对揭晓结果的调参或重新选案、进一步优化、正式部署均未运行。结论覆盖两个已使用过的开发谱系的一次固定损伤与一个正常对照。 [DELIVERY_VERIFICATION.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/DELIVERY_VERIFICATION.json>) [MANIFEST.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/MANIFEST.json>) [HANDOFF.json](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/HANDOFF.json>)

- horse_damage。 [实际最终模型](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/horse_damage/f/final/model.blend>) [全源回读](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/horse_damage/f/final/batch_attempts/read00/readback.npz>) [完整分项评价](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/horse_damage/EVALUATION.json>) [实际留出图](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/horse_damage/f/final/batch_attempts/render00/images/forearm_front.png>)
- horse_normal。 [实际最终模型](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/horse_normal/f/final/model.blend>) [全源回读](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/horse_normal/f/final/batch_attempts/read00/readback.npz>) [完整分项评价](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/horse_normal/EVALUATION.json>) [实际留出图](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/horse_normal/f/final/batch_attempts/render00/images/forearm_front.png>)
- face_damage。 [实际最终模型](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/face_damage/f/final/model.blend>) [全源回读](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/face_damage/f/final/batch_attempts/read00/readback.npz>) [完整分项评价](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/face_damage/EVALUATION.json>) [实际留出图](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/face_damage/f/final/batch_attempts/render00/images/forearm_front.png>)
- face_normal。 [实际最终模型](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/face_normal/f/final/model.blend>) [全源回读](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/face_normal/f/final/batch_attempts/read00/readback.npz>) [完整分项评价](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/face_normal/EVALUATION.json>) [实际留出图](<C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_render_transfer_009/private/cases/face_normal/f/final/batch_attempts/render00/images/forearm_front.png>)
