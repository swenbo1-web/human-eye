# M6-039 离线双 Worker 独立复核

**未取得离线双核资格，保留原串行 032。** 固定实施提交 `1799ca02ffe553604db65f8ddc19ae59d5d4a5e4` 的父提交是 `1421828e8d2660119ed015ea40109700b8623dea`。20 个新增 Git 文件均为本批记录和脚本。独立重算了 87 份封存原件的 SHA-256，共 5,870,499 字节。复核使用既有记录，未另启动跟踪、Worker、Blender 或几何求解。[实施报告](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_independent_pair_dual_spawn_039/REPORT.md) · [封存索引](D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/sealed/RAW_EVIDENCE.json)

## 调度证据与性能状态

原 WPR 回执为拒绝访问 `0x80070005`，原生私有系统 ETW 启动和普通私有 ETW 会话内启用调度提供程序分别返回 `5`。普通会话原 ETL 解码只有两条元数据、零 `CSwitch`。解码所报零丢失仅覆盖元数据。前后会话清单的原字节一致，两个自有会话的最终原生查询均为 `4201`。6 个物理核心与 12 个逻辑处理器的拓扑有效。没有 PID/TID/任务的上下文切换区间，无法计算异物理核心重叠和判断可重复净收益。D48 初筛、补筛、正式三组、短装配负对照、跨资产性能与 20%／512 MiB 正式门均未运行。[调度原件](D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/trace/TRACE_GATE.json)

## 冻结与精确结果

D48 的 47 个调用、分配和第二资产不合格的决定早于首个 S2 控制。独立以原 038 耗时按冻结规则重排，再恢复各自的原调用顺序，得到 24／23 个任务、预计 2.030659／1.9959212 秒的两路历史内核负载。同序绑定 47 个原 038 未命中、精确结果哈希与每项原工作计数。重新以有理数验证 94 个原生面见证归属及每对精确平方，重算 47 个精确分组。唯一最近 `Peer_000` 的规范原生行 `[14,36]` 与已有独立真值对应。其余 46 对的规范行来自原搜索记录并核对归属，复核未枚举全部候选面来重新证明规范最小。完整 47 项来自无计时原核旁观和归并，S2 只验证冻结两路的首项。已有 038 短装配历史完整 A 为 255.834 ms，单 Worker 就绪 417.7265 ms，无第二重载资格。[冻结输入](D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/freeze/INPUTS.json) · [完整归并](D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/review/FULL_MERGE_FROM_OBSERVED_A.json)

## 双 Worker 控制

从八个有效小型控制逐项重算清理耗时。正常 47 ms，核异常和输入错绑各 156 ms，来源错绑 125 ms，管道载荷损坏 141 ms，另一项失败后的迟到 437 ms，父端取消 4.906 s。取消从较早监督器信号计，距 5 秒上限余 94 ms。真实绝对期限控制的硬终止和回收落在 `t0+30 s` 的同一单调时钟记录刻度，刻度内的回收耗时不可分辨。每例仅派发两项，原绝对期限一致，所属 Job 全部清零。正常两项哈希一致且只做诊断归并。失败批次无成功发布、缓存写入或重试；工作记录保留。进程硬终止控制由 Job 回执确认，未获得正常管道停止应答。最早尝试中监督脚本误读归并时间的失败原件仍存。[控制结果](D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/controls/recovery_01/RESULT.json)

本轮结案并暂停。038 的产品顺序准入结论继续有效，未启动下一轮、移交、推送或部署。
