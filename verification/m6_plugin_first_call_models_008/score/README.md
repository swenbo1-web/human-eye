# 008 评分复现

使用已绑定的本机 Python。从实施工作树运行以下脚本，或把结果指定到一个新的证据路径。

```powershell
$scorePython = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
& $scorePython -I -B -X utf8 verification/m6_plugin_first_call_models_008/score/check_archives.py
& $scorePython -I -B -X utf8 verification/m6_plugin_first_call_models_008/score/score.py
```

`check_archives.py` 只读 006 的真实 B02 和 001 的真实 X3 原件，重现不同传输路径下已知正确答案的证据和可见帧。第一题用已保存的四个时间戳作精确等值检查。第二题需要真实回包包含并列全集，且还原的首段可见文字包含两个名字、数值和单位。

`score.py` 读取 008 封存顺序、私有几何真值、原始应用字节与本机审计。输出逐格 JSON、CSV 和两个基线配对判定。主时钟是同一应用读线程的本机单调时钟。生产审计的 UTC 和写回跨度另外用本批采样的时钟桥估算，绝对入站时间留空。未能唯一关联的错误仍保留其实际应用尝试和本机审计。原生采集段、普通 stdin/stdout、应用观察到的调用阶段仅并列，包含关系的时长不相加。

自动文本检查仅认完整赢家集、指定三位小数、毫米单位和前置真实证据。复杂文字可由独立内容复核绑定原结束文本和实际已读到的事件帧。空白进度、无完成事件和失败回合保留。六组的模型差值都采用 Sol 减对照，正值表示对照更早。缺项保持空值。

输出写在 `D:/HumanEye/runs/M6-PLUGIN-FIRST-CALL-MODELS-008/score/`。复算不启动 Blender、Pro 或外部服务。
