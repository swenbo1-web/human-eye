# M6-PLUGIN-REDUNDANT-TARGET-004

[结果报告](REPORT.md)记录请求兼容规则、五个固定场景的实测、保护对照和实际成本。

在本目录运行以下只读核验命令。它们使用已冻结的本机依赖和安装身份。

```powershell
$python = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
& $python -E -s -B -X utf8 ./runtime/run.py check-inputs
& $python -E -s -B -X utf8 ./seal.py
```

`freeze_controls.py` 从固定独立复核和历史原始收发封存 13 条误放请求及 5 条边界对照。[几何构造与来源](fixtures/README.md)说明四条历史首调和未决例的真值来源。[适配器说明](adapter/README.md)记录实际工具入口、已安装验证器及边界回执。[现场运行器](runtime/README.md)记录三个实际冷请求、下游调用与资源收尾。

`summarize.py` 读取固定的现场原件，重算首回包、请求字节、下游读取、完整窗口和关闭证据，可用 `--output` 指定新的核对文件路径。所有生成步骤使用独占输出。 [本机原件索引](EVIDENCE.json)
