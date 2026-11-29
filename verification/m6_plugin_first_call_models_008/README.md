# 008 复核入口

本轮合同位于 `7b91be76ec38ea888309e9086d0e5c8a4a6e6020:docs/M6_PLUGIN_FIRST_CALL_MODELS_008_TASK.md`。沿用正式桌面 006 的安装和已验证 Pro 客户端，在独占 Blender 副本上比较 Sol、Terra、Luna。三者固定 medium，每案各三次独立首轮。

原件根目录为 `D:/HumanEye/runs/M6-PLUGIN-FIRST-CALL-MODELS-008/`。模型输入与评分真值分开。仅运行下面的最后一条命令即可验证已交付的原件。前面的命令属于原始流程，创建同名文件时会拒绝覆盖。需要新实验时须预先选定新批次和证据路径。

```powershell
$firstCallPython = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$Work = 'verification/m6_plugin_first_call_models_008'
& $firstCallPython -I -B -X utf8 "$Work/inputs/freeze.py"
& $firstCallPython -I -B -X utf8 "$Work/geometry.py"
& $firstCallPython -I -B -X utf8 "$Work/runtime/run.py" preflight
& $firstCallPython -I -B -X utf8 "$Work/authorize.py"
& $firstCallPython -I -B -X utf8 "$Work/runtime/run.py" formal
& $firstCallPython -I -B -X utf8 "$Work/score/score.py"
& $firstCallPython -I -B -X utf8 "$Work/operations.py"
& $firstCallPython -I -B -X utf8 "$Work/seal.py"
```

`score/score.py --out <新路径>` 可仅用原字节复核评分。已消费的模型槽和主时钟均由原始 app 事件保留。实际场景服务使用的墙钟桥只用于单列近似时间区间，配对采用客户端同一单调时钟。

[结果报告](REPORT.md) · [原件与固定版本](EVIDENCE.json) · [逐格口径](score/RULES.md)
