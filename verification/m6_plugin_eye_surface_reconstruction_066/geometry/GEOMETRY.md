# 066 · 整片目标曲面与重开复算

普通插件实际生成并独立重开两份受控 Face 对照稿。**外圈同损例在原笔额度内做到了部分改善。外圈完好例的候选则抬起了正常皮肤并使误差增大。** 两份稿是工程证据。合法写入的范围约束与是否值得保留分别验收。

## 目标准备

风持复用已经登记的眼下写区，读侧延伸到下睑下方及邻近脸颊。Face 复用现有写区，在固定中性正脸上登记对侧眼角，按眼宽比例及眼角线下距离配准。两个对象的真实健康坐标、历史选稿、像素答案都未进入拟合。冻结的横向是从鼻向外，纵向向下，深度为实际正面射线朝外的毫米量。原生同材料连接只通过有两条入射的真实共享边；首个试算在风持 Material 05 外取不到对侧样点。复查原生显示对侧见证为 Material 01，待修 Material 05 在 10 mm 检查邻域有 17 条候选跨材质双 incident 边，其中 5 条满足朝向条件。修订只给这类连续皮肤的读取，继续用原 Material 05 写入、许可范围和保护规则。[初版](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/SETTINGS.json) · [固定修订](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/SETTINGS_002.json)

A 对视图中可验证的同侧皮肤环作稳健二次曲面拟合。独立对侧二次曲面只在双方都有真实证据的外圈调整相对深度与倾斜。对侧按环误差参与，最多一半。B 增加已拟合形状方向的 25% 目标混合。两臂的原生试笔都沿正向，固定两个保护区、圈外及无法在真实正面和斜侧核实的点。面积内锥形退让及旧单点、全笔剂量与原生边位移梯度共同限制实际形变。试算未发生几何写入。

风持固定试算中，合格同侧环点 161、对侧配对点 145。38 个可动点经过显式核实留下，2 个保留未证。A/B 建议总剂量分别为 2.6451／2.5208 mm，峰值均为 0.2910 mm。两种目标在登记中心要求 1.060／1.096 mm，约束后无法直接达到。回读对照未把对侧走势当成健康原形。Face A 外圈同损例建议总剂量 26.6342 mm，实际两视 113 个点可证。B 在相同输入下只有 29 个落在模型网格内的外圈点，缺分布支持，保留不足。真实普通试稿及其写后结果见批次主报告。[风持 A 试算](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/forecast_003/wind/NATIVE_FORECAST.json) · [风持 B 试算](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/forecast_learned_001/wind/NATIVE_FORECAST.json) · [Face B 试算](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/forecast_learned_001/face/NATIVE_FORECAST.json)

## 实际重开对照

以下是独立形态键关闭与启用的全部坐标复量。面积作原生三角面积的顶点分摊，供主报告的连续三角积分旁证。此表的超差阈值为 0.105 mm。两份稿的硬保护及授权范围外都是零改动，与授权范围交界处的相邻面折角保持。

| 工况 | 实际改动 | 授权区深度 RMS | 仍超差面积 | 运动边缘最大加折 |
| --- | --- | ---: | ---: | ---: |
| 外圈同损 | 113 点原本受损均改善，未动正常点 | 0.61225 → 0.51726 mm | 168.206 → 168.206 mm² | +0.892° |
| 外圈完好 | 79 点有实际位移，52 点建伤时逐位未动，59 点修前离健康不到 0.001 mm，其中 32 个超过 0.15 mm | 0.03554 → 0.10971 mm | 9.871 → 52.175 mm² | +11.799° |

外圈同损最差点误差由 2.79442 降至 2.21515 mm。原视角正脸、斜侧和 1440 像素眼下图读到同稿真实差异。外圈同损图最大通道差 4–5/255，外圈完好图为 8/255。图像差异归因仍以实际原生表面与原灯光为准。[独立复算与原图摘要](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/private_scoring/ACTUAL_FACE_SCORE_002.json) · [外圈同损双眼正脸](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/ordinary/physical_002/face_wide/geometry/portrait_preview.png) · [同稿斜侧](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/ordinary/physical_002/face_wide/geometry/target_angle_preview.png) · [外圈完好试验稿近景](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/ordinary/physical_002/face_tight/geometry/closeup_preview.png)

风持两版严格整笔实际被同源睑缘挡住。研究操作员显式选用 041 已有的仅可见支持，才分别取得 37 点可编辑并能独立重开的 A/B 成品。两份形态键关闭都逐点还原原文件。利用原 048 登记的材料点及每行两端连线复算，251/377 个位置可比较，覆盖仍低于 80%。实际中心外移 A 0.131404 mm、B 0.130018 mm。中心相对对侧的偏凹由 0.765104 mm 变为 A 0.689221 mm、B 0.684242 mm。旧 052 稿为 0.307431 mm。局部固定配准的两侧深度差 RMS 依次为原形 0.356349、A 0.319332、B 0.315866、旧 052 为 0.230397 mm。A/B 差小于原登记 0.008 mm 分辨，健康形状和审美仍留给真实复查。改动边缘最大新增折角 A/B 为 +2.007°／+1.770°，保护与圈外坐标全保持。此处用重开件网格复读原登记材料点，覆盖率不代表已重新判定所有点的无遮挡。[风持实际重开复算](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/private_scoring/ACTUAL_WIND_SCORE_001.json)

## 学习能力对外圈同损的独立数值控制

使用已完整留出的 Chipow 原生两眼、同一个已冻结的 148 点遮蔽内部和其余原生外圈。仅分析，把当前面外圈保持原测量，或对同一圈施加统一事先固定的 0.8 mm 高斯形下沉。保持原测量作遮蔽内答案，对侧仍为实际观测。两眼正常环时的 RMS 是 0.11824→0.11661 和 0.10206→0.09451 mm。外圈同损解析控制的 RMS 是 0.32926→0.29591 和 0.46815→0.42727 mm。后者在单一留出源提示小模型能减轻特定外圈污染，仍有明显残差，也没有证明此情形能交普通插件成品。此补充控制未改变主留出算例的判决。全程没有写回 Chipow。[事前控制](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/private_scoring/heldout_outer_ring_001/DESIGN.json) · [逐项结果](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/private_scoring/heldout_outer_ring_001/RESULTS.json)

初次独立后台试算的依赖载入失败保留，按普通原生宿主的独立空间载入后两份源成功。首次无额外读材质的风持实际拒绝也保留。最终风持 A/B 原生只读试算分别约 0.638／0.800 秒，Face A/B 约 0.797／0.774 秒，均另有 Blender 启动与关闭成本。Shape key 开关读回与独立核算时间见普通槽和原件。[原始首次失败](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/forecast_001/wind/BLENDER.log) · [首个不可拟合风持](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry/forecast_002/wind/NATIVE_FORECAST.json)
