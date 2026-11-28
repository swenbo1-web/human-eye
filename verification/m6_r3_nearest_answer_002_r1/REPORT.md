# M6-R3-NEAREST-ANSWER-002-R1

**补测在 A 臂真实预检止步，正式默认继续使用 049。** 模型已发起三次场景工具调用。应用服务器因现有审批策略为 never 拒绝全部调用，中继收到零次业务请求。B 臂和正式八格均未运行，整题等待收益仍未取得有效对照。

## 范围

补测沿用 002 的两套隔离安装、Codex 0.152.1 和既有 Pro 登录，固定 gpt-5.6-sol、medium、12 次工具与会话 600 秒。隔离子进程恢复 code_mode_host 为真，code_mode、shell 和 Hook 仍关闭，保持原只读沙箱和三个工具。A 为正式 049 同源隔离安装，B 为原严格排除研究安装。正式桌面和发布配置保持原状。原 48 份普通工具回执及 232 份排除依据沿用先前独立验收。 [固定范围和原件摘要](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/SCOPE.json) · [原 002 报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_r3_nearest_answer_002/REPORT.md)

真实子进程的零推理预检确认两臂运行时身份、相同三项工具、code_mode_host 为真、code_mode 与 shell 为假，且有效沙箱和批准策略同 002。第一次校验把两条发现阶段连接误判为失败，收据保留。第二次逐条确认两条连接都绑定预期运行时、同一个隔离工具范围。这两次均无模型回合。能列出工具只是启动检查，以下以真实中继和 Blender 量测为资格依据。 [配置核验](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/runtime/qualification_002/RESULT.json)

## 真实回合预检

独立小场景包括六片具有相同投影的可见原生三角形。另一个 Blender 进程从已保存场景重新读取。使用确切平面间隙验证唯一最近对象及请求的毫米精度。模型提示只给目标 Anchor_371，胜者及距离留在驱动端。 [源及独立回读](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/fixture/FREEZE.json) · [独立精算复核](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/FIXTURE_CHECK.json)

A 臂启动一份实际 Pro 会话，成功返回一份最终答复。其线程和回合 ID 与应用服务器三条 item/completed 原始事件一致。两次调用 human_eye_scene_observe，一次调用 get_scene_info。三个结果均为 failed、result 为空、工具执行 0 ms，错误原文均为 MCP tool call requires approval, but approval policy is never。模型最终答复也说明未取得量测。两条实际工作连接都没有 tools/call，请求未到达场景工具或 Blender。 [实际网关原始事件](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/runtime/preflight_001/p01/app_protocol/RX.jsonl) · [独立停机判定](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/R1_GATE.json)

执行器保留了这一已提交回合的最终答复，并以缺少可绑定量测阻断后续格。离线把其停止原因复核为同回合的审批网关错误。场景副本的保存源和原生几何保持一致。隔离应用 Job 正常清空，Blender 正常退出并释放端口。 [审批阻塞及实际回收](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/runtime/preflight_001/APPROVAL_BLOCKER.json)

## 四对正式题

双臂真实读回门未过。B 预检 0/1，正式 0/8，原 AB／BA／BA／AB 分配、题目原字节和私有评分指纹保持冻结。第四对的追问、同服务跨回合以及缓存都没有 R1 实测。正式题没有评分数据。 [封存分母及未运行格](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/runtime/preflight_001/SEALED_ANSWERS.json)

## 时间、用量及处置

A 从创建隔离槽到模型就绪 13.174 秒，提问至第一份最终答复 46.760 秒，最终答复到完整回收 1.054 秒。完整控制器槽 60.988 秒，含就绪到提交的间隔。模型答复耗时没有场景精算或中继等待。原 002 的普通 Blender 冷查降幅保留为独立的工具层实测，G508 81.76%、D48 73.70%、B02 1.70%。

| 阶段 | Pro 会话／回合 | 活跃等待（秒） | 原始答复窗口含间隔（秒） | 完整槽（秒） |
|---|---:|---:|---:|---:|
| 原 002 失败样本 | 8 / 10 | 191.651 | 192.765 | 242.819 |
| R1 真实预检 | 1 / 1 | 46.760 | 46.760 | 60.988 |
| R1 正式题 | 0 / 0 | 未运行 | 未运行 | 未运行 |
| 两批已发生合计 | 9 / 11 | 238.410 | 239.525 | 303.807 |

| 阶段 | 输入 | 其中缓存输入 | 输出 | 其中推理输出 |
|---|---:|---:|---:|---:|
| 原 002 | 194,131 | 149,760 | 4,423 | 2,696 |
| R1 真实预检 | 55,340 | 51,712 | 954 | 505 |
| 两批合计 | 249,471 | 201,472 | 5,377 | 3,201 |

上述用量来自会话的提供方记录，输入与输出合计 254,848 token。会话走现有 Pro，未收到逐请求金额。 [独立时间与用量复算](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/audit/FINAL_RECOMPUTE.json)

R1 确认恢复宿主开关后，模型能发起应用级工具调用。现有审批条件仍在转发前拒绝调用。整题收益为未测，保留 049。

[补测索引](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_r3_nearest_answer_002_r1/EVIDENCE.json) · [本机原件全清单](D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/RAW_INVENTORY.json)

