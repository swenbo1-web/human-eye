# 067 · 原生取点资格

原普通版 `b17e11460575e596faec3fc0a2103582b6512e99` 实际重放八个旧探针，0/8 取得原生三角位置。修复版 `caa99ed4c409051658328feb12a1caa386b031b9` 在相同四份独占 Blender 源网格、原来 700×700 相机和实际生产 stdio 分别重放，8/8 取得唯一位置，三角号逐项与规划侧独立重开解一致。最大重心分量差 0.00000877，最大世界回投误差 0.0000811 毫米，原回投界保持 0.002 毫米。[独立真值与实际回包](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/points/QUALIFICATION_001.json)

修复从当前原生射线命中的多边形内逐个检验其求值三角。使用世界双精度解二维重心，换算物理误差。到任一三角边的距离不足 0.002 毫米或存在多个相容三角时，保留未知。法线差从相同原生三角及其原角法线计算；每处实际射线和局部邻点只用于观察。照片档案由已登记的主体、姿态和原 PNG 摘要绑定。新增临时前景时画面仍为原登记照片，该点的现场状态明确为未知，报告照片和实际射线的范围不同。

| 同场景控制 | 独立现场与普通回包 |
| --- | --- |
| 共边 | 风持原生四边面 11098 内的对角线 5007–5201。实际射线到其几何中点的差为 0.000305 毫米，普通回包为三角未证，无源点。 |
| 真实前景 | 私有隔离视口的 1×1 毫米新四边面位于目标射线前约 0.9998 毫米，原生独立射线先命中它。普通回包为首层未知，无主体源点。 |
| 换帧 | 原场景从 0 变到 1，普通入口拒绝复用已登记照片，图像块 0。 |

[真实共边](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/points/legacy_001/s01/CONTROL_REAL_EDGE.json) · [实际前景](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/points/legacy_001/s01/CONTROL_REAL_FOREGROUND.json) · [换帧拒绝](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/points/legacy_001/s01/CONTROL_REAL_FRAME.json)

| 工况 | A/B 原生段，秒 | A/B 业务 stdio，秒 | 整槽，秒 |
| --- | ---: | ---: | ---: |
| 风持原脸，另含三项负控 | 0.183／0.161 | 0.527／0.387 | 9.087 |
| 066 受控大损伤 | 0.101／0.123 | 0.424／0.422 | 8.060 |
| Face 健康 | 0.088／0.085 | 0.355／0.298 | 5.098 |
| Face 同网格仅换光的旧登记图 | 0.086／0.096 | 0.355／0.341 | 12.537 |

每格仅一次 A/B。各次正文和三张原 PNG 实收一致规格，表中分段有重叠，不作为速度结论。四个 Blender 及八个 stdio 进程均正常退出，独占源与端口回收；没有试笔、场景保存或模型调用。真正的 067 双眼近景 App 会话与其入模证据由普通客户端线单列。[原始线包和退出证据](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/points/legacy_001)
