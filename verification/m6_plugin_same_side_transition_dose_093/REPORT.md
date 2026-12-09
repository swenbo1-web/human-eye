# M6 093 · 同侧回形与实际笔触剂量

两份 B 均通过真实落笔、保护和冷开检查，均未通过预登记的未标面和过渡线门。严格匹配总量和峰值的 B 整片收益略低于复验原笔。放开峰值的 B 被原折角守卫降到原剂量的 75%，单列为低剂量。自然任务实投 0/1，本轮封存。

原产品 A `5b425faa44f5cfffc8be9c81f475afe3c5b49cdd`。B 初版 `3573fbdd7967b1a4152ed88e466241ace4a4b06d`，经历史场景验源修复后实测 `26b3f32883548cb24eec5f5ada8c160c4e968973`。使用 092 同一真实 Lee 当前表面及已登记损前副本、同一位点、同一世界 Z 和 30 点公开许可。两组候选只有峰值上限不同。范围、许可证据、固定过渡线及评分方案均早于新候选结果。冻结方法采用研究中的二阶曲面能量思路，沿普通入口验证同侧材料和保护。[实施合同](/D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_SAME_SIDE_TRANSITION_DOSE_093_TASK.md) · [候选预登记](FROZEN_METHOD.md) · [独立固定评分域](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/scoring/INDEPENDENT_SCOPE_093.json)

## Artec 与 Lee 原笔回归

首先用本轮独立普通 Blender／生产 stdio 从 Artec 真实原件恢复 73242 的同材料参照，实际中档试笔与 091 冷开坐标逐点一致。64 点实动总量为 7.840000 毫米，峰值 0.284481 毫米，最大新增折角 5.941129°。524 面整片轴向 RMS 改善 0.028000419 毫米，243 近侧改善 0.074502629 毫米，281 远侧零位移和零改善。普通保护和接触通过，原形在实际撤回后逐点恢复，完整窗 60.717 秒。[实际普通回归](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/artec_001/A_main/RESULT.json) · [独立复算](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/scoring/ARTEC_ACTUAL_093.json)

Lee 原 A 在新会话实际保存并由独立 Blender 重开，全部坐标与 092 原件精确一致。原生 6 点实动总量 0.803691277 场景毫米，峰值 0.220500049 场景毫米。原 67 张未标面轴向 RMS 改善 0.000629038 U，低于 0.00070 U。留出线五种登记偏移的坡度误差改善约 0.0171，低于 0.056。原剂量匹配以冻结的 native 浮点量化余量为准。原 A 窗口 16.386 秒。[普通保存与原图](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/a_native/same_side/RESULT.json) · [冷开独立原笔评分](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/scoring/OLD_ACTUAL_093.json)

## 实际落笔与独立评分

首版 B 两组都在写前返回 `historical_full_visible_scene_unverified`。原生独立打开历史归档证实只有一个含模型的场景、一个网格、无实例或其他可遮挡几何。另外的空场景和没有实例的空物体影响了原登记的完整场景资格。恢复版利用同一 Blender 独立读回程序验证精确归档、帧、比例、世界几何和对象清单；若身份、实际对象或校验失败则保留拒绝。冻结分配、相机、守卫、配准与评分域保持一致。[首版匹配组](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/b_peak/same_side/RESULT.json) · [首版原上限组](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/b_total/same_side/RESULT.json) · [归档独立验源](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/archive_probe_002/NATIVE_ARCHIVE_INVENTORY.json)

恢复 B 在两视中复认全部 78 个请求核验的实际面内和点位证据；最终参与分配的 6 点仍受现有原生范围和材质约束。每份 B 实动的 4 点都在旧笔六点内，原始 30 点授权作为上限。两份 B 从真实普通流程保存，独立 Blender 重开对照 1→0→1 三态。全表采用保存件重新求值，不使用理论位移作为实测。[独立冷开与判定](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/scoring/FINAL_DOSE_AND_TRANSITION_093.json)

| 普通工况 | 总位移 / 峰值，场景毫米 | 67 张未标面相对修前 RMS 改善，U | 中心改善 / 剩余，U | 实际最大新增折角 |
| --- | ---: | ---: | ---: | ---: |
| A 复验原笔 | 0.803691277 / 0.220500049 | 0.000629038 | 0.003160163 / 0.011735401 | 6.9399° |
| B 匹配原总量和峰值 | 0.803691335 / 0.220500049 | 0.000620278 | 0.003160164 / 0.011735401 | 7.9575° |
| B 保留原 0.600 单点上限 | 0.602768443 / 0.289060350 | 0.000582259 | 0.004140791 / 0.010754774 | 7.4931° |

本夹具 1 U 为 60 场景毫米。匹配组总量仅差 0.000000058 场景毫米，落在 0.000006141 的原生量化界内。它的未标面净收益比 A 少 0.000008760 U。另一组满量新增折角 9.7617°，0.5 档和一次既有 091 中点复验后实际接受 0.75 档。该稿中心改善较大，未标面收益仍低于原笔。三个终稿都未达到 0.00070 U 的门，剩余内凹超差面积分别约 0.031297、0.031299、0.031587 U²，外凸超差面积均为零。[实际剂量及面积原表](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/scoring/FINAL_DOSE_AND_TRANSITION_093.json)

匹配组五条留出偏移的坡度误差改善依次为 0.01710、0.01685、0.01739、0.01709、0.01713。原上限组为 0.02074、0.02043、0.02109、0.02072、0.02077。每项均低于 0.056。全覆盖的横、纵测线未发现超出测量界的恶化。已冻结正常范围、下睑、对侧与圈外坐标均保持，未发现新增穿插或翻面。每份稿有 89 个固定坐标角的求值法线仍随邻面而变，最大角变 A、B 匹配、B 原上限为 1.983°、2.048°、2.734°，原生编码保持。三组中性斜侧近景的最大通道差只有 2、2、3/255，三组全脸为 2/255。图片说明出处和可见上限，现有证据不足以认定外观变顺。[保护、接缝及原图像素差](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/scoring/FINAL_DOSE_AND_TRANSITION_093.json)

## 普通实物与绝对用时

| 工况 | 准备 | 笔触预览 | 同稿原图 | 审阅 | 同请求另存及独立核验 | 完整窗口 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 0.616 s | 2.174 s | 4.652 s | 0.136 s | 1.086 s | 16.386 s |
| B 匹配 | 1.351 s | 2.228 s | 4.821 s | 0.125 s | 1.130 s | 17.592 s |
| B 原上限 | 1.390 s | 2.269 s | 4.725 s | 0.123 s | 1.128 s | 17.596 s |

完整窗口还包括进程启动、观察与原生复认、回执、额外独立冷开和关停。B 历史归档实验证明各约 0.75 秒，在同稿预览中复用。两次候选求解各 9／28 步，17.774／55.044 毫秒，已包含在笔触用时中。计时每工况仅一次，保留实际成本供复核。

| 可编辑研究稿 | 同稿修前／修后原尺寸 PNG 与收发 |
| --- | --- |
| [A 原笔 Blender](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/a_native/same_side/delivery/lift-decision-4b0196822c521d5b5921cd4a99ddbba2.blend) | [四原图、保存与冷开回执](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/a_native/same_side/RESULT.json) |
| [B 匹配 Blender](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/b_recovery_peak/same_side/delivery/lift-decision-9d41ac938d523c93a39e6cf2b68ccfd4.blend) | [四原图、保存与冷开回执](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/b_recovery_peak/same_side/RESULT.json) |
| [B 原上限 Blender](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/b_recovery_total/same_side/delivery/lift-decision-65f707371181e8bbccbc51a8acad2a41.blend) | [四原图、保存与冷开回执](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/b_recovery_total/same_side/RESULT.json) |

普通 App 用 B 原上限设置完成一笔预览、四张真实原图回传、审阅及精确撤回。退出后四图均可打开，原生状态摘要完全一致，已用试笔额度照实记账。健康、同形换光、仅对侧、当前真实前景和历史错配五种情况都通过同一可编辑工具目录验证拒绝，原形与 1 次剩余额度保持。前景首跑的实验驱动在置入前景前报属性错误并保留；修复驱动后的同一对照独立完成。含首跑在内共 20 次场景业务、63.016 秒。试笔撤回格 7 次、21.037 秒，其中请求往返合计 9.949 秒。五个对照各为 9.442、6.774、6.309、6.558 和 6.694 秒，前景首跑另 6.201 秒。[实际 App 原包、计数与收尾](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/consumer/APP_PREFLIGHT_FINAL.json)

生产 stdio 另实测了错会话以及审后对象位移。旧保留票据真实收到 `external_edit`，没有交付文件，外改与活动形态键均经原生读回；操作者精确恢复外改后仍拒绝再次审阅旧票据。此格记录为拒绝和状态保持，普通精确撤回由未受外改的 App 格独立验证。[生产保护和阶段成本索引](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/ENGINEERING_LEE_093.json)

## 风持只读回归与去留

同一稿中两眼的 7 毫米横截线能量到中心凹深差约 0.765 毫米，区片可证覆盖仍是 251/377。现版 B 的普通历史对照重新运行 5.495 秒。现稿向脸颊的截线上可测 4/8 站，旧稿自己的截线可测 8/8 站但当处皮肤未登记。跨稿两侧各为 0/81，结果保留 `repair_direction=null`、写入 0，保护与原件均由原生源核验保持。[原同稿横线回执](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/ordinary/wind_calibration_002/base/OPPOSITE_EYE.json) · [093 普通跨稿读回](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/engineering/wind_001/B_wind/ORDINARY_CHANGED.json)

Lee 的中心、连续横纵测线、坐标保护、普通 App 和可编辑实物都通过相应工程检查，未标整区与留出过渡线均未达门槛。保留本轮实物及候选证据，原生产路径继续使用。现有订阅自然题未投，真实模型回合、用量和额外费用均为零。独立留出迁移未进入。着色分层、多姿态接触、正式部署与远端操作均未运行。

## 清理

仅回收本批可从 Git 重建的展开件和归档、拥有保留原件的字节相同副本、已退出的私有 Blender 自动存档及 Python 字节码。逐项回收 800 文件、179,332,699 字节。实际证据目录由 2,605 件、929,226,284 字节降至 1,805 件、749,893,585 字节，清理收据另计。清理后重新解码本批 30 张原 PNG 和共享只读 33 张，独立冷开 3 份本批 `.blend` 和 8 份共享只读 `.blend`，摘要均一致。24 个私有 GUI 槽、99 个已记归属的进程代次、24 个私有端口经实际退出和现场普查核验均已回收。[实际删除与复开回执](/D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093/cleanup_093_receipts/CLEANUP_RESULT.json)
