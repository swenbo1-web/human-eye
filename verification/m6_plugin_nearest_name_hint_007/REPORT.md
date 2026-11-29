# 007 物体名称误填 ID 的纠正提示

**普通插件验收通过，候选待独立复核。** 传入的 focal_id 恰好是当前唯一显示名称时，错误回包增加一条可直接提交的按名请求。原错误码、执行状态和“不自动重试”标记保留。正式桌面仍运行 9.7.2+k049ne002mm006，本批没有变更桌面安装或 Hook 信任。

## 提示如何工作

Blender 使用失败点已经取得的对象和 ID。它先保留重复 ID、候选不足和合法 ID 的原判定。有效 ID 查找失败后，才在当前查询对象内确认是否有唯一的逐字名称。固定 TCP 和独立子进程在原错误封装里传回这个名字。普通 MCP 将它与原工具和原焦点值核对，再给出两个可执行参数。

- `correction.same_session` 仍使用 `human_eye_scene_observe`，只把错误的顶层 `focal_id` 换成 `query.objects` 的名称选择器。原 `session_id`、`task_context`、`task_instruction` 和展示参数可随原请求保留。
- `correction.default_session` 使用 `human_eye_surface_nearest`，参数是 `{"target":{"name":"Jin_421"}}`。该入口使用服务默认会话。

名称经 JSON 序列化，包括引号、反斜线和 Unicode。原成功路径和六项工具定义保持。插件在错误返回时不读目录、不改目标、不运行几何求解和不重新提交。[产品补丁](candidate/NEAREST_NAME_HINT.patch)

## X1 两臂实测

A 用正式 006 的实际启动器和安装源，B 用隔离候选 9.7.2+k049ne002mm006hint007。两臂各起一套独占 Blender 和普通生产 stdio，使用 X1 同字节副本。六条业务读取依次是原误填、纠正、短入口、合法 ID、缺失 ID、缺失名称。两臂共 12/12 符合预期，桌面工具目录均为同样六项。[现场总回执](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/runtime/formal_001/RESULT.json)

原请求在 A 精确复现 `BlenderHostError: acquisition_object_coverage`。B 的同一错误只增加 `correction`。客户端把 B 回包里的 `correction.same_session` 直接作为下一次请求的参数。在原会话 `m6-006-activation-desktop` 中一次成功，最近对象是 **Palu_276**，距离 **0.0224609375 m**，无并列。五个候选得到 1 实测、4 严格排除、0 未决，和合法 ID、默认会话短入口及独立几何答案一致。错误请求是 1 次真实宿主采集、0 次精算；随后纠正是 1 次采集、1 次精算。中间业务或目录调用为 0。组合过程没有生成动作状态。

| 项目 | A 正式 006 | B 隔离 007 |
|---|---:|---:|
| 原错误的请求／回包字节 | 228／818 | 228／1,372 |
| 纠正的请求／回包字节 | 238／2,160 | 238／2,160 |
| 原错误完整应答 | 56.812 ms | 73.611 ms |
| 下一条按名查询完整应答 | 54.577 ms | 60.333 ms |
| 六次业务应答合计 | 272.202 ms | 318.189 ms |
| 含独占启动、核验、收尾的完整墙钟 | 5.409 s | 4.421 s |

每臂 Blender 收到 6 次业务和 4 次标记的 QA 命令。原生几何前后一致。两臂服务包装器、实际解释器和 Blender 均以退出码 0 回收，读线程结束，临时端口释放。这些时间用于实测记录；本批不作性能比较。[A 原件](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/runtime/formal_001/A/RESULT.json) · [B 原件](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/runtime/formal_001/B/RESULT.json)

## 其他入口与边界

- 同一候选安装经固定 Blender 5.2 独立子进程，以实际原请求和回包参数完成两次读取，每次只发 1 次子进程请求。源摘要和原生固定 host 摘要均对应，子进程以 0 退出，原文件副本不变。[子进程原件](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/worker/actual_001/RESULT.json)
- 定向检查每臂 12/12，包括原上下文、特殊字符、同值的合法 ID 优先、名字歧义、重复 ID、候选不足、无匹配、场景切换、扫描错误和异常封装。生产 stdio 编码的 22 份原错误保留原字段，候选仅对 3 份确认样本增加提示。3 份合法应答的业务字段一致。[定向原件](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/audit/attempt_001/REQUALIFIED.json)
- 相关既有回归每臂 17/19。两项原 006 旧失败为预期五项工具和读取只读路径未创建的状态文件。首次比较把错误日志中的随机临时目录误作差异，已用同一 A/B 原件核对，无重跑。生成补丁前首次文本定位锚点失败，任何补丁和运行均尚未生成。[首次对照](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/audit/attempt_001/RESULT.json)

## 身份与交付

原 006 源 SHA-256 为 `3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d`。候选 007 源 SHA-256 为 `c53214055ad1b9476a26eb6dd9e10aa562b62ecce2b87f64349fea9ac6bed03f`，隔离 wheel SHA-256 为 `1f936d8b840b917a980cf4c24d842919a55194432aeed64f85827c329773b7f7`。以 006 wheel 和补丁复现的 145 项源中仅 4 项变化，依赖复用 006，含确定性再构建与安装身份验证共 8.127 s。[安装清单](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/candidate/PINS.json)

新增模型会话、训练、付费调用、正式切换和推送均为零。[复现命令](README.md) · [完整原件索引](EVIDENCE.json)
