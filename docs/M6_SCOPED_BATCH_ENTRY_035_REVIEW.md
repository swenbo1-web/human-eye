# M6 035 · 普通宿主复核与双区性能收口

**坏回执隔离修复通过。普通 BlenderMCP 下的双区批量未达到性能门，保留原单区 A，关闭 B 的接入。** 固定交付 `d3d7f58cd78404979dcb60e4d09996ab3d5a89e9`。独立核对 22 个提交文件和 1,438 份封存原件，共 139,188,045 字节。核查使用原件与代码，未另开 Blender。[实施报告](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_scoped_batch_entry_035/REPORT.md)

## 回执契约和精确结果

- 修正只包裹双区 `_request` 成功返回后的内容校验。实际 stdio/TCP 上，两类坏内体均由旧 `_fail` 使连接器失效和清除所保留的旧单区捕获。同实例下一次单区／双区请求均在发往 TCP 前停止，MCP ping 正常，新连接器正例恢复。有效路径、换盒驻留、发出前拒绝均通过。实际在途取消通知三臂都静默，原等候请求仍完成，说明仍是旧串行协议。连接器验证超期单列为沿用旧错误处理，后置精确边界未单独注入。[固定修复](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_scoped_batch_entry_035/repair.patch) · [协议原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_scoped_batch_entry_035/private/controls/GATE.json)
- 正常安装的 Blender 5.2 add-on 原字节跑在隔离 GUI、私有端口。普通主测 12 槽 18/18 个实际工具回执，包括 24 份区域结果。加预飞和同代重读共 27 份。高／低保持 262／174 面、0.14501953294680436／0.40625000327621974 m、规范面 `[49114,0]`／`[46767,0]`。同代重读两臂均零 `to_mesh`。主门失败后，±Y 的 5,244 对有理数真值保留，两个真实工具留出格未运行。[原始主测](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_scoped_batch_entry_035/private/runs/measure_01/RESULTS.json) · [留出真值](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_scoped_batch_entry_035/private/holdout/RESULTS.json)

## 同入口收益

| 六轮观测 | A / B 耗时中位 | B 逐轮配对中位 | B 更快 |
| --- | ---: | ---: | ---: |
| 完整双区回执 | 496.115 / 509.940 ms | 慢 16.97% | 2/6 |
| 首区可用 | 420.572 / 509.940 ms | 慢 41.74% | 1/6 |
| 从资产还原启动到回执 | 3.847 / 4.051 s | 慢 0.47% | 3/6 |
| 到正常关闭 | 5.169 / 6.246 s | 慢 23.03% | 3/6 |

A 第二次已经零整网格展开。B 的宿主交换确为 `2→1`，普通宿主调用合计中位约 `424.44→426.11 ms`。A 第二条实际工具 RTT 中位约 75.73 ms，034 中经过逐调用测试保护的对应时间约 359.46 ms。两批采集条件不同，普通入口差额由本轮固定配对判断。B 四个慢轮伴随网格扩展时段变长，无法把该波动归因于批量机制本身。首区合并交付的代价在本轮清楚可见。热重读也仅有一次配对，A/B 为 108.36／134.96 ms。034 的原生 C 保留为固定 Cube 能力控制，本轮未做原生配对、模型或正式环境切换。[机器结果](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_scoped_batch_entry_035/RESULTS.json)

本批修复和证据留存，继续使用 A。033 在线阈值方案与 034／035 双区批量到此收口，032 BVH 为已冻结的独立发布候选。多障碍直达仍保留 025 的现有精确能力，下一次研究需有独立任务明确要求整段直达，且可复核首阻挡与替代路径。[033 复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_SCAN_LOWER_BOUND_033_REVIEW.md) · [032 复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M3_BVH_WORK_CREDIT_032_REVIEW.md) · [025 复核](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_ACTION_DOMAIN_ASSEMBLY_025_REVIEW.md)
