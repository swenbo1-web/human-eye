# 091 普通工程验证

`run091.py` 从共享 Git 核封固定合同对应的 CASEBOOK 与 HOLDOUT，验证两个实际连续像素、真实三角与重心。仅隔离工作区有新的普通宿主和目录。准备请求是显式采用冻结真实材料端点，不将模型旧回包、运行姿态或源绑定当作新回包。所有成功试稿保留原生网格、普通收发、原图及审阅。合格保存件经普通读回与另一 Blender 冷开；对照另用私有副本真实撤回、核对原状态和笔数。

- a01 原实际 stdio 报私有 manifest 不能位于工作区外。保留原错误和 GUI 关闭。a02 及后续在 091 档案内登记逐字节相同的 manifest 与历史数值数组，引用保持原开发和留验来源。
- a02/A_second 以未编辑副本做真实同期 A 试笔和撤回。主例只引用已经实际保存的历史 A，耗时不作同期比较。
- b01/B_main、b01/B_second 取真实 B 试稿。保护和整片门通过才调用原实际另存和独立验证。
- b02 检查 73260 合法较低档保留，后片与清楚条件一致，当前前片依据实际的 before_write 状态，历史同对象前片与等深层使受挡点保持。b03 查零对应、真实外改旧引用、错会话和原硬保护。
- `audit091.py` 只读对比各已关闭工程档，核原主题和第二位置收益、实际保护证据与回收。该索引与场景评分、自然任务和全量首过证据分别记录。

从原实施工作树以已锁定依赖的 Python 运行。输出使用尚未使用的代名，避免覆盖已封存原件。独立试修不并行占用同一个普通宿主。

```powershell
$runner = 'verification/m6_plugin_continuous_stroke_midpoint_091/engineering/run091.py'
$product = 'aaa07d3dc734b15d62c7b54e36535ebbd838224f'
python -B $runner next_a --case second
python -B $runner next_b --arm B --commit $product --case main --case second --mode save
python -B $runner next_controls --arm B --commit $product --case fallback --case clear_control --case current_front --case current_behind --case historical_shell_front --case historical_shell_behind --case historical_shell_tie
python -B $runner next_readonly --arm B --commit $product --case plane --case wind --mode readonly
python -B $runner next_guards --arm B --commit $product --case clear_control --mode guard
```

验收索引默认只读取本批实际封存代名。新启动路径需另设索引，原件不替换。
