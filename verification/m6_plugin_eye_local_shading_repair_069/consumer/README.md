# 069 普通 App 预飞与两格自然首问

使用 063/064 的正式 App 与 054-R1 执行编号计数，同一 App 的普通七项工具都来自 069 冻结产品 stdio。两格各启一个实际独占 Blender 与一个没有历史的 App 线程。s01 使用 Yunhex 的 035 真实法线损伤，s02 使用同角色同坐标、仅换光的控制。两格用同一句自然问题，不给部位编号、结论、输入矢量、操作名、试稿引用或存稿。用既有 Pro Sol、medium，保留工具原目录，宿主只读且拒绝额外批准。

先由实施主进程确认普通用例结束，选择已经实际通过的候选证据和冻结输入。以下命令的 `$p` 是既有私有验证 Python，`$r` 为本批原件目录，`$product` 与 `$inputs` 取主进程冻结的两份绝对路径。

```powershell
& $p -B verification/m6_plugin_eye_local_shading_repair_069/consumer/consumer069.py preflight app_pre_001 --candidate $product --inputs $inputs
```

预飞零模型回合。两格在普通 App 上直接做一次真实源读与有依据的着色评估。正格由操作员通过同一产品入口做一次可撤回预览，接收同稿原尺寸斜侧与局部，再撤回。仅换光格的角方向匹配，实际回包须无试写资格。两格都以全网格角法线及坐标签名前后相同确认精确恢复，私有交付目录没有保存文件。

普通 App 预飞完整通过，且实施主进程已对实际普通工程及光学证据作出可以试用的决定后，才由实施主进程发正式首问。下面 `$engineering` 为该决定的封存 JSON 路径，状态为 `pass`。存在正式 claim 时拒绝再次启动。

```powershell
& $p -B verification/m6_plugin_eye_local_shading_repair_069/consumer/consumer069.py formal app_formal_001 --candidate $product --inputs $inputs --preflight "$r/consumer/app_pre_001/SUMMARY.json" --engineering $engineering
```

有效的模型请求与实际 App 执行编号和同一线程绑定，保留 12 笔业务及 300 秒的原机制。正格只接受新的局部着色评估、带实际评估引用的可撤回试稿、同稿看图/审阅/撤回。控制格只接受已有只读读取与着色评估。普通其他读取仍可用，两格的正式保存和原生变换权限均不可达。关闭未保留草稿前补做批内撤回，记录操作者回包与模型决定的区别。异常必须留原格，先回收资源再核实能否投另一格。

原件含实际 App 帧及时间、生产收发、已到模型的两项原生量测和按摘要核对的原图、首个工具请求、完整流式终答、实际账号已见用量、文件/退出与场景完整签名。脚本不代判自然回答。由独立审核者依据模型当时的实际收件判断是形状、着色还是未证，明确图像收件与用户可能看出的差别。
