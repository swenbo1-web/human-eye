# 雷彻 v7 膝部和袜口

从 `ShoulderMotion-v7/SmoothShoulderPreview.blend` 的独占副本检查 `SKM_Richie.001`。双侧区域根据原骨骼的髋、膝、踝冻结，从膝上四分之一大腿长覆盖到踝上小段。原动画 101 帧的关节测量选出最少屈膝的第 1 帧和两侧合计最深的第 50 帧。两帧使用同一原生 45,073 点和 `DiffuseUV`。本线未读取后续版本。[原件与冻结区域](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/FROZEN_PUBLIC_001.json)

## 边界与真实覆盖

- 粗区域有 7,373 条按原顶点编号计的单面边。按完全同坐标识别几何位置后，单面几何边为 882 条。另有 3,129 对同位置、方向相反的拆点接缝，在两姿态依旧重合。64 条几何边邻接三面以上，保留为待核。
- 82 个边界组中，44 个是需要进一步看的局部闭环，22 个为开放或分叉，14 个跨出范围，两条 19 边闭环沿踝周绕满一圈，应保持原开口。后者位于鞋领附近，材质身份未单独证明。原排名里靠近膝的四组排第 34、43、44、66。另 41 个局部闭环靠近鞋和踝，实际缺片归属仍待核。[边界数值和源面](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/DIAGNOSIS_NATIVE_001.json)
- 实际前视图中，角色右腿的袜口上方有较宽的暗楔。按原图事后选的三条视线，在第 1 帧的暗楔处首先碰到的面比上下相邻视线深 106–113 毫米，第 50 帧深 132–138 毫米。两姿态上下相邻视线各自命中同一原生三角。这能证实该处局部覆盖中断。该视线证据属于 v7 原图的工程复核。[两姿态原图](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/pictures_001/ACTUAL_PICTURES.json) · [原生视线](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/MANUALLY_LOCATED_PIXEL_RAYS_001.json)
- 右侧 9 边闭环被正面近层遮在后方。左侧 15 边闭环有一条正面内部样点能穿过近旁边界平面后命中远面。右侧另一组为 16 边分叉，缺完整简单边界。四组中均有一个或以上同位置角的贴图坐标分歧。原场景仅有一个中性预览材质。这些事实不足以登记一层可合法补齐的边界、贴图、权重和两姿态接触。试笔和另存为零，原开口和两层保持。[逐组原生射线和贴图证据](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/ACTUAL_KNEE_CONTOUR_RAYS_001.json)

## 独占准备成本

原生清点 104 毫秒，动作扫描 222 毫秒，两姿态原生数组采集 703 毫秒，离线拓扑包 423 毫秒，近膝轮廓射线 1.055 秒，五张原图 1.161 秒。均不含共同安装及生产入口启动。首次数组采集命令把两个帧号拼成一个实参，Blender 拒绝，原失败保留。下一次由原冻结帧号按两个实参成功完成。[首份失败](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/native_001/BLENDER.log) · [两姿态读回](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/native_002/NATIVE.json)

原版普通区域请求触及三角上限，之后成功读取场景目录，槽位总计 13.789 秒。首版候选完成预飞后遇到普通回包编码参数漏传，收发原件保留。同一候选数值模块经编码修正，从真实普通入口返回第 1 帧的 82 组结果，全部排序、原生面与离线实物一致，原始和求值摘要逐字节一致。原生阶段 0.683 秒，完整槽位 12.860 秒。普通读取保持原资产和独占副本，进程及端口已回收。两姿态接缝证据来自另开的原生读回。本线零试笔、零出件、零模型回合。[实际普通入口复算](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock/ACTUAL_ORDINARY_001.json)
