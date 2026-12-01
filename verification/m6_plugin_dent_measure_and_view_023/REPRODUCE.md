# 023 复现和核对

开发从本地提交 `cee2ce9bbf1b7542c483eb560099a7187caf8bc0` 起步。验收任务固定在 `60622654a3c5ead4e2fd0a5eb4822d787b6bd506`。使用 [HANDOFF.json](HANDOFF.json) 内保存的产品版本和目录。所有原生角色、图片和模型线包留在本机的 023 工件目录。一次性 Pro 正式格已经消费，以下为离线复算。

```powershell
$py = 'D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe'
$v = 'verification/m6_plugin_dent_measure_and_view_023'
$root = 'D:/HumanEye/runs/M6-PLUGIN-DENT-MEASURE-AND-VIEW-023'
& $py -B "$v/seal023.py"
& $py -B "$v/measure_controls.py"
& $py -B "$v/audit023.py" "$root/runtime/formal_002/RESULT.json" "$root/runtime/independent_review_001"
```

最后一条向新目录写入模型取证副本。正式首包的臂别与匿名文字各自保存。App 常规大图事件可能只显示截断文本，正式原件中的 `rawResponseItem/completed` 提供真正进入模型输入序列的图像。复算逐次核对服务回执和模型上下文中 PNG 字节的 SHA-256、顺序、尺寸和关联时刻，再看判断摘要。除工程路由试跑外，风持采用早一版已消费回合，保持原分母且不补投。

测量以两条合法入口复查。绑定的未来草稿用 `measure` 加 `scope_ref` 和当前 `preview_ref`，已保存文件用 `measure` 加 `operation_id` 读取独立重开摘要。分别传 `region_ref` 量只读当前视野，或者打开同一文件后重新取得该区域。对照的授权参照与评分独立。用于分析的 `measure_fixture_reconcile.py` 和 `measure_audit023.py` 分别从独立重开坐标、实传请求和场景保持回执复算。

已存待审稿只支持看稿、复核以及有已登记区域的测量。试笔、撤回及合法另存走正常可编辑会话。真正另存、重开的 Face 对照在 `runtime/lifecycle_002`。对同一稿的 `measure(operation_id=...)` 摘要见 `lifecycle_recovery_001`。最终产品源码只可由固定 Git 版本或封存源码归档取件。
