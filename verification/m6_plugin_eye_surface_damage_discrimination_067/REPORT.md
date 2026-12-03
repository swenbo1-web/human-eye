# 067 · 双眼近景取证和损伤判别

**真实补证通路恢复。正脸严格定位 1/2，已知部位的修复资格 0/4。** 健康皮肤在两项普通工程控制中保持原形。模型的定位、实际输入和插件的写入判据分别验收。

## 双眼高清图和模型实际结论

四格首问均实收一张无标记的原尺寸 1440×1440 PNG。风持第一框圈中 2,816/4,092 个已证皮肤像素，覆盖 68.82%，框内有效目标占 6.81%，低于冻结的 10% 准确框门。Face 小损伤框圈中 2,593/5,625 个目标像素，覆盖 46.10%，框内目标占 99.88%，通过首次定位，但另误提鼻部。健康 Face 也误提鼻部，只有换光格首问保持无修形建议。两个受损格首次严格通过 1/2，共两处正常区误提名。[首问原图和相机](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/rasters/near_001/SUMMARY.json) · [冻结门与逐题评分](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/private_score/ACTUAL_067.json)

风持、Face 小损伤、Face 换光三个会话的续问实收经 SHA 核对的两张原生斜侧图、中性图和绑定当前位置的数值。健康格自行改走普通场景的两个 512×512 侧视，原生测量触及已有工作预算，未得到等价的补证。四格各投一次，风持第二问真实收件后才放行后三格。风持续答确认一处当前皮肤折面，提示有约 24.19° 的几何与着色法线差；该点仍离旧登记范围约 49 像素，另一点因单侧首层换面保持未知。本批 Face 小损伤的模型首问圈中真实异常，看到补证后仍把真损伤一个样点降为可能光照或法线影响。独立健康坐标复算该点实际仍有 0.5095 mm 的偏差。看清皮肤来源与能判明正常造型之间仍有缺口。健康格撤回首问误提名，换光格继续建议保持原形。[首格放行与真收件](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/formal/gated_001/s01/GATE_AND_SCORE.json) · [逐格会话](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/formal/gated_001/SUMMARY.json) · [逐项方法和原件](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_eye_surface_damage_discrimination_067/vision/VISION_REPORT.md)

| 模型格 | 首问终答 | 续问收到同调用三张原图与三维读数 | 续问终答 | 全槽含回收 |
| --- | ---: | ---: | ---: | ---: |
| 风持 | 13.503 s | 101.453 s | 136.207 s | 160.701 s |
| Face 小损伤 | 12.869 s | 39.687 s | 66.660 s | 85.744 s |
| Face 健康 | 11.086 s | 未取得等价证据 | 135.157 s | 152.196 s |
| Face 换光 | 11.510 s | 25.228 s | 60.060 s | 77.613 s |

四个既有订阅会话合计实际输入 507,115 token（缓存 401,536）、输出 8,658（含推理 4,203），首问合计 40,432／13,056／531。订阅实际金额不可见，新增付费 API 和模型重投为零。

## 已知眼下后的实际修形

**健康原脸与同网格换光都保持原形。三个受控损伤和风持也都停在落笔前。** 冻结的判别方法能提示部分可疑位置，本轮没有证明它能交出一份修对位置的稿。

沿用 066 的原生绑定、保护范围、一次中档额度和可撤回编辑器。新方法用 0.5 毫米网格取得正面和斜侧都可证实的皮肤位置。从同侧环带和对侧的对应环带各自拟合，分 1.5、2.0、2.75 毫米三个尺度留出已观察的小块，量同类皮肤的天然起伏和预测误差。支撑方向不全时只与可比的留出比较。至少两个尺度提供一致证据，再查连通紧凑区。对侧只读，保护区和圈外不取得写权限。新普通查询先返回相同稿前状态的误差和范围，操作者另发一次原精修预览。只读新增的证据字段在四种固定数值对照上与原判别的决策和位移逐项相同。整个研究使用纯几何，066 的既有小模型权重冻结且没有参与本轮判别。[冻结方法](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_eye_surface_damage_discrimination_067/method/FROZEN_METHOD.md) · [只读回包等价复算](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/method/REPORT_ONLY_EQUIVALENCE_001.json)

| 普通预览输入 | 两尺度有据位置 | 实际停手原因 | 逐点读回 |
| --- | ---: | --- | --- |
| Face 健康 | 0/112 | 336 次分尺度比较均在校准的天然起伏内 | 零改动 |
| Face 同网格换光 | 0/112 | 实际换灯后和健康原脸的形状身份及判别回包相同 | 零改动 |
| Face 小损伤，外围完好 | 3/112 | 中心越过校准的保守量 0.080 mm，左右相邻两处为 0.059／0.047 mm。三个采样位置未形成足够的连通区 | 零改动 |
| Face 外围一起受损 | 0/112 | 270 次在校准范围内，66 次本侧和对侧预测冲突 | 零改动 |
| 风持 V21 | 7/67 | 有一处小凹盆，中心偏眼外 0.5 mm、向睑缘 0.5 mm。两处候选原点中一处未通过双视首层，剩一个原点的估计位移仅 0.013 mm，原笔触不降门 | 零改动 |
| 炽破新局部 | 0/10 | 独立受损幅度和原网格采样均不足 | 零改动 |

两份健康控制实际到达同一普通工具，几何摘要、活动钥匙层及原输入坐标保留，保护区和许可区内本次实际误动均为零。小损伤在相同的未标邻接三角面积上，067 保持修前深度 RMS 0.086 mm、内凹超差面积 2.665 mm²，新增外凸面积为零。066 对同一输入实写 79 点，健康原脸上也会提起其中 76 点，最终 RMS 0.437 mm，新增外凸 15.690 mm²、最大新增边折 11.799°。外圈同损例的 067 保持 RMS 0.956 mm、最差 2.746 mm、内凹超差面积 179.447 mm²。066 的 113 个真损伤点改善，RMS 达 0.825 mm、最差 2.215 mm，超差面积仍约 179.445 mm²。此次停手消除了健康误伤，宽损伤中已有的修复收益也没有取得。面积阈值 0.15 mm，复量界 0.003 mm。实际零位移处不产生新的接缝，修复后的接缝质量未测。[实际六个槽](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/ordinary/physical_001) · [独立同域面积积分](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/independent/score_001/RESULTS.json) · [066 独立原件](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/independent/score_all_002/SCORES.json)

炽破取同一制作来源但未参与此判别定参的完整角色，在 066 旧采样带下方 29 个原图像素锁定一段新原生区域。合成损伤只增加一个新局部。按事前锁定的 2.75 mm 半径和 0.58 mm 标称幅度，第一次准备因自设六点要求失败。保留同一位置、幅度、曲线和原网格，按原生实效制造，恰好改 3 个点，最大仅 0.0644 mm，其中 2 个超过 0.001 mm。剔除给定定位三角后，已知损伤的未标面积为空，不能把拒绝作为独立留出修复验收。未放大损伤刷结果，未换源。[首次准备失败](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/fixtures/intake_001/private_holdout_builder/BLENDER.log) · [实际生成与健康坐标清单](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/fixtures/intake_002/private_holdout_builder/NATIVE.json)

风持停在原稿，旧 052 同口径中心对侧差 0.307 mm，修前 0.765 mm。两眼可比区域仍有限。没有新增盲稿或匿名映射可揭晓，066 编号两稿及 052 图片照原件提供。[旧实物的双眼斜侧](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/presentation/wind_001/open/target_angle.png) · [旧实物的 1440 原尺寸近景](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/presentation/wind_001/open/closeup.png)

**去留。** 本方法完成保护性收口，自动修复没有达到交付门。保留已证的可疑位置和条件，不从自然不对称推造型目标。小凹陷需要在同部位更密的可见控制面或有独立来源的局部正常走向；外围同损则缺可信的未损轮廓。作者认可修前修后对或同姿态历史参照属于可区分来源。此批没有开始收集或发布。

## 原生探针和普通入口

旧八个原探针对同样的四份真实文件由 0/8 恢复为 8/8。先确认实际首层原生多边形，再在其内部用双精度独立复算三角坐标，最大回投误差 0.0000811 mm，守住原 0.002 mm 界限。真实共享对角仍未证，真实前景故意遮挡时不报告皮肤点，换帧后拒绝旧图。既有照片仍须匹配登记来源和姿态；照片成功不能替代当前三维位置证据。[普通实际收发](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/points/QUALIFICATION_001.json) · [工程报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_eye_surface_damage_discrimination_067/points/REPORT.md)

066 的二问中继断点以原请求回放复现。067 用真实客户端收到的执行身份关联实际第二问，不接纳错线程、错回合或重复提交。零模型普通预飞四格均有同姿态原尺寸两斜侧、中性图及原生点位。首个正式会话实际在模型收件中再次证明这些交付，再放行后面三格。首问单图和其后的不同证据请求分别核实。风持已有 1440×1440 同姿态正面用 112 mm 视野，约 12.86 像素/mm，7 mm 的可见范围约 90 像素。Face 三格用同一原材质、同距双眼构图，健康换光的三维原件一致。066 的 700 图照明、构图有差异且 Face 损伤输入不同，两批只可旁列，不作单变量分辨率实验。[旧回放](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/execution_replay/replay_001/REPLAY.json) · [实际普通预飞](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/preflight/ordinary_001/SUMMARY.json)

## 修复侧成本

| 案例 | 普通稿前判别 | 实际预览请求 | 完整独占槽 |
| --- | ---: | ---: | ---: |
| 健康 Face | 0.941 s | 0.711 s | 11.121 s |
| 同网格换光 Face | 0.867 s | 0.689 s | 13.174 s |
| 小损伤 Face | 0.872 s | 0.696 s | 13.419 s |
| 外圈同损 Face | 0.824 s | 0.670 s | 11.810 s |
| 风持 | 0.754 s | 0.620 s | 12.404 s |
| 炽破 | 0.536 s | 0.437 s | 13.979 s |

六个实际槽均记录普通 stdio、独占 Blender 和端口回收。独立 Blender 输入重读、配对原件和积分另用 14.240 秒。没有新增试笔、修复文件、复开修复结果或当前稿照片。独立夹具制作的另存计作试验输入。两版既有普通入口回归均 41/43，两个共同失败仍是旧断言没有现有启动记录和最近表面工具。正式配置、角色原件、M4、远端保持现状。[回归原件](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/UNIT_FINAL_AB.json)

普通探针修复提交 `caa99ed4c409051658328feb12a1caa386b031b9`。实际看图和客户端固定产品 `c535434384eeb63517c3edb92f4a82332c725bfb`，修复工程固定产品 `871797d91558d135512e8775002699083aa1461a`。两份独立环境分别把源码对回 Git。 [看图实际产品](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/candidate_001/PRODUCT.json) · [修形实际产品](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/candidate_repair_001/PRODUCT.json)
