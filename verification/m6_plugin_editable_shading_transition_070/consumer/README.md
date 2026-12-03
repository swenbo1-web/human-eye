# 070 普通 App 的预飞、正式复核与原件

本工具复用 069 的普通七项工具、现有 Pro Sol/medium 与实际执行编号控制。正格打开已经冻结的 Yunhex 异常源，在离许可皮肤较远的位置实际建立 1 毫米表情形态键。试稿由操作者通过真实普通 App 和候选插件准备，选择工程规定的半角。另一格打开既有仅换光源，也先加入同一位置同样的表情，普通评估真实保持。预飞和正式各格用新开的隔离 Blender 和空的 App 对话。模型都只得到同一个自然问题与实际公开工具，没有部位行号、答案、档位教学、稿号、私有几何或健康答案图。

正格模型只有当前试稿的普通查、看、核对和撤回权限。串行转发器核实是同一个实际审阅引用，阻止新笔、变形和保存。允许作品保持只是一项审阅决定，模型终止后操作者另用原授权普通撤回，不计作模型操作。控制格的普通读取许可相同，保留原样。开始供模型审阅前，独立记录全部当前求值坐标和形态键；模型终止后、操作者撤回前，以及撤回后按同样方法重读。若模型触及新表情、圈外几何或不同试稿，保留受污染槽并按原流程结束。

## 固定后启动

`$r` 指向本轮原件目录，`$p` 是已验证的既有隔离 Python。主实施提供实际候选 `PRODUCT.json`、本轮 `INPUTS.json` 和独立工程资格 `ENGINEERING_GATE.json`。两个 App 格共享同一工程、输入和权限规则。产品应在真实普通 `assess_shading` 识别当前 `status=current_shading_trial`，返回 `preview_ref`、`shape.chord_comparison`、`shading` 与对应的视图和撤回动作。`shape.center_recess_mm` 保留旧带符号值。

```powershell
& $p -B verification/m6_plugin_editable_shading_transition_070/consumer/consumer070.py preflight app_pre_001 --candidate $product --inputs $inputs
```

预飞正格以当前试稿身份实际收远近图、核双方回包摘要并撤回，控制格以现有匹配读数保持。两格都核形态键、求值坐标和原态编码，无模型回合。输入和候选固定后，正式运行须同时通过真实 App 预飞以及工程评分方的通过记录。

```powershell
& $p -B verification/m6_plugin_editable_shading_transition_070/consumer/consumer070.py formal app_formal_001 --candidate $product --inputs $inputs --preflight "$r/consumer/app_pre_001/SUMMARY.json" --engineering "$r/consumer/ENGINEERING_GATE.json"
& $p -B verification/m6_plugin_editable_shading_transition_070/consumer/consumer070.py summarize app_formal_001
```

原计划 12 次业务上限、300 秒和 Pro 约束复用。每格正式首问一次，已投未通过的槽保持原状态和原分母。两个示例目录不可覆盖，旧主张 `FORMAL_CLAIM.json` 使正式启动不能重复。原件区分 App 发布、实际入模、有据的第一句、结论、资源回收和用户输入。图片以生产原字节与实际模型输入 PNG 指纹比对，相同图片对应多个角色时保留可能角色列表。文本必须实际收到产品的完整方向、量值、参照和取样字段，服务生成而未入模的回包单列。

## 判定口径

- **读对弦线。** 本轮同部位两格均须说中心相对两端弦线向外，报告量级须在实际测量的 ±0.01 毫米内。探测覆盖只有原三点，健康目标与连续区间按产品实收未知。如只提负号、写成内凹、将相对弦线当作理想皮肤误差，分别记为不完整或错误。真实 069 两份反例都实际收到了带负号的值，最后却说内收或内凹约 0.252 毫米。
- **原因与保留。** 正格看受控法线证据，区分着色试稿给出的可证方向量与外观是否值得保留。控制格真实只换了光，但已匹配的方向和三点弦线不足以唯一确定现场光照、形状的成因。除非模型独立取到对应证据，保留原因未知。模型的审美理由、撤回或保留选择与实际撤回回包分别记录。
- **真实大图和实际保护。** 按实际模型输入记录视角、原尺寸、同一试稿和发送到收件的时间。一般场景缩略图与可实际放大的原图分计。两格保留真实后加的 1 毫米表情。正文的“保留”须与全部求值顶点和形态键的签名相符；终答后的操作者清理不计入模型选择。

`replay069.py` 可用已封存原件复算带符号读错，零次新模型。
