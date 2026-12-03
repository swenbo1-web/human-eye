# 052 独立复核　风持中心和鼻侧达标，联合稿可以打开看

**通过单个角色的隔离工程验收。** 风持 V21 的眼下联合稿已实际保存。普通插件重新打开它并核验形变，另一个 Blender 进程验证了全部 28,318 个顶点和可编辑键。打开文件，把 `Human Eye · Local Lift` 从 1 调到 0，可在同一视角切回修前，调回 1 就是这次的稿。四栏图片从左到右是修前、轻微档、轻档、联合稿。放大检查应优先用眼下和鼻侧图。外观自然度留给用户看稿。[联合稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/delivery/lift-bounded-visibility-052.blend) · [原轻档](D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041/engineering/candidate_001/wind_open_light/delivery/lift-040-light.blend) · [完整眼下](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/closeup_comparison.png) · [鼻侧近景](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/nasal_peak_comparison.png) · [斜侧](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/target_angle_comparison.png) · [全脸](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/portrait_comparison.png)

| 同一位置的几何读数，单位为毫米 | 修前 | 轻微档 | 轻档 | 联合稿 |
| --- | ---: | ---: | ---: | ---: |
| 7 毫米横线中心比对侧多凹 | 0.76510 | 0.55917 | 0.30742 | **0.30742** |
| 鼻侧最高点高于本侧横线两端的连线 | 0.04624 | 0.14070 | 0.25628 | **0.14066** |
| 下方 0.5 毫米平行线中心比对侧多凹 | 0.53946 | 0.35761 | 0.13535 | **0.14258** |

前两项同时达到 051 冻结的数值要求。主线中心与对侧的差缩小了 0.458 毫米，约为修前差值的六成。相对原轻档，鼻侧少凸 0.116 毫米，峰位向中心移了 0.846 毫米。平行线较修前也更接近对侧，较轻档多凹了 0.007 毫米。四张原近景上仍有明暗带。两侧是同角色参照，天然不对称、阴影成因和整片眼下平顺度不能从这两条线确定。[独立四态复算](../verification/m6_bounded_visibility_052_review/RESULTS.json) · [独立保存件来源](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/audit/INDEPENDENT_SAVED_AUDIT_001.json)

**现场保护。** 相对修前，联合稿实际移动 56 点，涉及 130 个三角面。从此前轻微稿切换时，两个基准合起来需核查 57 点、132 面。重新采集后的 132 面全部验完，交给精查的 1,828 对候选面及次序与原始穷举逐项相同。全笔实际使用 27,758,962 次包围盒工作，原上限为 30,000,000 次。写后部分实付 193,042 次，已包含索引扫描和保留项写入。额外遮挡片触发实际拒绝，另一个人工压低余额的实机控制恢复了此前轻微稿。[端点穷举](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/INDEPENDENT_ACTUAL_OCCLUSION.json) · [实际回滚控制](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/audit/INDEPENDENT_REAL_BUDGET_ROLLBACK.json)

下睑 518 点、对侧整侧 12,882 点、九个锁点及许可范围外的坐标逐位保持。原姿态检查发现新增穿插、边接触和翻面均为零。有 125 个位置固定的面角，其计算出来的法线随邻面变化，最大约 12.35°。原始法线数据保持。六张普通客户端实际收到的图已核对字节、稿件身份和相机。三组四栏拼图与鼻侧原尺寸裁图也已从对应文件逐像素核对。普通完整窗口 56.371 秒，包括另存和回收。主实验新增模型调用为零。已逐件复核 780 份原件，联合稿 SHA-256 为 `4ff33d440fd49d3987bb9a38663b7a8a1d814d35c31b6c6cf5b327091a53266c`。[普通入口记录](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_bounded_visibility_052/ORDINARY_ROUTE.md) · [规划侧复核程序](../verification/m6_bounded_visibility_052_review/review052.py)

## 仍需分清的局部效果

同一个 7 × 3 毫米窗口有 377 个采样位置。其中 251 个能在两眼确认同层皮肤且取得所在行两端，91 个目标点未能确认或涉及保护限制，另有 35 个可定位的点缺同行端点。整片仍低于原 80% 覆盖要求。规划侧只在 251 个有效位置上，单独复算每侧相对自身行端点连线的高度。按当前眼角对齐和 0.008 毫米数值分辨值，修前到联合稿有 181 点与对侧的高度差缩小，41 点增大，29 点的差值变化很小。这组数只描述一个对齐位置，不能把 41 点当成误伤数。[逐项计算及口径](../verification/m6_bounded_visibility_052_review/RESULTS.json)

名义差增大最多的点在登记中心下方 1.25 毫米、偏向眼外侧 0.75 毫米。按当前对齐，它与对侧的差增大约 0.199 毫米。用以前冻结的 281 种对侧位置再作探索性几何计算，这一点的变化从差增大 0.205 毫米到缩小 0.205 毫米，两种方向都有；中心的改善约 0.458 毫米则同向。离中心位置的这些变体尚缺逐项同层和斜侧证据。下一轮只读验证插件能否把确定改善与这种易误判的位置讲清楚，帮助调用方决定哪里值得复看。052 笔触及交付件到此收口。[053 只读验收](M6_PLUGIN_REFINE_BILATERAL_CHANGE_EVIDENCE_053_TASK.md)
