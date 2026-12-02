# 032 独立复核　中心减浅了，局部遮挡还会让插件看错点

Face 和雷彻都从上次选好的中档开始。插件在第一次成功的试笔回包中就给出了实际变化，当时模型还没取图。用 Blender 独立打开两份工程件，逐点核对了未修源、中档、这一笔和重新开启末笔后的坐标、拓扑和变换。两例确实达到中心剩余凹差减半的目标。随后加的遮挡对照发现，目标点被盖住、旁边皮肤仍可见时，现有算法有时还会给出确定的深度和外提建议。032 保留为原两份可见试稿的工程证据，遮挡条件下的通用资格不足。[逐项复核](../verification/m6_center_transition_032_review/RESULTS.json) · [实际试笔、原图与运行分段](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_center_transition_032/HANDOFF.md)

| 在已登记、两次都能核对的样本中 | Face | 雷彻 |
| --- | ---: | ---: |
| 中心相对同姿态参照的凹深，修前 → 试稿 | 1.761 → 0.881 毫米 | 0.576 → 0.288 毫米 |
| 仍凹超过 0.105 毫米的采样点 | 125 → 123，共 210 点 | 4 → 3，共 4 点 |
| 实际移动的顶点 | 68 | 3 |
| 全部登记点到参照的位置误差，按均方根计 | 0.716 → 0.516 毫米 | 0.696 → 0.502 毫米 |
| 原生顶点核对总数 | 29,299 | 25,768 |
| 睑缘、对侧眼和许可范围外的坐标误动 | 0 | 0 |
| 固定顶点处渲染所用的角点法线最大转角 | 9.31° | 1.86° |
| 首包中只读探测本身用时 | 0.265 秒 | 0.140 秒 |

Face 有 64 点的改善超过量测不确定度，只有两点新进入 0.105 毫米界内。两例的正常试稿都通过了相对中档及未修源的端点穿插和翻面检查。固定点仍可能因相邻面的形变而改变表面朝向，Face 的一个相邻三角面转了 32.49°，雷彻为 4.00°。这可以定位潜在明暗变化，实际阴影和审美仍须看同机位原图。[Face 斜侧修前](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032/engineering/candidate_002/face/COMPLETE/target_angle_before.png) · [Face 斜侧试稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032/engineering/candidate_002/face/COMPLETE/target_angle_preview.png)

同样使 Face 中心到 0.881 毫米，只补中心的实际重开件整区误差为 0.664 毫米，连同过渡修为 0.516 毫米。两者位移总用量分别为 5.553 和 28.095 毫米。另用同中心、同总量的均匀分配作离线比较，整区误差为 0.526 毫米，平均面朝向误差为 8.73°，121 点仍超差；本候选为 8.81°、123 点。不同指标各自列出。雷彻只有一个完整可评分源三角，三种分配在实际网格精度下相同。严格要求 Face 内圈 49 点全都减半时，点 8356 至固定点 8509 的边只允许再动约 0.004 毫米，该点需要约 0.548 毫米；普通入口据此保持原稿。[独立数值](../verification/m6_center_transition_032_review/RESULTS.json)

## 同一笔，两个外观意见

两个独立 Sol medium 会话收到同一 Face 试稿的六张规定原图。逐张比对实际模型输入、普通工具输出和工程件的冷重渲，文件字节完全一致。编辑者在约 40.92 秒就收到实测，59.54 秒收齐规定图片，认为外观收益看不清，随后撤回。只读复审者看见同一笔的历史状态，认为中心变浅、过渡值得保留。原始现场读回证实编辑会话回到中档，复审没有切稿，两次会话选存的文件共零份。两个意见都保留。[编辑者答复](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032/runtime/editor_001/face/turn_1/FINAL.txt) · [只读复审答复](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032/runtime/reviewer_001/face/turn_1/FINAL.txt)

两份工程件可以直接放大或旋转，保持中档层权重为 1，用 **Human Eye · Last Stroke** 在 0 和 1 间切换，就能比较中档和这次试笔。[Face 工程稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032/engineering/candidate_002/face/delivery/lift-face-positive-032.blend) · [雷彻工程稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032/engineering/candidate_002/richie/delivery/lift-richie-positive-032.blend)

## 误伤检查中发现的一条具体边界

原 032 的两个对照成立。Face 圈外点 7030 原本就凹 0.135 毫米，正常试笔没有动它，检测也没有把它列为缺陷。另一个隔离副本里实际改动 7030，保存入口拒绝变更后的过期稿，独立比较实际坐标及形态键也确实定位到了 7030。旧遮挡例盖住了点 8061 的周边，插件正确返回未知。[越界点原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032/scoring/ACTUAL_OUTSIDE_MOTION_002.json) · [旧遮挡回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032/engineering/candidate_002/face_occluded/OCCLUSION_DETECTOR_RESULT.json)

规划侧在实际 Blender 中另做四种只读诊断。每个角色均用原保存件、同一姿态、原 032 原生绑定、可见性函数、求解建议和检测代码。无遮挡时先重现原数值。再在私有进程内加入带有明确所属物体的前景面，用从同一方向直达**要报告的位置**的独立射线核对第一层。调节的只是前景在视线中的覆盖宽度；角色、保存件与源文件都没有被写入。

| 受检位置 | 精确位置上第一层是什么 | 原 032 在原生诊断中的实际结果 |
| --- | --- | --- |
| Face，中心以外的点 7310，前景宽 0.021 毫米 | 前景面；登记中心仍可见，原初始表面绑定通过 | 把该点报为确定仍凹，并给出 0.253 毫米外提建议 |
| 雷彻，点 19021，前景宽 0.137 毫米 | 前景面；登记中心仍可见，初始表面绑定通过 | 把该点报为确定仍凹，并给出 0.390 毫米外提建议 |
| 同两点，扩大前景使近邻样点也被挡 | 前景面 | 都返回未知。Face 该点建议移动为零；雷彻整笔无法取得所需证据 |
| 只盖住登记三角内部的实际中心，保留角点附近视线 | 两例中心都直接命中前景 | 首次绑定会正确拒绝；独立调用已持有试稿的检测函数却仍报中心可测。该格没有普通保存结果 |

问题出在证据和报数的位置之间。原代码为了给共享顶点找一个明确的源面，会把射线稍微移向相邻三角内部；只要某个附近采样看见皮肤，就可能给顶点本身报深度。中心的检测又使用三个角附近的可见标志。上表证实这种替代在窄遮挡边界会出错。诊断核到了真实原生模块和求解建议，没有执行新试笔，没有发布误动成品，也没有估计它在普通资产上的发生率。[Face 四项实测](../verification/m6_center_transition_032_review/face_readback.json) · [雷彻四项实测](../verification/m6_center_transition_032_review/richie_readback.json) · [可复现的 Blender 检查](../verification/m6_center_transition_032_review/reopen.py)

已校验 2,436 件原始工件的字节及 SHA-256、三个版本的源码与 Git 对象，以及历史正式运行的真实收发与关停。首轮规划侧重开在桌面库 Pillow 导入时退出，未运行可见性对照；改用与原生宿主一致的独立模块导入后，在原保存件复核。历史只读副本缺少完整基底和具名键证据，安全结论来自现场两端及工程重开。正式桌面继续使用 006。下一步先在普通入口复现并修正上述两处遮挡错判，再考虑新增笔触或扩大使用范围。[033 实施约定](M6_PLUGIN_REFINE_POINT_VISIBILITY_033_TASK.md) · [复核入口](../verification/m6_center_transition_032_review/audit.py)
