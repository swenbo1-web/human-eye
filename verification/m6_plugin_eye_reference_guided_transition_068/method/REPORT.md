# 068 同层皮肤参考引导

插件从五个公开材料点生成连续笔触，复用原权限、原生写入保护、剂量和可见范围。五点只确定局部造型，实际位移由原三角图连续求解。风持目标中心取 052 实存研究稿，历史 V22 只提供同一横线上两个内侧高度。没有读取旧稿稠密坐标作为拟合目标。导引报告保留齐原位姿、物体、面号、重心及世界深度。[公开风持引导](D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/method/wind_001/GUIDE_SHARED.json) · [同姿态来源与光线见证](D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/method/wind_001/SOURCE_RELEASE.json)

## 引导与实际反例边界

- 风持原登记 50570 使用原重心。横线 ±1.75 毫米均在 V22 的正面与 +15° 斜侧证实同源首层，最大位置差 0.000321 毫米。朝鼻的点的旧稿给出向里调整，按本轮原许可原地保持。横线 ±3 毫米沿 V21 原外沿。向下 0.5/1.0 毫米的两条截线一直留出。模型自选 49682 仍仅只读分析。[逐点来源](D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/method/wind_001/SOURCE_RELEASE.json)
- Face 紧凑伤区和健康原形沿用相同五点引导。健康法线及其他原网格数据未进入求解。围绕同一当前受保护三角图做梯度和拉普拉斯约束，让位移趋向与外沿匹配。非中心引导作为软约束，中心位置作为明确匹配目标。所有写候选受非负、原单点、原总剂量和邻边梯度约束。没有可行解时，只能给原形或明确的有界余量。[共享公开引导](D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/face/frozen_001/GUIDE_SHARED.json)

## 独立真实 Blender 只读预飞

| 来源 | 可写前中心与总量 | 真实整面保护后的候选 | 最终预飞范围 |
| --- | --- | --- | --- |
| 风持 | 中心 0.540009 mm，60 点总量 6.210252 mm，最强 0.558 mm | 原整面层证据重新锁住两个拟移动点，中心保持 0.540009 mm，总量 6.058576 mm，离 052 实存稿总量少 0.151694 mm | 58 点，保护/圈外零请求 |
| 小损伤 Face | 中心 0.581359 mm，总量 9.434034 mm，最强 0.630400 mm | 原整面关卡无需额外锁点。健康原形不参与求解 | 147 点为非零求解请求，实移需读回判定 |
| 健康 Face | 与同一稀疏引导已在原量测误差范围内 | 保持原图和所有点 | 零请求 |

三次确实从实物的普通原生计算路径获得上述预飞，无几何或形态键写入。数据身份、单进程关闭、原始和副本文件在每次退出后保持。后台整槽分别 6.006、5.293、4.098 秒，包含生产计算、重复的受限确认及 Blender 启停，三个槽并发分开。真实普通工具能否形成合格成品另见主报告。[风持预飞](D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/method/forecast_001/wind/FORECAST.json) · [损伤 Face 预飞](D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/method/forecast_001/face_tight/FORECAST.json) · [健康 Face 预飞](D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/method/forecast_001/face_normal/FORECAST.json)
