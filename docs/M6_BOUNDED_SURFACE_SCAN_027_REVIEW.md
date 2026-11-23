# M6-027 全场精确扫描独立复核

**离线资格通过，B 进入隔离现场对照。** 固定实施提交 `ff4b928fc36b3f999977e64be2871fc73e7e3d6f`。在 24 件封存场景的同一 BASE／REPEAT／EDIT 顺序中，B 的完整离线序列配对中位快 **17.11%**，六轮全胜。原正式版本保留。 [实施报告](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bounded_surface_scan_027/REPORT.md)

| 口径 | A 中位 | B 中位 | 配对中位 | B 更快 |
|---|---:|---:|---:|---:|
| 完整序列 | 2,385.35 ms | 1,978.44 ms | 快 17.11% | 6/6 |
| 冷 BASE | 2,271.00 ms | 1,890.61 ms | 快 16.75% | 6/6 |
| 重复读取 | 6.902 ms | 6.957 ms | 慢 2.03% | 2/6 |
| 编辑后 EDIT | 106.988 ms | 80.407 ms | 快 25.24% | 6/6 |

重复读取第 3 轮 `6.9115→8.1457 ms`，慢 **1.2342 ms／17.86%**。两臂该请求均命中完整结果缓存，零新内核。回放 `host.capture` 区间差约 0.801 ms，现有证据不足以确定抖动根因，已经纳入现场回归。其余五轮没有超过 5% 退化。整体收益集中在进入几何内核的冷读和编辑后重算。BASE 窄相 `10,673→7,509`，其中 41 个未命中对 `3,472→848`，命中对亦少 540 次，因为找到第一个真实见证前即可用阈值排除远对。 [原始计时](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bounded_surface_scan_027/private/runs/measure_01/RESULTS.json)

- 字节重核 12 份 Git 文件与 782 项原件，逐业务时钟复算六轮，保留失败原件。真实宿主线包在正式 stdio 中复用原解码和 reducer，`_request` 边界由回放提供。场景读入、产品计算与公示均已测，真实 Blender 采集、传输和关闭的性能待测。 [原件索引](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bounded_surface_scan_027/EVIDENCE.json)
- 复核严格大于才剪枝、等号命中必须有真正的原生见证、首次命中后仍按原规范面求最小值。12 份 brief/full 公示核对各 276 对，命中 `71／71／72`，未知和延期为零。full 的距离和点对逐位相等。负证书受已验证的同几何依赖和阈值绑定，升高阈值需重算，普通测距不会以负证明代替。边界、原期限、低调度和交付上限控制通过。取消为合作式注入，且已知的几何工作限额边缘仍可能改变未知分布。 [正确性与控制](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_bounded_surface_scan_027/private/oracle/GATE.json)

结论限一个现场源的真实归档回放。继续查同版本在独占 Blender 后台的实际宿主与完整生命周期成本。真实连接、编辑、重复读取或退出有回归时，按已冻结门槛收口。 [现场方案](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_BOUNDED_SURFACE_SCAN_LIVE_028_TASK.md)
