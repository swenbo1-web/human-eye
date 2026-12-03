# 056 独立验收 · 风持的眼下近图和整脸原图已经能从答复打开

**两道真实看稿题都完成了交付。** 我从模型最终答复提取链接，在实验进程退出后重新打开全部四张图片。眼下斜侧是 896×784 的原像素裁图，全脸是 1440×1440。四份文件的字节与对应 Blender 保存稿的独立渲染一致，解码后的每一个 RGB 像素也与普通 Windows 用户进程实际打开的结果一致。[独立复算](../verification/m6_user_openable_originals_056_review/RESULTS.json) · [056 原验收方案](M6_PLUGIN_REFINE_USER_OPENABLE_ORIGINALS_056_TASK.md)

| 风持 V21 任务 | 普通插件调用 | 两张图和链接都进入模型 | 终答里两条链接都可读 | 可直接放大的本次原图 |
| --- | ---: | ---: | ---: | --- |
| 只看联合稿。中心沿用轻档提拉量，靠鼻侧收弱 | 1 次 | 24.68 秒 | 40.45 秒 | [眼下斜侧](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/formal/formal_001/s01/review-originals/4ff33d440fd49d3987bb9a38663b7a8a1d814d35c31b6c6cf5b327091a53266c/target-angle-88c2aebab0331c44c2ae17c5.png) · [整脸](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/formal/formal_001/s01/review-originals/4ff33d440fd49d3987bb9a38663b7a8a1d814d35c31b6c6cf5b327091a53266c/portrait-e1ded7556565a6555d2348d8.png) |
| 比较修前与轻档，解释哪里改变并交出轻档原图 | 3 次 | 59.98 秒 | 87.68 秒 | [眼下斜侧](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/formal/formal_001/s02/review-originals/48ace74abc9a7ef09a8c9014755f116806686ad74baf2a96695b425b31b4b5f8/target-angle-0594cae71ad1a549644565df.png) · [整脸](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/formal/formal_001/s02/review-originals/48ace74abc9a7ef09a8c9014755f116806686ad74baf2a96695b425b31b4b5f8/portrait-ef63c0d39f49e2ceea7d5470.png) |

轻档这题在 41.05 秒已收到两稿实测。按保存稿的原生三角面重新计算，**眼下中心相对另一眼的起伏差缩小 0.458 毫米**。朝太阳穴 0.75 毫米、向下 1.25 毫米处，看起来偏远约 0.196 毫米，轻微改变两只眼的对齐位置就能让方向反转。7×3 毫米区域只有 251/377 处能够共同测量。在这次对齐下，183 处更接近、42 处更远、26 处差异小于等于分辨界。这些数字可以指导放大复看。现有证据还无法判定整片眼下已经修好。[轻档原答复](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/formal/formal_001/s02/turn_1/FINAL.txt) · [同稿原始依据](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/audit/S02_ASSOCIATED_001.json)

**交付改善发生在图片生成之后。** 旧插件已经会生成这两张图。056 让明确索要原图的只读请求取得有稿件身份、可持续打开的本地链接。同稿重取没有新渲染或新文件。错稿、错会话、任意指定输出路径或缺图均未交出链接。第一版链接外围的尖括号被客户端当成了路径字符，修正格式后，两份原答复的四条链接均经已安装客户端的解析和本地文件路由核对。验证覆盖了退出后普通用户权限下的实际打开及像素解码。现场桌面内联预览与用户本人点击尚无直接观察。[工程收发与放行](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/preflight/FORMAL_GATE_003.json) · [联合稿原答复](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/formal/formal_001/s01/turn_1/FINAL.txt)

两次独立 Sol/medium 会话各投一次，完整窗口为 51.95 和 95.96 秒，共 4 次普通插件调用、16 张实际送入模型的 PNG。输入 132,218 token，其中 81,664 命中缓存。输出 2,200，其中推理 510。两份网格和形态键逐项保持，所有专用进程退出。独立复验了 1,814 份封存原件，共 1,107,164,007 字节。交付提交 `37dce0a9bdd0f9fd602353f7258cf8ad8e906175`，受测产品 `d97baaebf2398c9a0d1c40da42271f50a811ce0e`。056 采用范围为隔离研究中的同机存稿交图，正式桌面仍运行 006。055 的四个旧看图任务依旧记录为缺交图，本次样本不足以推断普遍提速。[封存原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056/RAW_INVENTORY.json) · [核对程序](../verification/m6_user_openable_originals_056_review/review056.py)

**下轮回到“这块皮肤的哪个位置变了”。** 055 的三个历史会话涉及轻微和轻档两种稿件。模型请求两稿的逐点变化时，原版一次、新说明版两次在计算前被拒。三次后续请求都只去掉了逐点选项，随后读到了汇总。056 的混合题成功用了汇总。已有算法在一次计算中得到了每个有效位置的值，只公开中心和一个需要复看的位置。057 将检验模型能否按需读到指定位置的依据，同时识别相邻哪个位置缺少依据。新的几何笔触留到观察能给出可操作依据之后再决定。[055 原验收](M6_PLUGIN_REFINE_PAIRED_REVIEW_ENTRY_055_REVIEW.md) · [057 有界实施方案](M6_PLUGIN_REFINE_PAIRED_POINT_DETAIL_057_TASK.md)
