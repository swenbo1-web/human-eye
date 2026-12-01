# 025 复核命令

本轮从 `b86e3b54a71b0225e6ac861f1a390e3ff02a3fd9` 继续。对照是 `dbfdac1f9f860d25fa99e6db851a2a90ead253d7` 的隔离 Git 导出。正式产品源码摘要、冻结任务和本机证据入口在 [HANDOFF.json](HANDOFF.json)。

```powershell
$py = 'D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe'
$v = 'verification/m6_plugin_refine_visible_change_025'
$r = 'D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-CHANGE-025'
& $py -B "$v/seal025.py"
& $py -B "$v/audit025.py" audit "$r/runtime/formal_001/RESULT.json" "$r/intake/FROZEN_PLAN.json" "$r/runtime/independent_offline_audit_001"
```

最后一路只读取已经结束的模型与普通产品线包。输出目录须是新目录。原始事件用于计算真实收到的图，参考逐回合最后一次 `thread/tokenUsage/updated` 直至正常退出或中断收尾。计分器捕获值单列。无需重新发模型题。

普通目录和工程图像对应在 `runtime/ordinary_001`。按需 `complete`、`impact` 与直接默认窗口全部留实际结构化图。共享图片在表中改用同一发送时刻说明两态覆盖，消费图像数量及字节始终按实际送出的图计算。候选仍会渲染两态，节省的是送图。Face 两档的数据和真实独立重开在 `FACE_025_ENGINEERING.json`、`face_engineering_001`。

需要复建隔离产品时，先用 `run025.py export` 分别指定 `--arm A`、`--arm B` 和完整产品提交。不能覆盖已冻结运行目录。产品源码差异仅涉及看稿组织及调用方图片验证。
