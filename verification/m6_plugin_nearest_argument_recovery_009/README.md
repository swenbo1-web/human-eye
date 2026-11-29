# 009 最近查询参数纠正的复现入口

冻结合同在 `ef758ad5dcd3b6e47822bd1c784b3fa3b580bb69:docs/M6_PLUGIN_NEAREST_ARGUMENT_RECOVERY_009_TASK.md`。实施父提交是 `3743b8aa1bec257e74eb5a97e2da6c1b95bdc2c5`。原件保存在 `D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009/`。

候选从正式 006 的原 wheel 与 [单文件补丁](candidate/NEAREST_ARGUMENT_RECOVERY.patch) 可复现。复用桌面 006 的同一个运行解释器。真正使用前，先由正式 A／隔离 B 的普通 stdio 在各自独占 Blender 上通过历史首调、纠正与负例，再在两个真实 Pro 客户端预飞中核对同六工具与原授权。正式每格只提交一次，既不转发改写，也不替模型发后续读取。

从实施工作树执行。以下是本批的原始顺序，同名封存文件拒绝覆盖。末条只验证现存交付。使用冻结数据离线重新评分时可通过 `--out` 写入新的结果路径。

```powershell
$runtimePython = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$recoveryPath = 'verification/m6_plugin_nearest_argument_recovery_009'
& $runtimePython -I -B -X utf8 "$recoveryPath/candidate/build.py"
& $runtimePython -I -B -X utf8 "$recoveryPath/runtime/freeze.py"
& $runtimePython -I -B -X utf8 "$recoveryPath/engineering/run.py" freeze
& $runtimePython -I -B -X utf8 "$recoveryPath/authorize.py" strict
& $runtimePython -I -B -X utf8 "$recoveryPath/score/score.py" freeze
& $runtimePython -I -B -X utf8 "$recoveryPath/runtime/run.py" preflight
& $runtimePython -I -B -X utf8 "$recoveryPath/engineering/run.py" formal
& $runtimePython -I -B -X utf8 "$recoveryPath/authorize.py" allow
& $runtimePython -I -B -X utf8 "$recoveryPath/runtime/run.py" formal
& $runtimePython -I -B -X utf8 "$recoveryPath/score/score.py" score
& $runtimePython -I -B -X utf8 "$recoveryPath/operations.py"
& $runtimePython -I -B -X utf8 "$recoveryPath/seal.py"
```

工程独占许可与正式使用对照的输入锁见各子目录的说明。客户端若执行正式目录中禁止未知 `query` 字段的规则并在发送前拒绝，插件无机会返回纠正提示。复核时把这一语义范围与本轮实际 Pro 请求的处置分别看。

[报告](REPORT.md) · [固定原件索引](EVIDENCE.json) · [工程命令细节](engineering/README.md)
