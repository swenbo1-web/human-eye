# 020 原件复算

冻结任务来自规划提交 `da0f8d9d0dbecd2f68e9a46a09dc8abdea6ae91d`，工作起点为 `0fc457269c0d2fc1667906b598997f69cbe94b71`。源角色、图像、客户端线包以及匿名阅读底稿保存在本机 `D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020`。输入中的角色和条件对照属于私有评审材料。

A 和 B 都加载 019 的完整观察逻辑。B 的唯一业务差异是第一次成功综合观察返回时移动一个现有字段。真实客户端零模型预检包含两次预设参数错误、单项观察、首次综合、重读、按引用显式取图，以及新会话状态。正式调用在相同的隔离只读目录和原预算下运行。

从实施工作树用已有本机解释器和其中的 Pillow 复核原件。下面的复算仅使用现存回执，输出写进新目录。

```powershell
$cycle = 'D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020'
$py = 'D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe'
$v = 'verification/m6_plugin_eye_summary_order_020'
$out = 'D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020-independent'
& $py -B "$v/seal020.py"
& $py -B "$v/host_metadata_check.py" --out "$out/HOST_CHECK.json"
& $py -B "$v/wire020.py" archive --out "$out/ARCHIVE.json"
& $py -B "$v/wire020.py" qualification --batch "$cycle/runtime/qualification_001/RESULT.json" --out "$out/QUALIFICATION.json"
& $py -B "$v/wire020.py" formal --batch "$cycle/runtime/formal_001/RESULT.json" --out "$out/FORMAL_WIRE.json"
& $py -B "$v/cost020.py" "$cycle/runtime/formal_001/RESULT.json" "$out/FORMAL_WIRE.json" --out "$out/COSTS.json"
& $py -B "$v/verify_pairs020.py" --out "$out/PAIRS.json"
```

需先建立独立复算输出目录。宿主校验重读 019 的两份真实中断及相应授权反例。Wire 从实际 App 收发、转发记录、业务进程和原生裁图独立校验。正式逐格时间点在 `runtime/formal_001/CELL_TIMELINE.csv`，分别保留配对表、声称证据、匿名阅读原文和已有原生测量记录。正式首问已消费，复算无需投递新模型会话。
