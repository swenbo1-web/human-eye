# 006 私有验证入口

固定合同比对 `git show eb7c0ab121a9da72e3e6e03c3f3ebd9fb2d1b13a:docs/M6_PLUGIN_PAIR_DISPLAY_ENTRY_006_TASK.md`。实施父提交为 `ee8faa2622a8cb5c0458164cb0ff0eb54758d37d`。原件保存在 `D:/HumanEye/runs/M6-PLUGIN-PAIR-DISPLAY-ENTRY-006/`。

在本目录使用已绑定的私有解释器复核现存交付。

```powershell
$pairDisplayPython = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
& $pairDisplayPython -I -B -X utf8 seal.py
& $pairDisplayPython -I -B -X utf8 runtime/run.py check-inputs
```

以下是从固定 002 wheel 使用的复现入口。构建和现场命令使用固定路径且拒绝覆盖原件。新的现场运行需要自己的隔离 Blender 窗口和批次路径。离线回放支持显式指定新的结果路径。

```powershell
& $pairDisplayPython -I -B -X utf8 candidate/build.py
& $pairDisplayPython -I -B -X utf8 audit/freeze.py
& $pairDisplayPython -I -B -X utf8 audit/replay.py run
& $pairDisplayPython -I -B -X utf8 regressions.py A
& $pairDisplayPython -I -B -X utf8 regressions.py B
& $pairDisplayPython -I -B -X utf8 regressions.py compare
& $pairDisplayPython -I -B -X utf8 runtime/run.py freeze
& $pairDisplayPython -I -B -X utf8 authorize.py gate
& $pairDisplayPython -I -B -X utf8 runtime/run.py formal
& $pairDisplayPython -I -B -X utf8 check_live.py
```

[工程报告](REPORT.md) · [最小补丁](candidate/PAIR_DISPLAY.patch) · [离线复现细节](audit/README.md) · [证据索引](EVIDENCE.json)
