# M6-038 Windows spawn 离线独立复核

**收口为 `no_go_semantics`，保留原串行 032。** 固定实施提交 `1421828e8d2660119ed015ea40109700b8623dea` 仅增加 038 实验记录。两个独立离线负载均具备实际精算未命中。按已冻结的期限、失败和缓存合同，可证并行准入窗口最大为一对，双、四 Worker 均未派发求解。[实施报告](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_nearest_windows_spawn_038/REPORT.md)

## 独立核查和成本

复核父提交、24 个 Git 文件、217 份原件及其摘要，共 6,852,671 B。直接从 A/S1 原始回执逐对比较完全相同的绑定和公开几何，同样的有理排行键、原内核计数、LRU 顺序、保留字节和逐出事件。排除路由记录所用 trace 和诊断耗时。S1 的派发、开工、完成、接受各 104，主样本丢弃为零。三条重算请求各自回收一个 Worker，两条自然暖查零逐对访问、零启动。离线主样本是每状态一次配对，下面用原始时间重新计算。[封存索引](D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/sealed/RAW_EVIDENCE.json)

| 离线请求 | 原精算未命中 | 原串行 | 单 Worker | 业务差 |
| --- | ---: | ---: | ---: | ---: |
| D48 冷首 | 47 | 4069.503 ms | 4329.188 ms | 慢 6.38% |
| D48 已保存编辑态 | 47 | 4132.818 ms | 4323.168 ms | 慢 4.61% |
| 独立装配冷首 | 10 | 255.834 ms | 677.713 ms | 慢 164.90% |

D48 冷端的 47 对原计数与 036 的普通回执对应。D48 编辑副本已保存并独立重开，离线读代变化使 47 个缓存键变更。24 件装配的原姿态完整原生归档由原采集规则重建全局请求，候选 23 个，独立核证 10 个精确值和 13 个严格排除，暖查由上层缓存直接返回。装配的历史真实宿主记录为阈值扫描，不作全局入口实测引用。[装配冻结](D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/archive/ASSEMBLY_FROZEN.json) · [装配真值](D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/archive/ASSEMBLY_TRUTH.json)

重算槽的 Worker 启动至就绪约 416–423 ms，耗时包含导入。D48 完整槽从启动至回收为 9.051→9.537 s，装配为 1.040→1.485 s。同时采样的全组工作集增量分别为 52.000、58.629 MiB，均低于 512 MiB。CPU 按现有系统计数的采集边界记录，实际服务进程尾端到退出的完整 CPU、瞬时内存峰值及物理核心调度未测。单对时间推算只说明负载形状，双、四 Worker 没有实际业务耗时可供比较。[逐项账本](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_nearest_windows_spawn_038/RESULTS.json)

## 为什么保留串行

原缓存的条目和字节逐出可令晚一点的候选从命中变为未命中。独立原始反例还显示，即使 P/Q 的初始键互异且均缺失，P 写回后到期、Q 前置到期或 P 异常都会让 Q 从未进入原串行求解。按序接收无法撤回提前开工。原阈值扫描的六个预算、`unknown/deferred` 和续查控制保持串行、零 Worker。[准入原件](D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/admission/ADMISSION_FINAL_GATE.json)

三种故障通过原 MCP stdio 处理器的内存流和真实 Windows Worker Pipe 注入。每例两对派发、首对保留、次对丢弃，后续零派发且无自动重算，原终态为两个 `error` 和一个 `expired`。迟到结果在清理时才收到且未写入。IPC 和进程均回收。控制覆盖所测故障，不构成任意半帧、挂死或真实客户端取消的保证。首主槽的 CPU API 问题及首故障评分误读均保留在原件。复核仅检查原件和重算账本，未启动新 Worker 或 Blender。[故障原件索引](D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/entry_faults/initial/RESULT.json)

本轮到此暂停。还未开展普通 Blender 原型、真实宿主编辑失效计时、正式六轮、移交、推送或部署。
