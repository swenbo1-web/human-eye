# 076 同侧旧稿的曲面迁移

**同姿态、有可信边界的 Artec 受控凹陷可做保守试修；风持与 Face Cap 保持现状。** 旧面能证实历史形状。转为当前目标还须有同时可见的同层来源、没有拿来拟合的边界见证、符合当前眼型的姿态，以及原笔触和保护检查。试验产品通过普通七工具目录执行，正式桌面及 M4 均沿用原状态。

## 风持实物

- 重建换眼前同侧原生旧网格，27,560 点、28,442 多边形。28,071 个保留面的有向顶点与 UV 逐项相同，25,749 个原顶点逐位相同。旧中心面 22871 已删除。当前测线的几何登记与真实材料首层分别保留。旧档没有逐面材料号，旧版渲染采用中性材质以看清几何；两栏颜色差不能单独归因为形状或照明。
- 同机位原位中心差约 −2.965 mm。各用自身端点，旧横线中心外凸约 0.111 mm，纵线内凹约 0.751 mm。V21 正面横线中心内凹约 0.515 mm，纵线只有 15/57 处命中登记皮肤，其余 42 处先遇其他材质。另一套原面三角划分把旧读数改至横凸 0.171 mm、纵凹 0.647 mm。27 个外环点用于低频拟合，拟合 RMS 约 1.039 mm，6 个外环及 3 个颊侧独立留验点最大误差约 1.931 mm。改用局部锚带与不同对角线时中心预测明显变化，现有睑缘也无足够同源支持。原位贴回会将皮肤拉向较旧、更靠后的眼型。当前同侧下睑至脸颊有来源的目标剖面和可复核边界坡度仍缺，保持当前。没有写入或再次要求用户选择方向。
- [双眼正面原图对照](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/presentation_001/front_pair.png) · [斜侧原图对照](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/presentation_001/target_angle_pair.png) · [横纵剖面](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/presentation_001/sections.png) · [分析原件](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/analysis_001/RESULTS.json) · [普通入口及负控](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/ordinary/stdio_002/RESULT.json)

## Artec 的已知同姿态损伤

复用 075 已建立的稠密扫描、同姿态正常旧档及其人工局部损伤副本。该身份和损伤类别以前用过。150,002 点、300,000 张原生三角，1 U 为 60 场景毫米。已冻结范围、单位、方向、5.4 mm 有效笔触及重复量测 0.021 mm。所有局部误差按场景毫米报告。实际普通调用自动识别当前 73242 面，两视首层验证后取得原生 region_ref，绑定既有下睑和对侧保护，并复用 074 连续笔触、折边和整面遮挡检查。397 个合格拟合点与 290 个独立留验点的历史对应，在这一控制样本上深度与切向残差均为零。211 个可见范围内点中 64 个取得有余量的外向差。

| 实际比较 | 结果 |
| --- | --- |
| 保持原形 | 未标损伤部分 524 张面、92.662 mm²，RMS 0.30515 mm |
| 同限额原工具 | 普通预览明确返回 `whole_shoulder_unknown_and_no_coherent_local_basin`，原网格保持。没有形成同剂量的非零对照 |
| 依据旧稿试笔 | 独立重开的 RMS 0.27684 mm，改善 0.02831 mm，超过冻结的 0.021 mm 门。中心三角角点平均深差 −0.80514→−0.53859 mm |
| 过渡与剩余 | 横、纵及各自 ±1.25 mm 两条平行线共 174/174 处有两视证据，每线最大绝对偏差下降。超 ±0.021 mm 面积由 59.699 降至 59.470 mm²，仍有大面积未回到历史目标 |
| 实际剂量及安全 | 总位移 7.840 mm、峰值 0.28173 mm、64 点、158 面。许可外、下睑及对侧坐标均零改动，729 个许可内原正常点零移动。无新增外凸超差面积、新接触或翻面。最大局部折角增量 6.24°，低于 8° 门；204 个坐标固定的面角派生法线变化，最大 3.44° |

完整剂量的计算稿先被折边门拒绝，沿既有笔触机制减量后首次实际写入。独立 Blender 重开逐顶点与实际稿相同，关闭具名形态键逐位恢复本笔修前的受损网格，重新开启恢复选稿。统一产品上另作一次普通撤回，独立实读前后坐标一致。该隔离稿仅验证这一姿态和所示两视，接触检查覆盖端态。缺少等剂量的原工具成稿，无法据此判定两种形状分配在同剂量时的优劣。

[实际可编辑文件](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/p/c02/continuous/delivery/lift-same-side-artec-076.blend) · [中性补光修前近照](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_display_001/closeup_before.png) · [中性补光试稿近照](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_display_001/closeup_preview.png) · [全脸修前](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_display_001/portrait_before.png) · [全脸试稿](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_display_001/portrait_preview.png) · [重开全点与独立截线](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/ARTEC_REOPENED_SECTIONS.json)

扫描夹具的实际场景光下，普通近图几乎是平灰色（RGB 56–59）。修前和试稿各组最大色差 1/255，普通回包能核同稿与字节，难以从这些图辨别可见改善。私有工程席套用原 EEVEE 诊断灯后，近照又趋于高光饱和，修前后像素相同，已撤回且没有另存。最终采用中性 Workbench 光照，将同一修前与另存件从磁盘重开，在登记相机下重渲。读出的两个几何分别与独立网格逐位一致。局部有 18,174 个像素差至少 4/255，最大差 13/255；光照对照不改变模型格收到的暗图，也不替代用户的审美判断。 [同机位重渲回执](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_display_001/RESULT.json) · [三种照明的实际像素检查](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/ARTEC_ALL_DISPLAY_CHECKS.json)

## Face Cap 未见角色和变表情

2,694 点、5,032 三角、52 原生键。旧档为中性脸，当前烘焙真实眯眼与抬颊值，运行素材剥除能直接还原健康中央的形态、动画及纹理。当前与历史只有 9 个可核外环点、0 个独立留验点。健康、换灯、凹陷和真实前景的普通入口 4/4 正确保留当前，零写。其中真前景把内部共同有效点从 12 降到 9。离线贴中性旧深度在可测凹陷面上可把 RMS 从 0.622 降至 0.134 mm，却带动了 4 个正常点，在健康和只换灯格会带动全部 12 个候选点。真实纵向遮挡由两个视角和原生三角面另证。结果适用于这个有效面分母。

[Face Cap 实施报告](facecap/REPORT.md) · [先封存、再读独立真值](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/comparisons/scored_001/REVEAL_AUTHORITY.json)

## 资源与首次工程失败

- Artec 保留首次两臂正常绑定超出原 BlenderMCP 请求包限制的回执。已确认受信包加载成功后，后续普通调用只引用同一个模块身份，原大小与时间限制不变。两臂成功运行分别 73.781 秒和 37.160 秒，含启动、普通工具、测试核坐标、适用的另存重开和释放。候选的区域发现、绑定、参照估计、预览、看图、审阅、另存、普通验证分别为 0.417、3.245、12.681、19.477、9.556、0.869、0.771、2.448 秒，均为各调用独立收发耗时。看图回包 10,270,999 字节。统一版零模型撤回检查另用 62.198 秒。8 项原 BlenderMCP 回归测试通过。
- 首个统一导出曾漏掉旧的写入参数验证器，两个通路的配置合并后恢复，保留首次 App 初始化失败。只读测试使用 `954e3adf0`，统一冻结源码 `55fe26bc5` 补回写入验证器，两条只读算法和回复字段不改。独立截线第一次加载时误用存档坐标字段，保留日志，以同一存档重算并核对形态键启停。
- Face Cap 的四份普通工况全程 5.158–10.004 秒。凹陷返回两张 1440×1440 原图，4.069 秒，2,616,946 字节。首次附件盘面顺序检查误配，按线包的角色和摘要在原件补验，并在私有工程席独立复核。风持首份普通量测真实成功，测试端在写 log 后读取了一个空返回而停止，后用新工程目录补足原负控。
- 风持普通两图约 7.676 秒、4,009,411 字节，完整工程窗 20.250 秒。摘要、横线、纵线、原图、同源复读 5/5。错引用、跨会话、只读域写入和坏历史摘要 4/4 实际拒绝。几何不变，两条 stdin 和独占 Blender 正常收尾。
- 同姿态工程的额外保护负控使用同一普通目录。给 Artec 配另一角色的真实历史文件后，真实原生对应校验拒绝所有写入，完整 39.132 秒。审完正确试稿后私有场景外移对象 0.3 mm，普通保存拒绝，`host_mutation_started=false`，无交付文件。独立操作者恢复自己的位移后，普通撤回精确恢复原坐标。完整 69.424 秒。有光照的私有普通取图对照全窗 66.425 秒，也实际撤回。 [错角色回执](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/p/c06/continuous/RESULT.json) · [审后外改与拒绝保存](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/p/c07/continuous/RESULT.json)

[Artec 首次绑定失败](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/p/c01) · [实际两臂原件](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/p/c02) · [普通传输回归](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/TRANSPORT_REGRESSION.log)

## 普通模型使用

采用已有 Pro Sol medium。风持只读题一次，7 次真实读取，业务收发合计 18.487 秒，首份现场图片与满足答题的量测 47.820 秒，终答 131.134 秒，全窗 142.423 秒。模型实际收到两张 1440×1440 图，答复两链接均可打开。终答说明横线的新旧弦读数、纵线只有 15/57 同层，以及为什么先保留当前。模型把横线的 57 个有效测站扩大表述为中间没有局部断失，这超出了离散站点可证明的范围。输入 176,733 token，缓存 139,008，输出 3,890（推理 1,828），零编辑、零新稿。 [真实入模、答复和关停](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/consumer/wind/app_formal_001/INDEPENDENT_MODEL_AUDIT.json)

Artec 自然题一次。自选 64 点同侧试笔，圆整的几何剂量与工程稿相同，实际收到同稿 8 张 PNG。模型明确表示原图看不清局部目标曲线，选择撤回，独立核基础几何逐位恢复，0 份模型另存。首份完整同侧历史证据 121.784 秒、实图 180.707 秒、不保留决定 228.078 秒、撤回入模 230.362 秒、终答 260.991 秒。11 次真业务合计 63.136 秒，包含 3 次真实错参。全窗 275.115 秒。输入 584,712 token，缓存 492,544，输出 3,659（推理 848）。三份终答中的链接在进程退出后复开，均为修前原图。 [真实入模、撤稿与关停](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/consumer/artec/app_formal_001/INDEPENDENT_MODEL_AUDIT.json)

两次正式模型均完成，各一次，共计输入 761,445 token（缓存 631,552）、输出 7,549（推理 2,676）。实际保留模型成品 0/2；隔离工程可编辑成品 1 份。未见资产 Face Cap 的模型任务未运行。借用现有订阅，无新增付费接口、训练、部署或远端改动。 [模型逐事件和成本](consumer/REPORT.md)
