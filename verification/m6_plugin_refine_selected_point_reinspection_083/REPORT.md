# M6 083 · 复看模型自己选中的眼下点

新版在正式任务中被模型主动使用两次，两张新斜侧图均实际入模并复认自选原点。历史同组织读数进一步改变了模型的落点选择。新版耗尽业务额度，原路径的精确点移形依据仍不足，两组均未落笔。风持只读保留原形，终答提出的方向超出测量能证明的范围。

Artec 两组都能使用普通 M4 和 M6。B 的新增动作 `reinspect_reference_point` 接受模型明确给出的当前正脸坐标或小框中心。它在 M6 当前 Blender 中获得原点的首层原生面、面角、重心和世界点，经同版 M4 的实际父帧、原生斜侧新图和复点，再在 M6 用新子相机验证原点的连续射线。原点、父帧整数像素中心和子帧复采样分别返回。复看本身不选择历史参照、编辑范围或力度。只有当前同点证据成立才给原地址，历史同组织与能否动笔仍走原 M6 检查。[固定方案](D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_REFINE_SELECTED_POINT_REINSPECTION_083_TASK.md)

三处冻结原点的父帧整数采样提供了独立对照。同面误差也须单列。尤其是第一点的连续投影列为 669.999995，按实际矩阵取第 669 列，按尺寸比例会取第 670 列。[独立校准](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/scoring/INDEPENDENT_CALIBRATION.json)

| 原图选点 | 原首层面 | 960 帧整数采样 | 与原点相差 |
| --- | ---: | ---: | ---: |
| 082 A 的首选 | 73276 | 73263 | 0.05881 mm |
| 082 B 的首选框中心 | 93614 | 93580 | 0.02601 mm |
| 082 B 的次选 | 73246 | 73246 | 0.02565 mm |

B 在三处都实际拍出新的斜侧原图，并从子相机连续射线依次复认 73276、93614、73246。普通整数复采样仍取得表中的邻面或同面偏移，完整保留。三笔从普通请求起分别用时 21.537、18.655、18.452 秒，分别包含原生原点、M4 父帧／新子帧／复点和 M6 的连续复核。原生面 93614 仍为许可外，只返回观察。实际编辑更改后，普通入口返回旧图已失效。首轮验证驱动将原生拒绝误判为失败，原回执保留。[三点图像与射线复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/scoring/ENGINEERING_B01_READS.json)

正式候选固定为 `67ccca2b309849ca20b94eba6f98d95e3191fc06`，同点测量和拍摄沿用首版。接收新斜侧图不能代替取得首图和旧稿原图。最终候选保留普通比较、准备原有的图片交付条件。

A 和最终 B 都在调用者原点 `(1000,560)`、原生面 73246 上完成实际准备、试笔、四图审核和逐位撤回。B 另核实试稿正在活动时旧原图会失效，试笔前比较仍要求实际取到首图和旧稿原图。两份试稿坐标和原生面序逐位等同，各移动 64 点，实际总位移 7.840 mm。冻结 524 面 RMS 从 0.305150 降至 0.277105 mm，超差面积从 59.698862 降至 59.469014 mm²。正常、睑缘、对侧和圈外零位移。A、B 成功工程槽分别为 104.435 和 91.130 秒，内容和前序恢复次数不同，用时只作实际账目。[工程汇总](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/ENGINEERING.json) · [独立原生复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/scoring/ENGINEERING_FINAL_NATIVE.json)

082 图像评分已用真实 App 原帧重放。两组都实收同稿四图并在收到后提交，分母为 2/2；修前整脸缺单独下载链接。083 的评分按产品回包中的照片角色、原始图块、稿件和相机签名识别，独立记录终答链接。[082 原件重放](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/scoring/REPLAY_082_LIVE_IMAGE_ROLES.json)

既有 Blender MCP 单元测试 8/8 通过。Live MCP 测试有 21/22 通过，其中一条旧断言期待目录不含已经公开的 `human_eye_surface_nearest`，冻结 M6 基线与候选都复现同一失败。

## 普通 App 资格

实际 A、B 均显示同一 M4 工具及相同的 M6 工具名，只有 B 的局部精修新增复看动作。B 的真实 App 资格把三个实到的独立 M4 请求与真正收到的子图逐个对上。M6 原地址与原生面一致，输入场景外改后旧读被拒。B 资格 55.530 秒，验证了复看也不能替代普通图库中未交付的原图。正式只使用固定三格五问，未新增辅助模型会话。早期 A 私有窗口范围、A 代理导入和风持预飞报告驱动的失败各自保留。[资格总表](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/app_gate_001/SUMMARY.json) · [真实 App B 子链复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/scoring/ZERO_B_NESTED_WIRE_PROOF_VERIFIED.json)

## 正式自然任务

B 首问先指画面右侧，第一次明确自选点 `(1004,566)` 命中面 73271，相对同组织历史点向内 0.857411 mm。模型两次主动使用新增动作。首张新子图在 69.041 秒实入模，连续射线复认原点，整数复采样同面偏约 0.02655 mm。第二张在 157.898 秒到达，原图点 `(445,468)` 的独立历史差为零。模型指出新斜侧光暗不足以单独判断。续问根据历史同组织读数把锚点改到 `(1002,577)`，距首选原点 0.83016 mm。该变化依据另一次几何比较，不能全部归因于新斜视。B 的两笔复看各有三笔 M4 下游业务，12 笔直接业务加 6 笔下游耗完额度，后续许可三角面请求未发至生产服务。没有绑定、试笔或另存。[逐时刻证据与链接核验](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/scoring/B_FORMAL_CLOSED.json)

A 在机器提名前自主说出 `(1005,560)` 和 `(1005,584)`，两处均命中真凹区。正式始终使用 M6 原路径，M4 调用为零。终局用 M6 比较 `(1002.5,570)`，原生面 73260。普通回包保留原形，符合模型的实际停手。终答所称「精确点绑定后」未发生，普通业务只有比较而无绑定状态。两问共十笔实到业务，原生网格零改动。[逐时刻证据与链接核验](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/scoring/A_FORMAL_CLOSED.json)

风持单问复述了两处各自的截线、现稿颊向 4/8 覆盖和同组织关系未建立，实际零写并返回两张原图。终答仍建议收掉外鼓和借用旧稿的浅凹走势。0/81 的跨稿同组织结果不能证明应向哪边改，定方向未通过。[原答复](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/wind_readonly/turn_1/FINAL.txt)

| 正式槽 | 各问耗时 | 实到场景业务 | 全槽耗时 | 输入／缓存输入／输出 token |
| --- | --- | ---: | ---: | ---: |
| Artec B | 236.814／119.463 秒 | 12 直接＋6 下游 | 373.290 秒 | 546,934／500,864／7,388 |
| Artec A | 178.476／114.975 秒 | 10 直接 | 308.531 秒 | 469,194／421,888／5,895 |
| 风持只读 | 102.261 秒 | 3 直接 | 111.530 秒 | 72,891／57,984／2,713 |

正式五问全部完成，31 笔真实场景业务，输入 1,089,019 token，其中缓存 980,736，输出 15,996。资格无新增模型回合。Artec 自然复看是 B 的 1/1 会话、2 次真子图，A 自然调用 M4 为 0。实际绑定、试笔和四图审阅在两组均未走到，完整交付为 0/2，三格原生网格零改动。证据支持新增动作被自然采用和正确复认，同一对照不足以判断提速或提高完成率。[原始用量及业务收发](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/COSTS.json)

## 文件与收尾

- 正式 B 两张模型实收的斜侧新图均可打开，保留每槽原图链接。[右侧首选的新斜侧图](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_B/delivery/open_point_reinspection/e39abda7d1a1964a2784ba0c74d8667357843269924a861232679d0c55e5937b.png) · [左侧对照的新斜侧图](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_B/delivery/open_point_reinspection/2c6ca0a77d85b6af15bcc5215197d5b50c7150ccbad4e79879f1577812481ce7.png)
- 风持原图及工程前后图见交付清单。工程实际试笔均撤回，正式无保存件可冷开。[文件与摘要](DELIVERABLES.json)
- 删除 757 件可重建文件，共 500,885,381 字节。同口径文件数由 2,634 减至 1,877，字节由 888,375,525 减至 387,490,144。清理后实际重新打开本批 18 张图和已有 16 张原图，25 个私有端口均已释放。[清理与复开](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/cleanup_083_receipts/CLEANUP_RESULT.json) · [原件索引](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/RAW_INVENTORY.json)
