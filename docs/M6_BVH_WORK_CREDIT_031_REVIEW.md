# M6 031 · BVH 优化独立复核及移交

**G 达到 M3 隔离发布候选验收条件。** 固定实施提交 `4dd499edec4fceceadd13d4fe3ecfef144008bb5`。当前以此冻结算法，下一步核对受控安装入口和跨查询集成。正式版本仍用原路径 A。[031 实施报告](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_work_credit_031/REPORT.md)

## 准确性和原预算

- 复核了运行补丁、16 个提交文件和 3,954 份原件，原件共 197,220,141 字节。三个 wheel 各 150 条 `RECORD` 和 145 份安装载荷通过，实际精确内核与安装来源逐字节相符。G 的内核 SHA-256 为 `df3b00d1facd0048b101b189fbd811009eb99fd23d74dcffd2246dbb15dd9c89`。[原件清单](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_work_credit_031/private/RAW_EVIDENCE.json)
- 原上限两个 F 预算反例中，G 恢复 A 的同一精确答案和规范行 `[0,0]`／`[0,1]`。G 分别花 1,174,466 和 1,162,084 工作单位，均少于 A。`129×129` 的原窄相超限保留同原因未知。031 原件另含 13,922 个逻辑前缀、原生见证发布、共用预算的空间关系、独立闭壳回退、原截止和协作取消，归档精确比较 26/26 通过。[数值原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_work_credit_031/private/NUMERICAL_GATE.json)
- 工作量证明成立于 A 原先可答的共同逻辑前缀。未缩放堆键和被复用的出堆盒界精确相同。严格投影排除不会改变最佳见证或等距规范行，因此只能少运行原窄相。每次可选投影预留最大费用，只动用已经节省的原工作，实际费用全部照计。共同前缀至距离发布及后续共用预算时，确定性工作和精算次数均不增加。实际墙钟期限、取消时机及系统调度仍按原入口单独核查。
- 新留出 `N02→N05` 的 44×44 独立枚举确认规范行 `[22,5]`。历史参考展示值曾先将精确平方转为浮点再开方，少 1 ULP。原历史真实产品回应和本轮 A/G 的正确舍入值都是 `0x1.9189180fcacd5p-2`。这项差异保留在原件中。现场普通回执核对了点对、方向和距离，源面由归档精确见证与实际捕获字节绑定。[新留出真值](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_work_credit_031/private/archive_check/RESULT.json)

## 整条入口效率

独立从 84 条暖量测、5 条缓存控制和 9 条冷测重算。以下为 G 相对匹配 A 的逐轮变化中位。复核未再启动 Blender。

| 负载 | A→G 暖请求中位 | 配对变化 |
| --- | ---: | ---: |
| 独立装配重例 | 159.49 → 102.01 ms | 缩短 36.36%，6/6 更快 |
| Peer | 1,841.00 → 528.86 ms | 缩短 71.26%，6/6 更快 |
| 两个旧轻例 | 30.32 → 28.44 ms，21.38 → 21.54 ms | 缩短 1.96%／1.26% |
| 新旋转留出 | 130.03 → 130.94 ms | 增加 1.38%，最慢单轮增加 15.30% |

独立装配冷首回执和含关闭的完整生命周期分别缩短 4.20%／3.75%。独立装配暖请求 G 比 F 慢 36.87%，六轮均慢，精算 90→375。Peer 的 G 比 F 快 1.12%。旋转例最慢一轮总耗时增加 19.86 ms，其中宿主采集增加 20.86 ms，事实计算缩短 0.99 ms。接入选择 G 的依据是保住原预算内的可答范围，同时两组重例仍实际提速。保留实际速度差和所有慢轮。[暖测原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_work_credit_031/private/runs/warm_01/RESULTS.json) · [冷测原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bvh_work_credit_031/private/runs/cold_01/RESULTS.json)

原分母三臂各 192/193，失败项为同一个旧测试替身签名，独立兼容验证 3/3。031 已从隔离 wheel 通过实际生产入口函数运行，受控发行目录的正式 launcher 仍待下一轮贯通。真实客户端运行中取消未运行，正式安装或默认切换未运行。[M3 接入验收](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M3_BVH_WORK_CREDIT_032_TASK.md)
