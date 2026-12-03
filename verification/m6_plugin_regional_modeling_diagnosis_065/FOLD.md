# 风持 v7 膝后跨姿态诊断

普通插件已在原动画的准备姿和屈膝姿找到同源折皱，并从 Blender 真正求值的顶点复算原骨骼权重对压缩的贡献。本例交付定位和分层证据。修权重、修改拓扑或另存成品需要独立的目标和授权。

[来源、公开粗域及事前规则](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/FROZEN_PUBLIC_001.json) · [普通生产回包与独立核验](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/ACTUAL_ORDINARY_001.json)

## 找到的位置和原因

只读取 `ShoulderMotion-v7/SmoothShoulderPreview.blend`。两膝范围由原骨骼和原正面相机定义。按七个原动作阶段的真实骨角选深屈帧，两侧均选到第 50 帧。第 1 帧的准备姿本身已有屈膝。未用 v8、旧修复位置或健康参考来定位和排名。

| 侧别 | 膝关节角度，准备→屈膝 | 变形筛出候选边 | 两姿均可证同源首层 | 可见连通组 |
| --- | ---: | ---: | ---: | ---: |
| 左 | 34.76°→77.51° | 107 | 24 | 6 |
| 右 | 35.97°→101.04° | 85 | 5 | 2 |

左侧首个可见见证是原生边 `33227–33228`、原生面 `38827/38831`，在全几何筛查排第 14。该边在未蒙皮源形状、准备姿、屈膝姿分别长 13.348、9.191、3.736 毫米，邻面夹角分别为 19.72°、20.20°、37.15°。把两端原权重取平均后，线性输运的边由 12.921 毫米变为 10.891 毫米。原两端权重差造成的向量沿平均输运方向的投影由 −3.774 毫米增至 −8.471 毫米。这给出了既有权重渐变如何与姿态共同加剧该处压缩的直接依据。456 个粗域相关原生顶点在两个姿态上的重建最大误差为 0.000110 毫米。

右侧首个可见见证在全几何筛查排第 59，原生边 `21924–21968` 在实机由准备姿 8.658 毫米变为屈膝 13.654 毫米。右侧也有另一条已核实变短的原生边 `21919–21926`，其差分权重项较弱。两侧合计 163 条筛出边未能在两姿的两张原生邻面取得同视向首层证据，保留未知。单一预览材质没有独立证明皮肤和衣物语义。模型本身的折痕、近邻遮挡和正常姿态效果仍须区分，数值不直接规定权重修改或磨平哪一处。

[独立原生首层、权重与完整排名](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/independent_002/WITNESSES.json) · [左膝准备](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/independent_002/LEFT_READY.png) · [左膝屈膝](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/independent_002/LEFT_FLEX.png) · [右膝准备](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/independent_002/RIGHT_READY.png) · [右膝屈膝](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/independent_002/RIGHT_FLEX.png)

## 对照和成本

- 实际原场景重新读第 1 帧时，42,747 个原点全部逐位重复，原动作第 101 帧回到同样的坐标。照片使用同侧同方向同缩放，跟随对应原生位置，关闭阴影和凹凸增强。
- 左 192 条、右 122 条原生单入射边都有精确重合的源配对，三个观察姿态的对应点间隙均未超过 0.05 毫米。这些现有拆点不能当作待补洞。实放前景遮挡左侧原生面 `38827/38831` 后，几何筛出数仍为 107，同源可见边从 24 降为 15，原第一见证退出。纯后视首先打到另一层原生几何的试验记在失败原件，恢复用先前确认的实际斜侧视向。 [前景实测](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/physical_occluder_002/OCCLUDER.json)
- 两臂的普通静态选区均读取 1,934 张原生面，回包各 16,676 字节，耗时 11.371／10.710 秒。新版随后一次完整诊断耗时 0.572 秒，回包 17,171 字节。首次新版普通诊断保留实际格式错误和正常退出。固定新版真正走同一 stdio 和私有 Blender 后返回全部八个可见连通组，精确恢复现场第 1 帧及其原生状态，源文件摘要保持。 [旧入口与首次失败](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/ACTUAL_ORDINARY_FIRST_FORMAT_FAILURE_001.json) · [新版完整原件](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold/ACTUAL_ORDINARY_001.json)
