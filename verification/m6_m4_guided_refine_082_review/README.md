# 082 独立复核 · M4 同点斜视与 M6 眼下试修

Artec 两组模型都看完了自己试稿的修前／修后近景和全脸，选择保留，并实际保存了可继续编辑的文件。A 在时限内完成重新打开验证并交付链接。B 在截止前收到保存回执，第二问超时，文件由实验后独立重开核实。B 的目录里有 M4，16 次实际业务全部走 M6。本轮支持隔离工程交接和 M6 在已登记部位的局部修形能力；M4 对自然选点、交付质量和耗时的增益仍待验证。[冻结任务](../../docs/M6_PLUGIN_M4_GUIDED_REFINE_082_TASK.md) · [独立复算](RESULT.json) · [实施原封存](/D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_m4_guided_refine_082/REPORT.md)

## 第一次指到哪里

第一问，两组都直接收到了同一张无标记 1440 × 1440 正脸，均未调用场景工具。按当时说出的位置，对完整 300,000 个三角面重新求首层交点，再与同一旧稿的相同材料位置比对。框的统计另外沿用冻结的逐像素评分。

| | 模型自选位置 | 原生复算 | 实际落笔 |
|---|---|---|---|
| Artec A | 首选画面右眼下 (1005, 580) | 面 73276，相对旧稿向内 0.826 mm。所画框内有 3,767/5,551 个像素超过 0.021 mm 内凹分辨界 | 接受 M6 提示的 (996, 571)，绑定面 73242 |
| Artec B | 首选画面左侧的大块平坦区，右侧 (1000, 560) 是次选 | 左框 78,591 个像素未命中冻结损伤域，框中心旧／现同值。右侧次选面 73246，相对旧稿向内 0.646 mm | 先试图准备左框中心，M6 以保护或许可范围拒绝，随后也接受面 73242 |

这里有三个不同的能力。A 在没有工具提示时指出了真凹陷。B 在同一首问提到了真位置，但给了较低优先级。两组最终均由插件给出的已登记位置进入同侧历史参照求解。由模型选择其他位置、经 M4 复看、再把那一个位置交给 M6 的自然流程，本轮实测为 0/1。[首问 A](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/turn_1/FINAL.txt) · [首问 B](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_B/turn_1/FINAL.txt)

工程对照中，M4 候选在同一点取得了新的 45° 斜视。规划侧从原生 PNG 所在回包核回帧，用原相机分别对 M4 像素和 M6 当前稿像素重新求交。正视主点与斜视复点同为 73258，另外核到保护点 88469、偏移邻面 73253。两路世界点最大差 0.0000062 mm。另一次资格会话确实收到一张 M4 新图。预选工程点、资格会话与正式模型分母各自保留。M4 主线在此资产的原测仍为 0/1。[双端工程原证](../m6_m4_artec_surface_handoff/M4_M6_RECEIPT.md) · [082 工程收发](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/RESULT.json)

## 看稿评分勘误

原实施评分记为规定四图 0/2。复核从普通 `view_preview(decision)` 原回包的 `images` 逐项核对角色、相机、基准与试稿几何、同一稿号、内容位置和 PNG 字节，随后直接解码相应回合的模型输入帧。两次实收顺序均为八张，近景前后位于第 1、2 张，全脸前后位于第 7、8 张。有签名的全脸和正面在这个场景复用了相同像素；两组实际输入里都保留了两个位置。**规定四图在明确保留前入模为 2/2。** 发布给用户的文件清单各提供四个链接，其中只有修后全脸。用链接条目匹配图片角色时漏掉了已经入模的修前全脸。修前原图仍在实际保存的视图目录。[修前全脸](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/delivery/.local_refine_views/2dcfc9bfda4e44f695508f7e12f778e1/before/portrait.png) · [修后全脸](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/delivery/open_local_refine_images/5c5fe7dcb61929dc92f1303a7d350c90a945df18b820f3359f5527a5f76f3cee/portrait-preview-64c501086bfc13a5567898db.png) · [复核方法](recheck.py)

| 自各自首问投递起，秒 | 收齐规定四图 | 模型明确保留 | 发出保存请求 | 期限内完成交付 |
|---|---:|---:|---:|---|
| A | 277.495 | 342.890 | 345.531 | 已普通重开验证并在终答给出可开文件 |
| B | 410.646 | 468.801 | 470.599 | 保存回执距截止 8.219 秒，第二问无终答 |

两份原始模型输入帧字节偏移分别是 7,728,580 和 12,109,722。每组近景比对中，18,174 个像素至少一个 RGB 通道变化达到 4/255，全脸是 1,787 个像素。图片能显示实际局部变化；模型对过渡是否自然的评价只记为其看稿意见。[修前近景](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/delivery/open_local_refine_images/5c5fe7dcb61929dc92f1303a7d350c90a945df18b820f3359f5527a5f76f3cee/closeup-before-504da1b98d58111194b6cbd5.png) · [修后近景](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/delivery/open_local_refine_images/5c5fe7dcb61929dc92f1303a7d350c90a945df18b820f3359f5527a5f76f3cee/closeup-preview-2ae762a9cb07ab2a571f1a6b.png) · [B 保存时钟](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_B/REAL_MODEL_SAVE_PENDING_COLD.json)

## 修了多少，还剩多少

在两个新 Blender 进程中分别打开两份正式存件。两份文件的 150,002 个求值点、300,000 个三角面的点序全部相同。具名形态键置零精确回到冻结修前，恢复为一又逐点回到存稿。独立按 076 冻结的 524 个未标损伤面和面内线性面积积分重算，RMS 从 0.305150 降到 0.276844 mm，下降 9.28%。以 0.021 mm 为分辨界，超差内凹面积从 59.699 降至 59.470 mm²，只减少 0.2285 mm²。实动 64 点，总位移 7.8400 mm，峰值 0.2817 mm。结论是局部改善，仍有明显残差。[A 可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/delivery/lift-ordinary-2a510928b94eb499451be2d5fa68137e.blend) · [B 可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_B/delivery/lift-ordinary-3a0b217bbe50610623ecbee7e7a53eda.blend)

许可内原正常的 729 点、睑缘、另一只眼与圈外坐标均无位移。普通复核覆盖 158 个变形面，未发现新增穿插或翻面。204 个位置固定的面角有派生法线变化，最大 3.44°。保护坐标和邻面着色分别记录。[原生复开脚本](read_blend.py) · [原生与照片结果](RESULT.json)

## 风持与后续判断

风持两稿的横截线可以分别测量；跨稿在同一块皮肤上的有效配对为 0/81。普通回包已明确报告恢复方向未知，模型也复述了这个限制，并交出两张可打开的斜侧原图。终答仍建议压缓现稿前 1.5 mm 的外鼓，这个修形方向缺乏同组织依据。实际全程只读，原生状态保持。[风持实际终答](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/wind_readonly/turn_2/FINAL.txt)

下一次最有区分力的测试是模型点出两个候选、并明说单张正脸看不清深度时，能否从**自己选的点**直接发起“从斜侧看这里”，再保留或改选。入口可复用现成的 M4 同点取景，向 M6 交还原图、点位和实际命中。保持已有工具可选和相同预算，分别记录模型首次排序、复看后改选、最终绑定。这样能检验多一个角度到底是否改变决定。风持作为只读反例，评分看模型能否区分“旧稿这一段外形如何”和“现稿这一段应该如何修”。本次授权到 082 结束。

正式三会话六问共五份终答。实际业务 11／16／8 次，各自完整窗口 439.866／495.024／211.368 秒。三会话最后可见用量合计 1,598,923 输入、1,337,216 缓存、15,458 输出 token，资格会话单列。实施提交 `c5995212c` 的 1,480 件原件（562,541,704 字节）已逐项复算。按删除清单核对 292 件、349,024,202 字节，清理后重新解码 34 条图片路径；16 个所属端口在复核时无监听。复核直接使用两份封存存件和原 PNG。[清理回执](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/cleanup_082_receipts/CLEANUP_RESULT.json) · [原件清单](/D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/RAW_INVENTORY.json)
