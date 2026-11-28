# 最近对象整题补测为什么停在第一问

A 是已安装的正式 R3 049 的隔离副本，B 是同一版本加入提前排除的研究副本。本批恢复了模型发出场景工具请求的能力。A 的真实预检发出了三次请求，进入 Blender 的有零次。B 的预检与八个正式会话均未启动。现在能确认首次几何查询在 G508、D48 分别快 81.76%、73.70%，模型答完整道题能省多少时间仍然未知。[上轮几何复核](M6_R3_NEAREST_ANSWER_002_REVIEW.md)

## 已定位的两处问题

1. **实验启动器列出了工具，却漏传逐项许可。** 两个独立连接都返回相同的三项只读工具。模型在同一回合两次请求插件观察、一次请求原生场景信息；应用服务器记录三次实际调用错误，都是需要审批而当前策略无法询问。三次结果为空，工具执行用时均为零。两条中继连接只收到初始化和查询工具清单。运行时配置里的 `enabled_tools` 有三个名字，对应的 `tools.<名称>.approval_mode` 没有填写。[原始拒绝事件](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/runtime/preflight_001/APPROVAL_BLOCKER.json)
2. **第一份观察请求还有一个参数位置错误。** 模型已经把对象名放进 `query.objects`，又多放了工具不接受的 `query.focal_id`。从实际返回给模型的参数定义可以直接查到，多余字段在这一层不被接受。三次请求均在转发前被审批拦下，实验没有观察到这个参数引起的运行时结果。后续把“取得调用许可”“参数有效”“答对并有量测依据”分开计数。[独立复算](../verification/m6_r3_nearest_answer_002_r1_review/RESULTS.json)

项目以前在固定 Git 对象 `86c926475496ccdd33b4afa9eb9e803427eda1d5` 的 `verification/native_plugin_complex_004/consumer_transport.py` 和 `verification/plugin_version_llm_ab_001/run_consumers.py` 使用了按精确工具名登记许可的隔离启动方式。历史工具组合各不相同。官方文档也分别定义可见工具列表与每个工具的授权配置。我用本批同一 Codex 0.152.1 二进制在禁用的测试服务配置上验证了字段解析：合法值退出 0，错误枚举在精确字段处被拒绝。这项检查未运行服务或模型。[Codex MCP 配置](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

## 独立核验与成本

我核对了实施提交 `0cb4c32bcaf6d841232c1d839ed04424b77b2976` 的 12 个 Git 文件和全部 274 件原件，重新从六张原生三角面的坐标计算唯一最近对象，核实答案没有出现在提示中。从应用服务器原始事件、两个中继的业务收发和进程退出记录，复核了三次审批拒绝、零次转发和预检收口。使用原始时钟与提供方用量事件重算成本。[复算程序](../verification/m6_r3_nearest_answer_002_r1_review/recompute.py) · [实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_r3_nearest_answer_002_r1/REPORT.md)

| 已实际运行 | 会话 / 回合 | 提问至最终回复的活跃等待 | 含启动和回收 | 输入 / 输出 token |
|---|---:|---:|---:|---:|
| R1 的 A 预检 | 1 / 1 | 46.760 秒 | 60.988 秒 | 55,340 / 954 |
| 原 002 与 R1 累计 | 9 / 11 | 238.410 秒 | 303.807 秒 | 249,471 / 5,377 |

这些会话均未取得场景量测。逐请求金额不可见。原有只读研究授权可在隔离启动配置中按名登记。安排一次有上限的恢复，在两臂各自拿到真实距离后，再比较完整用户任务。[恢复与停止条件](M6_R3_NEAREST_ANSWER_002_R2_TASK.md)
