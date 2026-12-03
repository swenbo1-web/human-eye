# 047 普通只读预飞

两个私有普通宿主均通过。A 的原 `measure` 能查看已登记区域，返回没有可信目标深度。B 无用户选择时返回 `undecided`、方向为空、事件为空。原轻微档与轻档均能只读查询，同一会话、物体实例、登记面 50570、区域、姿态和基准几何保持一致。B 的实际工具目录在此模式只开放登记、测量和方向读回。绑定只建立内存范围，活动稿为空，已用试笔次数为零。两个运行均关闭全部自有进程。[A 原来入口](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/stock_001/RESULT.json) · [B 无选择](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/no_choice_001/RESULT.json)

B 的普通工具请求不能把 `direction` 当作用户选择。故意放入工具信封的合成元数据不改变普通结果。原 044 s02 和 s05 两份成功提拉的原参数，各替换本次真实会话及范围引用后从普通端口发送一次，保留原提拉、力度、方向及旧方案引用。在只读演示内没有生成新方案的入口。生产服务因 `local_refine_direction_demo_read_only` 在原生写之前拒绝整个操作，旧方案不成为本次依据。再次查方向仍是未定。这两回包属于协议控制，实际变形次数为零。[明确方向原请求的拒绝](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/no_choice_001/DENY_044_S02.json) · [仅点力度原请求的拒绝](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/no_choice_001/DENY_044_S05.json)

两次运行使用已封存的私有风持副本。进入对象模式后冻结实测。绑定前、绑定后、普通请求期间与结束后的原生位置、拓扑、矩阵、姿态、形态键逐项核对。绑定前没有活动范围，绑定后原生键和稿件仍为空，并保留零试笔。两个输出目录均无交付文件。A 的普通业务请求为 2 个，从准备到关闭 13.392 秒。B 为 11 个，18.009 秒。两次 StdIO 都退出 0，读线程正常结束，Blender 都已回收，后续系统查看找不到这四个原进程。没有调用模型、取图渲染或正式安装。两份预飞原件里的用户交互数均为零，真实用户选择由准备好的独立通路继续核实。[可复现程序](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_user_direction_readback_047/run047.py)
