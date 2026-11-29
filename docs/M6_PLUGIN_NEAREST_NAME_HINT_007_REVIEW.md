# 007 独立复核 · 物体名称填进 ID 后怎样继续查询

**候选 007 通过工程复核，可以随下一次桌面更新发布。** 正式桌面使用 006。007 改善的是查询出错后的下一步。过去在 B02，模型把对象名称填进 ID 后，又读取了全场目录。现在，插件能从当前场景确认这个名称时，会在原错误里给出下一条可直接发送的查询。[B02 的历史调用](M6_PLUGIN_NEAREST_ENTRY_002_REVIEW.md) · [独立复核数据](../verification/m6_plugin_nearest_name_hint_007_review/RESULTS.json)

## 实际怎样恢复

我核对了同一份 X1 场景两版各六条普通 Blender 查询的原始收发记录。把 `Jin_421` 填进 ID 字段时，006 复现了正式桌面的原错误。007 返回可用于**原会话**的按名请求，保留任务和显示选项，同时给出了使用服务默认会话的简短写法。测试客户端将第一种请求原样作为下一条调用发出，得到 **Palu_276，22.4609375 毫米**，唯一最近。误填和纠正各采集一次场景，只有纠正后做了一次精确测距。中间读取目录零次。[真实错误回包](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/runtime/formal_001/B/service/004_display_name_as_id/RX.bin) · [紧接着的真实查询与结果](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/runtime/formal_001/B/RESULT.json)

我用 X1 六个物体的原生三角坐标另算了一次。最近表面距离为 23/1024 米，其余四个候选均可排除，和两版合法查询一致。这次特定错误的回包从 818 增至 1,372 字节，纠正后成功的回包两版均为 2,160 字节。本轮做的是工具验证，模型自然采纳率和用户整题节省秒数仍待实测。[现场总回执](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/runtime/formal_001/RESULT.json)

## 两次查询之间改了场景会怎样

我在两个实际安装版上另做三种场景变化对照。这里用项目的模拟场景对象驱动实际插件，和上面的真实 Blender 记录分别计数。007 直接使用第一次错误给出的参数，006 人工构造相同的合法参数。每种情况都保留原任务上下文，名称含中文、引号和反斜线。

| 发出纠正请求前的操作 | 两版下一次查询的结果 |
|---|---|
| 保持原场景 | 找到两个并列最近物体，距离均为 2 米 |
| 把目标改名 | 报告原名称已找不到 |
| 将另一件物体改成同名 | 报告名称有歧义 |

006 和 007 的定向检查各 12/12。另核对每版 22 份错误回包，只有 3 个已确认唯一名称的例子新增提示。两版既有回归均为 17/19。两项旧失败分别来自仍预期五项工具的目录断言，以及只读查询后试图打开尚未创建的状态文件。[定向检查与回归复核](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/audit/attempt_001/REQUALIFIED.json)

已核对实施提交 `b10aebe5c` 的 13 份文件和 533 件本机原件。把补丁应用到 006 对应的四个源文件，所得字节与候选安装包一致。正式桌面版本为 `9.7.2+k049ne002mm006`，本次验收版本为 `9.7.2+k049ne002mm006hint007`。[产品补丁](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_nearest_name_hint_007/candidate/NEAREST_NAME_HINT.patch) · [候选安装包身份](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/candidate/PINS.json)
