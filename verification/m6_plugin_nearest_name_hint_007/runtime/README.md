# X1 普通 stdio 入口实测

A 使用已正式安装的 006 固定启动器和隔离连接文件。B 使用 007 绑定的私有固定启动器。两臂顺序启动各自拥有的普通 Blender GUI，打开同一冻结 X1 的独占字节副本，经生产 stdio 直接读真实宿主。本轮不使用代理或模型。旧显示名误填请求保留原显式会话和其他参数。A 的下一条是预先冻结的合法对照，B 的下一条直接读取错误回包中的 correction.same_session 原样发出。之后两臂各验一次短查询、有效 focal_id、实际不存在的 focal_id 和实际不存在的按名选择器。

独立答案从冻结原生世界坐标重算。六个三角形具有同一 XY 投影和平行高度，距离等于精确 Z 差，首选 Palu_276 的最短距离为 23/1024 m。普通成功回包的所有稳定字段跨臂比较。原生快照比对场景、模型和前后状态。审计追踪核每请求一次采集、失败零求解、默认与显式会话归属。真实 addon TCP 日志扣除有原件的标准 QA 调用，另复核业务读取数。私有进程按实际句柄或已验证的 Blender 所有者回收并释放端口。

```powershell
$hintPython = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
& $hintPython -I -B -X utf8 runtime/run.py freeze
& $hintPython -I -B -X utf8 runtime/run.py check-inputs
& $hintPython -I -B -X utf8 runtime/run.py formal
```

运行前须使用已封存的隔离候选及离线资格回执建立本轮 RUN_GATE.json。现存实测目录拒绝覆盖。每臂原请求及原回包逐条位于 runtime/formal_001/${A,B}/service/ 下。总回执索引保存在 [实际入口总回执](D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/runtime/formal_001/RESULT.json)。