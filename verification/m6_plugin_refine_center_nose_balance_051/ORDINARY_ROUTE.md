# 051 普通入口实测

## 原工具能提供的控制

已核实 050 真正普通工具目录、真实试笔计划和同会话原生读回。一次原生可见区计划只接受一个档位。轻微档的中心多凹 0.559 毫米，超过本次中心目标约 0.252 毫米。轻档达到中心目标，鼻侧凸起却比轻微档高 0.116 毫米。两项分别与事前 0.008 毫米容差核对。没有启动新的 Blender 来重复这些已验证读数。[原工具核对](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051/intake/BASELINE.json)

## 首次运行及旧反例

首次候选启动成功，但试验驱动沿用上批会话默认值，导致左眼保护消息在业务执行前被拒绝。收尾核实该场没有绑定、试笔或保存。修正驱动的会话归属后，以同一候选进入新隔离目录。[保留的首次启动记录](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051/ordinary/candidate_001/RESULT.json)

实际普通入口重新产生轻微和轻档，两个档位均与先前存档逐点吻合。撤回轻档后，轻微档坐标、键、法线和活动稿身份逐值恢复。使用本会话这两份真实引用请求联合计划，原候选返回 `local_refine_center_nose_balance_solver_outside_support`。这个拒绝发生在第三笔前。事后原生读回仍是轻微稿，累计试笔两次。联合计划实际耗时 2.462 秒，回包 840 字节。整个隔离窗口 30.323 秒。该场没有新候选的看稿或保存，3D 数值和过渡门没有运行到新稿阶段。[首次正常业务与拒绝](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051/ordinary/candidate_002/RESULT.json)

在另外一个私有副本实际安装原窄前景薄片，重新用 Blender 原生射线核实它遮住原见证中点，注册中心仍先命中原皮肤。候选安装上的普通可见区计划返回独立前景阻断。测前测后全部原生状态一致，零试笔、零保存。该次请求 739.7 ms，回包 1,585 字节，完整窗口 10.064 秒。[真实前景对照](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051/ordinary/foreground_001/RESULT.json)

## 唯一实际联合试笔

首次正常业务的拒绝发生于求解器收到一个在浮点网格上实质不动的名义位移，精确值约 0.000000198 毫米。工程恢复只把经真实轻档证实不动的点归零，并再次核对 57 个既有点的轻档预测逐点相同。保留原求解器、误差和保护门。[精度归因](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051/audit/EXACT_SUPPORT_RECOVERY.json)

恢复版 `b1083ba0dc5876e1e1cbe060299cc874b8fbb8ef` 的联合计划通过预测，随后实际暂写形态键。插件确认实际坐标与预测逐值一致、作用范围为 57 点及 132 张面。写后可见性复核发现剩余工作额度不足以再覆盖 132 × 51,048 个原生面组合，回报 `occlusion_broad_phase_work_limit`。该端点未进行枚举，上限保持 30,000,000。结果保留为未知。普通入口自动恢复轻微稿，独立原生读回证实活动稿、全部坐标、形态键、法线和试前逐值相同。该次联合试笔实际计入第三次。没有产生可供提交的联合稿。

| 恢复版实际阶段 | 请求 ms | 回包字节 |
| --- | ---: | ---: |
| 修前双眼读取 | 723.0 | 6,858 |
| 轻微档试笔 | 6,398.7 | 16,099 |
| 轻微档双眼读取 | 1,097.7 | 7,088 |
| 轻档试笔 | 1,130.7 | 16,587 |
| 轻档双眼读取 | 1,492.8 | 7,217 |
| 撤回轻档 | 244.0 | 992 |
| 联合计划 | 4,003.4 | 10,241 |
| 实际联合试笔及回滚 | 422.1 | 3,263 |

整个恢复版窗口 34.893 秒。第一笔继承的修前视觉流程写了一份私有渲染快照（416.6 ms），后台渲染 4.334 秒。已确认后台渲染、stdio 和私有 Blender 正常回收，输入与工作副本文件摘要保持。联合稿的实际双眼复核、高清看稿、联合工程评分、另存和独立重开均未运行。此处的通过仅指预测及回滚核实，覆盖和外观保持未知。[真实联合计划](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051/ordinary/candidate_003/BALANCE_PLAN.json) · [真实回滚回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051/ordinary/candidate_003/BALANCED_PREVIEW.json) · [完整原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051/ordinary/candidate_003/RESULT.json)
