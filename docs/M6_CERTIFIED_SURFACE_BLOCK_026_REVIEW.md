# M6-026 分块代理独立复核

**保留精确早停 A。代表面 R 和覆盖代理 P 结束本轮性能资格。** 固定提交 `fe73e30cffb4c9bfac1e1d06698734a488ca5f9b` 仅新增 11 项验证文件。Yanyite 的 64 个固定虚拟平移中，三路均为 37 格低于阈值、27 格通过、0 格未知。主负载验证的是同一真实网格的无符号表面阈值判定。[实施报告](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_certified_surface_block_026/REPORT.md)

| 冷进程起至第 N 个完整离线答案 | 精确早停 A | 代表种子 R | 种子＋覆盖证书 P | P 对 A 配对中位 |
|---|---:|---:|---:|---:|
| 1 | 1.940 s | 1.961 s | 1.990 s | 慢 3.33% |
| 8 | 2.107 s | 2.199 s | 2.265 s | 慢 8.31% |
| 32 | 2.886 s | 3.006 s | 3.114 s | 慢 8.19% |
| 64 | 3.851 s | 4.093 s | 4.234 s | 慢 10.45% |

P 对 A 和 R 在 64 格均 **0/6** 轮更快。R/P 各做 **8,776** 次代表面精算及 **134** 次叶精算。A 在叶层先用三角 AABB 和平面界，做 **193** 次叶精算。种子提前发现了部分低于阈值的见证，少访问 159,100 个节点对，但增加的代表计算超过了省下的叶成本。P 相对 R 省下的 12 次叶访问原本全会被三角 AABB 排除，实际精算减量为零。代表判断的内部成本也不同，R 带阈值，P 求完整代表距离以验覆盖证书。斜长薄面合成正例 `1,024→1` 仅证明机制可用。[原始配对与分段](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_certified_surface_block_026/RESULTS.json)

- 核对固定提交字节与 155 个关联原件的 SHA 和长度。主复核从原始发布时钟重算 18 个工进程的四档前缀和 1,152 条答复，未重跑性能。第一次复核脚本把进程 `completed` 标志误当作答复数，校正后全量复算一致。原始流程及结果不受影响。[原件索引](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_certified_surface_block_026/EVIDENCE.json)
- 按冻结世界点和有序面重核 21 批、1,344 个实际答复中的 777 条严格低于原生见证。重核实际构建的 216 份离线证书和 46 次块对排除，确认同格中无重复覆盖和实际 31,174 个笛卡尔对义务。义务数表达证明覆盖范围。另重跑六个独立真值锚点和两份 M4 原选区穷举，均与冻结回执一致。主矩阵其余格以同版精确 A 为参考，证书只验证实际用到的块。[正确性原件](C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_certified_surface_block_026/private/QUALITY_GATE.json)
- 三批均按实际工作负载判定去留。024 排序有开发例收益，留出不足，保留原版。025 单装配最优直达和磁盘回读过门，保留全量研究。026 证明正确，完整时间较慢，保留简单精确路线。现场宿主时间、MCP 提速与产品全网格准入尚无本批验证。[024 复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_BVH_ENTRY_QUALIFICATION_024_REVIEW.md) · [025 复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_ACTION_DOMAIN_ASSEMBLY_025_REVIEW.md)

下一项选实际全场扫描的阈值。该产品当前为候选对先算完整最短距，再判断是否入表。历史冷扫描 112 个保留对中，41 个未命中，占这次扫描原工作单位的 36.8%。尝试在搜索起点就用阈值排除超阈值对，命中对照常保留精确最近距和规范点对。36.8% 是工作来源占比，具体可省成本等待固定离线回放。[下一批方案](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_BOUNDED_SURFACE_SCAN_027_TASK.md)
