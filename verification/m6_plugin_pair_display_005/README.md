# M6-PLUGIN-PAIR-DISPLAY-005

[报告](REPORT.md)记录格式增量、三道毫米题与一项米制对照的实际路径、答案以及成本。 [证据索引](EVIDENCE.json)

在本目录复核已封存文件，无需启动 Blender 或模型。

```powershell
$python = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
& $python -E -s -B -X utf8 ./seal.py
```

几何、题面和真值在正式投递之前固定。 `audit_wire.py` 从实际双向收发独立校验展示字段和首份证据的时间。 `grade.py blind` 生成匿名可见消息，文字复核保持先答、改答和终答。 `grade.py score --engineering` 将文字复核与可核验的首份生产证据和真实显示时间绑定。所有生成步骤使用独占输出。
