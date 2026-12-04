# 076 · 风持换眼前的同侧历史皮肤

换眼前的同侧真实网格能说明旧眼下的走势，现有证据不足以将它接到当前眼型。旧面在同一投影中心比 V21 靠后 2.965 毫米。各用自己截线的端点连线时，旧横向中心微凸 0.111 毫米，旧纵向中心凹 0.751 毫米。现稿纵向只有 15/57 个位置可确认同层，两端都无法建立可信连线。保持现稿，本轮风持没有新试笔。

[双眼同尺度正面](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/presentation_001/front_pair.png) · [同尺度斜侧](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/presentation_001/target_angle_pair.png) · [横纵剖面图](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/presentation_001/sections.png) · [标注与无标记原图索引](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/presentation_001/PRESENTATION.json)

## 旧面从哪里来

从作者的 `mesh_uv_original.json`、换眼时的 `eye_symmetry_v18_topology.json`、制作备注和当时正斜侧图核对身份。私有 Blender 重建恰有 27,560 点、28,442 个有向多边形及 50,225 张 Blender 原生三角。旧 UV 原样重建后由另一个 Blender 进程逐项读回，世界姿态、三角行与 UV 均逐位一致。新旧 28,071 对确实保留的有向多边形保留了精确的 UV0，25,749 个旧点与 V21 原生局部坐标逐位相同。作者 V18 记录实际换掉 371 个原右眼面，镜像对侧 313 个核心面，并在 39 点原外环与 30 点镜像内环之间补 935 张过渡三角。这解释了为什么仍有真实旧源，同时当前眼型的中央不能只靠面号或 UV 直连。[作者原件、制作画面及冻结范围](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/FROZEN.json) · [重建实物与原生数组](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/construct_001/SOURCES.json)

目前中心正斜首层来自 V21 原生三角 50570、面 28842。旧正斜首层是原多边形 22871，已从 V18 保留清单消失。旧归档没有逐面材质槽或原着色标记。保留原皮肤在连接外部的 UV 和顶点能证明外环来源，但旧眼下中央的同层材质及点对应仍无法核实。三个不参与拟合的下睑地标在同投影位置均落到不同源面，旧首层相对 V21 靠后 5.391–6.345 毫米。这是地标投影的层差，不能当作同一皮肤点移动量。图里中性光源、相机和尺度固定。旧网格显示的平面着色来自重建时缺作者着色字段，图只作几何来源展示。[逐点同层与留验地标](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/analysis_001/RESULTS.json)

## 哪些数字能指导保留，哪些不能指导动笔

| 7 毫米测线 | 换眼前 | V21 修前 | 052 存稿 | 068 存稿 |
| --- | ---: | ---: | ---: | ---: |
| 横向中央凹深，朝里为正 | −0.111200 mm | +0.514944 mm | +0.057257 mm | +0.023446 mm |
| 纵向中央凹深，朝里为正 | +0.750821 mm | 两端未定 | 两端未定 | 两端未定 |
| 两视首层纵向读数 | 57/57 | 15/57 | 15/57 | 15/57 |

旧横线仅过 3 个多边形，纵线仅 4 个。把旧四边面改为另一个保持原有向边的可行对角，中心横向变为外凸 0.170930 毫米、纵向内凹 0.647228 毫米，两条线局部深度分别最多变 0.151、0.153 毫米。九个有限配准偏移保持旧横向微凸、旧纵向更凹的方向，数值区间分别为横向外凸 0.030–0.188、纵向内凹 0.631–0.871 毫米。当前纵向其余 42 个站先命中另一材质，只有中心附近短段同层。正斜视对旧历史两线的 228 条实际 Blender 射线全部验证，最大位置差 0.000609 毫米。左眼仍只有 075 的局部比较用途。[真实旧网格复开与原生射线](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/render_002/historical/RENDERED.json) · [当前 075 纵向与界外保护原件](D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/wind/reading_001/SUMMARY.json)

原外环 33/39 个点具有保留 UV 邻面且两稿双视首层都可验证，27 点参与低频边界拟合，6 点留验。另取得 3 个未参与拟合的颊侧原生点，第 4 个颊侧指定邻域没有合格的双视原生点。所有合格外环作仿射位移拟合时，拟合 RMS 为 1.039 毫米，9 个留验点的三维误差最大 1.931 毫米。仅用脸颊、鼻侧或外眼角侧外环时，最大留验误差分别为 4.488、4.295、10.557 毫米。原位贴旧表面会将同投影中心向里移 2.965 毫米。分别搬运四种外环估计，未固定两端时中心反而外移 1.123–4.236 毫米。强行把两条横线端点贴合后，中心仍外移 0.604–0.639 毫米，而且中心两边假设坡向约 +0.115 至 +0.129，与现有同段约 −0.268 相反。纵向缺两端，无法完成同样的对接。以上只是在证据不足时暴露风险的只读数值对照，没有生成可试稿。[外环、留验误差及三类对照](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/analysis_001/RESULTS.json)

最小仍缺的是一条与现眼型同侧、从下睑过渡到脸颊的可信目标剖面，或能确定同层和两个端点的同姿态存稿。有这项才能判断纵向内凹属于应保留的自然沟，还是某一段确实应再填。现有风持旧档不改变保护和作用范围。

## 工程成本与保留项

冻结 0.096 秒，实际 Blender 重建全窗 4.416 秒，独立逐线与配准分析 3.502 秒。首个只读渲染启动时因脚本导入路径错误退出，1.702 秒。改正路径后，从同一历史参考和同一 V21 只读重开、复核原生数组、实际射线与取图各 2.493、3.192 秒，均正常退出。原尺寸标注与剖面另 0.999 秒。唯一新增的 .blend 是用作者 JSON 重建的私有诊断参考。用户原文件、现稿和两份旧可编辑稿均未改写。[首次失败与退出](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/render_001/historical/CLOSED.json) · [重开和原生照片原件](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/render_002/RESULT.json)

普通工具实际接入 `measure_same_side_surface`。隔离 Blender 与常规生产 stdio 的七工具目录中，本入口只开放同侧历史查询。摘要、横向 57 站、纵向 57 站、原图和同稿复读五次通过。原生旧面和历史轮廓与独立回读相差小于 0.00015 毫米，当前纵线仍是 15/57。错评估身份、错会话、试写请求、错旧源摘要实际拒绝。缺旧源无法启动，未发任何业务。两张 1440 原图的实际内容和打开路径字节一致，共 4,009,411 字节，在两套 stdio 及 Blender 全部退出后另行解码验证。复查前后原生坐标和编辑层一致，未打开编辑范围。首轮摘要实际成功后，实验脚本因历史写回函数没有返回值退出，保留 8.534 秒窗口；修脚本后完整窗口 20.250 秒，其间摘要 0.740 秒，横纵逐点分别 0.436、0.465 秒，原图 7.676 秒。另做缺源启动 0.681 秒。两窗均释放私有端口。本项没有把图像工具接收算作模型接收。[首个真实摘要](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/ordinary/stdio_001/SUMMARY.json) · [普通九次逐项线包](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/ordinary/stdio_002/RESULT.json) · [关停后原图与独立数值审计](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/ordinary/stdio_002/RECOVERED_AND_CLOSED_AUDIT.json)
