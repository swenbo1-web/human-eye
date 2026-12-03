# 067 局部凹陷判别的冻结预飞

规则能在可解的数值控制中区分紧凑双向凹落和自然长沟。在四份实际开发资产的独立 Blender 只读试算里，正常脸不产生位移请求，小损伤、宽损伤和风持仍没有符合原笔要求的候选。真实普通插件的后续判定和新留出分别以本批主报告为准。

## 事前条件

沿真实登记的原生同层表面取两眼 0.5 毫米网格。同侧环带估计与对侧对齐分别预测同一候选位置，1.5／2.0／2.75 毫米三种尺度至少两次通过。对应方向和环带覆盖相近的周围实际皮肤用于留出估计，给正常变化和测量误差定范围。候选必须同时满足两方向局部凹落、两种预测一致及连通内域。只给有证材料点安全笔量，原权限和保护规则保持。首版规则冻结在 ( `FROZEN_METHOD.md` ) 及源码摘要。[规则和源码摘要](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/method/METHOD_SOURCE_FIRST.json)

曲面数值对照中，健康两侧不对称面、自然细长沟、宽缓变形及中心被遮的紧凑变形均停手。唯一通过的合成控制为两方向紧凑的 0.70 毫米凹落，核实 9 个位置，建议峰值 0.0335 毫米。每格纯数值分析耗时 0.257–0.335 秒。该算例仅证明规则有允许分支。[数值控制](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/method/ANALYTIC_001.json)

正式普通回包补充列出最多 12 个已过多尺度、仍可能不足落笔的只读测点，按保守超量排序，附各尺度两侧预测、阈值和覆盖。补充仅改变呈现。这一节的独立只读试算保留首版原件。

## 独立真实源只读试算

| 来源 | 范围内实际检测点 | 通过两尺度 | 实际判定 |
| --- | ---: | ---: | --- |
| 066 Face 健康原脸 | 112 | 0 | 336 项尺度检查处于自然范围内，零建议位移 |
| 066 Face 紧凑伤区，外围健康 | 112 | 3 | 连通证据不足四点，零建议位移 |
| 066 Face 宽伤区，外围同损 | 112 | 0 | 270 项尺度检查处于校准范围内，66 项两源预测分歧，零建议位移 |
| 风持 V21 | 67 | 7 | 合格凹盆 5 个采样位，只有 2 个控制点得到超过 0.005 毫米的建议。实际峰只有 0.0131 毫米，未通过原笔最低有效位移及点数 |

风持最可信局部在已公开中心朝外 0.5 毫米、朝下睑 0.5 毫米。三个尺度同侧深度相对估计目标低 0.637／0.779／1.271 毫米，对侧相对估计目标低 0.947／1.071／1.251 毫米。现有已证的小区域不足以驱动连续可编辑笔触。面积、同侧曲率和可编辑原生点覆盖分别记录。

四次独占后台 Blender 都正常退出，原文件、私有副本、求值摘要和形态键分别保持。启动至关停的墙钟为 4.660–6.052 秒，含四槽并行的后台争用。这些是源与判据预飞，未生成实际预览或落盘。[紧凑伤区](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/method/native_001/face_tight/FORECAST.json) · [健康脸](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/method/native_001/face_normal/FORECAST.json) · [宽伤区](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/method/native_001/face_wide/FORECAST.json) · [风持](D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/method/native_001/wind/FORECAST.json)
