# 079 独立复核 · 模型能换对参照，试笔仍卡在首问

**保留隔离版的双区核查。** 在 Artec 这一个有可信同部位旧稿的案例，普通插件把“想修的地方”和“想借的地方”分别落到原生网格。模型根据读数换了要修的位置和参照版本。工程操作者随后走通了同一接口，但正式两组模型在首问已用完额度。风持的两稿无法证明同一组织，模型仍给出了压低皮肤的方向。产品保持隔离研究状态。[固定合同](../../docs/M6_PLUGIN_REGIONAL_REFERENCE_CHECK_079_TASK.md) · [规划侧复算结果](RESULT.json) · [实施交接](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_regional_reference_check_079/HANDOFF.md)

## 两块皮肤究竟哪里变过

我用已封存的 Artec 两份原生表面，按每个原图位置重新找当前正面和斜侧的首层，再把同一个三角重心投到历史稿两视。正式版的含端点格与规划侧逐格分类相符。原目标框 56/81 个位置能比较，全部没有超出 0.021 场景毫米复量界，25 个未知。原参照框 81/81 个位置能比较，3 个向内变化，最大实测 0.798880 毫米，规划独立复算为 0.798875。078 预检采用单元中点取样，得到 4 点、最大 0.665185 毫米。两组取样回答各自所测位置，整片皮肤的理想形状仍须额外证据。[普通双框原包](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p03/B_artec/REPLAY_B_TWO_BOXES.json) · [规划原采样](../m6_regional_reference_check_079_preflight/CALIBRATION.json)

新版最终改选现稿正脸 `(1002.5,563.75)` 并选同侧旧稿。这一材料点确实向内约 0.799 毫米。原版也把候选转到右框，最终选的 `(996,571)` 确实向内约 0.870 毫米。同次终答另称变化集中在 `(1000,520)`，该材料点的跨稿位移实际为零。新版提供了更清楚的位置依据。两版均能改选的一对素材不足以归因整体选区成功率。[新版终答](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/artec_B/turn_2/FINAL.txt) · [原版终答](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/artec_A/turn_2/FINAL.txt)

风持现稿斜侧框有 37/81 处双视确认当前登记皮肤；旧稿 81/81 首层可见，旧皮肤材质身份仍缺证。两个框各自的跨稿同组织对应都是 0/81。沿脸颊方向能在现稿读前 4/8 站，在旧稿读 8/8 站，起点也不同。正式终答准确报告了这些限制，却据此要求压低现稿开头 1.5 毫米。这个方向缺少可验证目标。本例保持现稿，不能按正确修形判断计分。[斜侧测量](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p03/B_wind/WIND_LATERAL.json) · [风持终答及两张原图](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/wind_B/turn_2/FINAL.txt)

## 工程实际修到了多少

取普通入口的修前、预览、撤回三份坐标，与冻结的原始评分域交叉检查。524 个未用于指定修形位置的面、共 92.662 平方毫米，面积加权 RMS 从 0.305150 降至 0.276432 毫米，减幅 **9.41%**。超差内凹面积从 59.698862 降至 59.457560 平方毫米，减幅 **0.40%**。64 点移动，峰值 0.276682 毫米，许可内原本正常的 729 点及硬保护、许可外均零位移。普通端点审核记录没有新增穿插、翻面，独立数组确认撤回逐位恢复。中性近景两张原图有 17,371/2,073,600 像素的最大通道差至少 4/255，尚无用户审美结论。工程稿已撤回，保有原图和原生数组；正式模型另存为零。[原生评分](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec/UNALTERED_524_FACES_SCORE.json) · [试稿原图入口](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_regional_reference_check_079/DELIVERABLES.json)

## 第二问和调用核账

真实资格会话的第二问执行号同时出现在普通请求与 App 回执，两端正文 4,800 字节逐字相同。正式三格六问均各投一次。按普通服务原始输入、输出、实际执行号和单独的 SQLite 额度台账复核，**正式实际往返为 43 次**。实施交接及报告的合计写成 41 次，逐格数正确。业务拒绝也占用了已转发请求的额度。实验中继另有“12 次”的旧错误文案，实际每格上限是 18 次。[资格原件](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/q2_smoke_001/QUALIFIED_RECOVERED.json) · [正式成本](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/COSTS.json)

| 正式格 | 首问已返回 | 首问额度拒绝 | 追问已返回 | 追问额度拒绝 | 两问结果 |
| --- | ---: | ---: | ---: | ---: | --- |
| Artec 新版 | 18 | 1 | 0 | 1 | 新目标和同部位旧稿明确，未试笔 |
| Artec 原版 | 18 | 1 | 0 | 1 | 转向右框，局部判断含错，未试笔 |
| 风持新版 | 7 | 0 | 0 | 0 | 追问沿用首问证据，给出无支撑的修形方向 |

新版 Artec 的第 1 次只列图库。第 2–7 次是同一个批次里的 6 个比较，缺少原图签收而全部被拒。第 8 次取图。第 9–14 次有 6 份成功比较，正文合计 79,337 字节；真实入模的分组出现截断，能逐字找回第 9、14 份完整正文。第 15–18 次再次发送先前已经成功的 4 组相同参数，重取 52,870 字节；模型提取的四条投影中，特征、覆盖、跨稿读数、逐点状态及参照截线能与服务原文逐项匹配。正式三格共消耗现有订阅输入 964,299 token，其中缓存 831,232，输出 18,951。三个完整槽合计约 772.39 秒。原版与新版任务质量不同，未作速度收益比较。[逐问收发](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/AUDITED_RECOVERED.json)

## 下一轮应改哪一处

优先解决模型从两框复核走到一笔真实试稿的调用成本。第 13 次普通请求已经在一份回包里给出了两框覆盖、显著变化的位置、可复看的旧稿对应点和明确的只读状态。离线用该次实收字段做简表需 1,794 UTF-8 字节，原正文为 13,912 字节。对同一做法，风持第 6 次回包可用 1,627 字节保留两框零对应及颊向证据不足。简表尚未送给正式模型。后续可在现有入口把所需原图一次交齐，默认返回这份证据，详细截线按需取，并直接表明当前证据能否确定变形方向。用相同的 18 次总额，验模型能否在 Artec 自行试笔并看同稿近景、全脸，在风持逐项报告可看的截线和仍未知的修形方向。这样可在相同总额下直接检验模型能否完成整项任务。[实收字段、取样与复算程序](recheck.py) · [两份离线简表](RESULT.json)

## 清理和固定版本

实施固定为 `b75b5dc8f2eb9813d74c6e1c0230145dd9a41ef3`，产品为 `fe554235c10eeb1886dbb59dff4c514f9477d855`。逐件复核了清单内 1,326 件、555,047,740 字节的 SHA-256。删除收据的 734 个路径均已不存在，合计清出 447,027,991 逻辑字节。规划侧用新进程完整解码了本批 6 张和共享目录 16 张原图。原版 A 有一份仅用于取图的私有 Blender 快照，其路径与渲染请求相符，字节与已退出渲染进程的摘要相符。这份快照只计入取图成本。规划读取脚本最初对清理收据内的相对路径及这份渲染快照做了错误假设，已从同一批原件纠正。北京时间 13:29 复查 17 个登记端口均无监听，本批相关 Blender、服务和模型客户端进程匹配数为零。[原始清单](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/RAW_INVENTORY.json) · [清理收据](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/cleanup_079_receipts/CLEANUP_RESULT.json)
