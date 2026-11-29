# 007 实施与复现

批次 M6-PLUGIN-NEAREST-NAME-HINT-007。设计合同固定在 `1d338e45c:docs/M6_PLUGIN_NEAREST_NAME_HINT_007_TASK.md`，实施父提交为 `07a5d0013dd6b14629af4ed808efea80ba8ba703`。原版是桌面正式使用的 006，候选 007 为独立安装。

[产品补丁](candidate/NEAREST_NAME_HINT.patch) 以原 006 wheel 为输入，修改四个文件。Blender 在本次最近查询已有的对象及 ID 中确认名称误填。固定 TCP 和独立 worker 回复可以携带一个与原提交值绑定的名称。普通 MCP 错误回包保留原字段，在编码时生成一次可提交的同会话请求和一个默认会话短入口。调用方可以直接将 `correction.same_session` 作为下一条 JSON-RPC `tools/call` 的 `params`。插件不会自行提交。

使用现有解释器，从实施工作树根运行。以下构建和现场命令使用批次的固定私有路径，已有原件受到排他创建保护。

```powershell
$hintPython = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$hintPath = 'verification/m6_plugin_nearest_name_hint_007'
& $hintPython -I -B -X utf8 "$hintPath/candidate/build.py"
& $hintPython -I -B -X utf8 "$hintPath/runtime/run.py" freeze
& $hintPython -I -B -X utf8 "$hintPath/worker.py"
& $hintPython -I -B -X utf8 "$hintPath/runtime/run.py" check-inputs
& $hintPython -I -B -X utf8 "$hintPath/runtime/run.py" formal
```

普通场景使用 `RUN_GATE.json` 固定通过的源码、离线检查、实际 worker 结果、X1 输入与运行器。复验时先核对同批索引，重新起现场需新的隔离窗口与证据路径。定向检查入口见 [离线检查](audit/README.md)。原件在 `D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/`。

[验收报告](REPORT.md) · [原件索引](EVIDENCE.json)
