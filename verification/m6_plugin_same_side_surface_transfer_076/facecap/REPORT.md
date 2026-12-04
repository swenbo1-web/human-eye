# 076 Face Cap 变表情留出

**Face Cap 只支持保留当前。** 当前及历史共同可核 9 个外环拟合点、0 个独立留验点和 12 个内部点。仅按正面投影圈出的留验环也只有 3 个原生点，少于 8 点门槛。边界迁移在拟合前停下。把中性旧面深度直接套回凹陷会降低这 12 张完整可测面的误差，也会改动正常皮肤。健康对照的 12 个候选点都会被旧面带动。没有提拉、另存新稿或模型回合。 [独立评分](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/comparisons/scored_001/RESULTS.json)

## 原件、表情和保护

使用 Face Cap 向 Three.js 提供的 r169 原文件和任务中核验过的纯几何解包件。SHA-256 分别为 `6bfce6d0…0b5f64` 和 `f3f69653…5541a1`。实际 Blender 取头皮肤对象，原生 2,694 点、5,032 张三角、52 个形态键。中性档将键全部置零。当前姿态把 `eyeSquint_L` 置为 0.55、`cheekSquint_L` 置为 0.68，其余为零。独立施加两键各自改变 194、476 个原生点，合成姿态与中性差异涉及 484 个点。旧与当前的外环共同点实际有最高 3.732 场景毫米切向变化和 0.677 场景毫米深向变化。这里的一个 U 是当前双外眼角三维距，试验导出用 60 场景毫米表示 1 U，未认定真人实物尺寸。 [来源和实际求值](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/private_operator/intake_001/INTAKE.json)

实际在原正面用两眼内外角、睑缘和颊侧解剖定位，建立同一正面及 26° 斜侧。冻结同侧椭圆、内外两组环和天然睑缘与鼻侧保护。两视在同一原生三角的内点重测，历史与当前使用相同原生编号和角序。配对证据还保留老姿态跨登记环的位置差。另一个颊侧点不参与拟合。载入后的下睑和脸颊过渡有被明确区分。模拟凹陷是紧支撑三次曲线，实际改变 12 点，最深 0.024228 U，保持固定边与外环。公开当前稿仅含烘焙后的当前头皮肤。独立 Blender 重开 5/5，实际求值坐标及三角逐项相同。没有残留形态键、动作、UV、原纹理、自定义法线或健康备份，只有遮挡格保有真实前景物体。 [登记范围及视图](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/public/build_001) · [五份重开](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/reopened_001)

## 封存比较

保持法与直接旧面法只比较同一已证当前域。直接旧面法以同原生点的旧深度代入，固定当前横向坐标。下表是数值对照，没有在 Blender 执行对照位移。第一份受损预测先封存，随后单独发布健康和只换灯对照，四个条件全封存后才读独立健康真值。

| 条件 | 完整同证三角面／面积 | 保持 RMS | 贴中性旧深度 RMS | 贴旧误动正常原生点 | 边界迁移 |
| --- | ---: | ---: | ---: | ---: | --- |
| 凹陷 | 12／58.827 场景 mm² | 0.62195 场景 mm | 0.13444 场景 mm | 4 | 无合格预测 |
| 真前景 | 1／5.452 场景 mm² | 0.45184 场景 mm | 0.16820 场景 mm | 4 | 无合格预测 |
| 健康 | 12／58.827 场景 mm² | 0 | 0.13444 场景 mm | 12 | 无合格预测 |
| 仅换灯 | 12／58.827 场景 mm² | 0 | 0.13444 场景 mm | 12 | 无合格预测 |

无前景时，横线、纵线、独立平行线各有 27、19、23 个实际同层站，仅涉及 10、7、8 张独立三角。整面三角的配对还要求三个原生角全部有资格，实际各保留 16、11、6 个站及 15、10、5 个相邻斜率段。凹陷的独立竖线保持／贴旧坡度 RMS 为 0.2853／0.0330，仍有正常点误改。真前景将纵线从 19 个可见站降为 8 个，独立面从 7 降为 4，没有任何三角三个角都具完整证据的配对纵线段。旧深度的凹陷数字不能外推到这条缺失线。健康和换灯 Blender 实际用 `Default`、`basic.sl`，相同瞳下头部坐标，预测各字段逐位一致。 [受损封存](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/comparisons/affected_001/FROZEN.json) · [四态封存](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/comparisons/controls_001/FROZEN.json) · [揭晓次序](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/comparisons/scored_001/REVEAL_AUTHORITY.json)

独立原件进程耗时 2.975 秒，冻结与实际 Blender 渲染、另存对照耗时 3.752 秒。开发期单独后台加载整个插件命名空间时缺 Pillow，首份日志保留。沿用已有原生核查的命名空间加载方式后，第二个实际 Blender 读取返回精确 9/0/12 及 `same_side_insufficient_visible_boundary`，权限和写入均为零。这一项为原生核查，普通 stdio 的实际结果另记。 [首次失败](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/native_module_probe_001/BLENDER.log) · [原生核查](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/native_module_probe_002/RESULT.json)

## 正常插件收发和实图

固定产品 `954e3adf0` 通过真实私有 GUI 的普通七工具 stdio。四个条件均返回当前场景和历史来源已验证、目标未知。凹陷、健康、换灯为 9/0/12，真前景为 9/0/9。每格复用同一引用读取向脸颊的纵线附近原生样点，原有读数和身份不变。每格伪造引用均由实际插件拒绝。原生坐标和形态键前后相同，无稿件写入，stdio 和各自 Blender 均正常退出且端口已释放。

第一次凹陷取图实际发回正脸与斜侧两张 1440×1440 原图。检验脚本按发布目录排列和线包排列直接配对，因两种顺序不同误判。按回包角色和原图摘要，在首份原线包上重验 2/2，相同的两个文件退出后也可读取。随后同一工程受损格重测，复核完整前后原生坐标和同稿两张原图，未重跑独立预测。 [首份回包原图复核](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/ordinary/first_receipt_rechecked/RESULT.json) · [正脸原图](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/ordinary/ordinary_002/damaged/portrait.png) · [斜侧原图](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/ordinary/ordinary_002/damaged/target_angle.png)

| 正常工况 | 首份测量 | 同引用复读 | 伪造参考拒绝 | 包含启动、关停的全程 |
| --- | ---: | ---: | ---: | ---: |
| 凹陷 | 0.160 s | 0.061 s | 0.037 s | 10.004 s |
| 真前景 | 0.195 s | 0.062 s | 0.039 s | 6.150 s |
| 健康 | 0.197 s | 0.063 s | 0.037 s | 7.583 s |
| 仅换灯 | 0.176 s | 0.063 s | 0.038 s | 5.158 s |

凹陷同稿两张图的实测传输单次 4.069 秒，线包 2,616,946 字节，包含于该格全程。无模型、无试笔、无新成品。 [原普通回包与实际进程退出](D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap/ordinary)
