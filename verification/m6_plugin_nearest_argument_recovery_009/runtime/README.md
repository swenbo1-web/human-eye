# 009 私有 Pro 实测

本批复用 008 已验证的 app-server 执行器。A 直接启动已安装的 006，B 用同一 Python 解释器直接启动 009 的私有安装。两臂均接同型号的独占 Blender 副本，各格自行启动、核验、关闭。Sol、medium、默认服务档、六工具、工作目录隔离与只读许可都按 006 保持。

`freeze.py` 从 008 已封存的真实 s01 和 s13 首调提取原工具名称和实参，并将它们与原 B02 题面组成两份提示。各对 A/B 使用逐字相同的提示。四组固定顺序为显式 A/B、缺省 B/A、显式 B/A、缺省 A/B。提示不指导模型怎样纠正错误。模型发出的每条参数和产品的原生回包均保留，程序不代发、改写、补充或重发请求。

在实施工作树根以现成解释器运行。

```powershell
$recoverPython = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$runner009 = 'verification/m6_plugin_nearest_argument_recovery_009/runtime'
& $recoverPython -I -B -X utf8 "$runner009/freeze.py"
& $recoverPython -I -B -X utf8 "$runner009/run.py" preflight
& $recoverPython -I -B -X utf8 "$runner009/run.py" formal
```

预飞实际核对账户、两臂生产安装、当前模型列表、工具目录、只读许可和正常退出，使用私有非 Blender 端口，不提交模型题。正式序列之前需要根验收生成的 `runtime/RUN_GATE.json`，它固定输入、实际预飞、工程结果、候选和运行器。原件目录排他创建。真实提交或可能已提交的格不重跑。未达发送边界的准备故障保留第一次回执后至多恢复一次。普通拒绝、偏离和无答案留在原分母。

原件位于 `D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009/runtime/`。每格保留原始 app 读写与帧单调时间、实际生产审计、用户文字流、提交边界与真实 Blender、app 和 MCP 进程回收。终态 `formal_001/RESULT.json` 按计划排列实际结果，每格有独立收据。供方费用不可由现有客户端核实。
