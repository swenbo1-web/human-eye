# 024 复现和核对

固定合同在规划提交 `300e5a22b832fec89b457a278f476848b5e89264`。代码从实施提交 `89a3039ac8b3eb1c799a4912c270fb06ecdc1b85` 接续。受测产品源码和启动摘要见 [HANDOFF.json](HANDOFF.json)。原始几何、图像、实际模型收发和落盘成品留在本机。下列命令是离线核对，不重新发送正式模型题。

```powershell
$py = 'D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe'
$v = 'verification/m6_plugin_measured_refine_and_review_024'
$r = 'D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024'
& $py -B "$v/seal024.py"
& $py -B "$v/audit024.py" "$r/runtime/formal_001/RESULT.json" "$r/intake/FROZEN_PLAN.json" "$r/runtime/independent_model_audit_001"
```

新复算目录须不存在。冻结计划和工程资格在私有 `intake/`，隔离源码归档和完整 Git 绑定在 `candidate/`。普通客户端从实际工具图与 `rawResponseItem/completed` 图像条目核原像素摘要和尺寸，常规大图完成事件摘要不作为模型已收到图像的唯一证据。`audit024.py` 另核用户实际传入的风持旧图及所选稿的几何与原图绑定。

重放时先使用 `view_preview` 取得当前新范围，再使用实际回执中的 `next_requests.measure`。仍可用旧参数形状，失效的范围令牌继续拒绝。`view_set=impact` 对同稿输出确认移动的原图区域，原登记窗以外的图也可以按需看。在可编辑副本上基于合法参照，用 `goal=repair_measured` 绑定，再用 `edit=repair_measured` 试笔。风持没有目标深度，固定提拉在同范围内从原始形状试。保存和重开核验在实际服务中完成，源文件保留。
