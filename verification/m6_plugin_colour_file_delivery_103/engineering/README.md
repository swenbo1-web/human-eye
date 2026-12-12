# 103 普通 Blender 交付验收

规划提交 `2168fa7b7ac9cef983a89b9b80b70b6af652a730`。实测候选为 `44c9035ea0961526dd1de1f2012d684bcf97afce`。旧产品 `d7d28cba91a62028533f7d145571360552fa2724` 的历史收发单列。这里统计工程操作者的真实普通 GUI 和生产 stdio，App 及自然题另计。

## 两份工程交件

|角色|登记原件|实稿试后|独立重开文件|
|---|---|---|---|
|Artec|[正脸](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/eecde37050f7ae2c6caaa1b0b93147c12d8d1c7f31da6f414282d290d2e7a78f/front.png) · [斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/eecde37050f7ae2c6caaa1b0b93147c12d8d1c7f31da6f414282d290d2e7a78f/oblique.png)|[正脸](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/39827123813e7df7d6bf4a18bb0ff6a0ccd903a1484e70688e6e017e01bc92be/front-preview.png) · [斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/39827123813e7df7d6bf4a18bb0ff6a0ccd903a1484e70688e6e017e01bc92be/target-angle-preview.png)|[Blender](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_save_001/texture/delivery/lift-colour-c4f9c4e7d933c401a17fea61.blend)|
|Lee|[正脸](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/a44f3f8606db41a32f8a570a1441750de18583cb8944ecf0606b789f51af90a0/front.png) · [斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/a44f3f8606db41a32f8a570a1441750de18583cb8944ecf0606b789f51af90a0/oblique.png)|[正脸](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/a398b0f0952f5e51e9038a364cd1364dbe585b0d8903b327ed8d0b5205297bd8/front-preview.png) · [斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/a398b0f0952f5e51e9038a364cd1364dbe585b0d8903b327ed8d0b5205297bd8/target-angle-preview.png)|[Blender](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/b_lee_001/texture/delivery/lift-colour-7212f33f6dc82dddeee35663.blend)|

[七个工程窗口原始核对](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/ORDINARY_103_FINAL.json) 的 SHA-256 为 `a11e0f13fb0312bcfecea332d9ff5393a6ec5a7700572acde03d03447b195052`。每个窗口在本轮 `engineering/<代号>/texture` 下有实际服务的 `production/TX.jsonl`、`production/RX.jsonl`、`*_CLOCK.json`、各动作的原始请求回执、文件事件和资源退出证据。

两场先各取两张图库原图，按真实历史原请求选择框，再实际执行授权内的试笔、四图取回、审阅和保留，随后额外核验一次并重复原提交。Artec 框 [960,530,1040,610)，来自 102 的 1357e946。Lee 框 [970,570,1060,642)，来自 101 的 3b853ceb。历史输入身份、独立复制和两次实际请求位置见 [原件登记](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/inputs/INDEPENDENT.json)。两份生产入口配置与历史实际会话的相机、来源字节、许可一致。原始场景、原生网格、图库和贴图共 20 份独立副本，以完整字节重新读取核对。

两场前六次普通请求实收的 2 张登记原图、3 张对照图、4 张审阅图均逐张匹配各自过去的实际服务回执。原图与同角度的修前重渲共 4 对可逐像素相等，4 对均文件字节不同。新五件中的两个原图链接均指本场的登记字节。修后两链接都来自所选试稿。四图的顺序、全部摘要、试稿和审核凭据、产品绑定的登记签名、保留操作和独立重开结果全部复算。没有从单张图摘要推断属于哪个稿件。

- Artec 恢复 194 个纹素，保留 3 个不确定位置。原光正面框外变化 29 像素，均靠近参照。
- Lee 恢复 195 个，保留 2 个不确定位置。原光正面框外变化 363 像素，均靠近参照。
- 两份的逐纹素集合、实际双视读数、保存件几何与颜色交付字段均与历史一致。独立冷核原生层、启闭与同光重渲另见 `fixture/E_save_001`、`fixture/E_lee_001` 和 `fixture/E_revert_001`。

## 普通实测和负控

|代号|操作|业务数|整窗秒|结论|
|---|---|---:|---:|---|
|b_save_001|Artec 保留|8|125.872|保存、verify 和重复提交均给出同一五件|
|b_lee_001|Lee 保留|8|63.140|同上|
|b_strict_001|Artec 严格|6|81.171|复读后旧票拒绝，严格写前停止，额度尚在，重读图库仍为登记原件|
|b_revert_001|Artec 撤回|12|150.902|另一场同源和另一角色各发错审阅、错试稿、错会话，六次拒绝后实稿保持，原入口撤回逐项复原|
|b_discard_001|Lee 丢回包|8|69.944|客户端在真实收到 11,648 字节后丢弃提交响应，按原操作身份核验和重发均读到唯一保存件|
|b_overwrite_001|Artec 覆写|10|146.458|本场独立正脸登记交付图改写后，核验与原提交均报 incomplete，链接为空|
|b_missing_001|Lee 缺图|10|60.340|本场已交付的修后斜侧图移走后，核验与原提交均报 incomplete，链接为空|

两次用户文件变动分别使用新的真实保留会话。在确认文件位于本场目录、文件号与其他保留文件不同且硬链接数为 1 后才操作。Artec 测试把该会话的公开原图原位改写为同场、同 RGB、不同字节的修前重渲。实际同一文件号下长度从 3,039,393 变为 3,038,933 字节。Lee 测试仅将本场修后斜侧移至控制目录保存。两次各核 55 件其他文件，覆盖两态本轮输入、同源另一场交件、本场内部 PNG、实稿及快照。操作后和每次复读后均未波及这些文件，未覆盖用户自己的改动，也未产生第二份 Blender 稿。两次原件备份保留在各自 `user_original_copy.png`。这两场变动后的旧链接不能算当前完整交付。

## 传输和磁盘

正例各六次业务的原始收发总量为 Artec 1,979 / 34,134,063 字节、Lee 1,973 / 36,598,350 字节。以下是服务原始请求开始到读到整帧的秒数。包含前六次后的两次额外身份验证。

|业务|Artec|Lee|
|---|---:|---:|
|图库|3.042|0.747|
|中性比较|50.863|29.581|
|显式试笔|40.803|23.413|
|同稿四图|3.626|1.094|
|审阅|3.099|0.402|
|保存与核验|9.083|2.049|
|复取核验|0.191|0.123|
|同身份重发提交|0.621|0.175|

保存响应内两份核验子进程各耗时 5.017 / 1.532 秒。五件文件检查各耗时 16.46 / 16.99 毫秒，已包含在原响应内。两种保护条件在普通正文的结束字符由历史 11,610 / 11,722 变为 2,201 / 2,209。登记原图与保留未知位置的说明至 3,505 / 3,509 字符完整，保存时五件集中目录至 1,268 / 1,263 字符完整。此处只核普通服务的完整 UTF-8 解码正文，实际模型收到多少由 App 另验。

两次正例的 12 张独立公开 PNG 各占逻辑字节 32,854,335 / 35,141,040，分为 2 张登记、6 张对照和 4 张同稿审阅。保留、复取及重复提交不另传图。复读核验和重复提交均无新文件、移除或原件改写。完整交付目录在测试期间各净增 333,178,584 / 107,548,615 逻辑字节，含内部可再生快照、校验材料和可编辑件。未测磁盘分配单元。

七窗累计 62 条业务，发送 21,103 字节、接收 251,322,227 字节，按实际换行计，初始化与清单另留。七窗并发整窗时间合计 697.826 秒。并发负荷影响各次耗时，不能将其作为自然题用户耗时。80 张已发布 PNG 记录逐件核实，其中两件后续有意改变，按原备份与移出的原件分别复开。七个自有 GUI、服务及其端口均已退出和释放。

主正例采样工作集峰值分别为 2,569,162,752 / 1,079,697,408 字节，按旧采样器约每 100 毫秒记录 GUI、服务和子进程。唯独 b_overwrite_001 的旧 PPID 枚举误计了本窗口存在前已启动的进程，原值 12,851,187,712 字节不可归属，最终账本置为未测，见 [进程时间核查](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/RSS_OUTSIDE_PRIOR.json)。原始 [初版账本](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/ORDINARY_103.json) 保留。

首次离线核账将两次操作员的主动改图计入了下一次核验，见 [首失败记录](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/AUDIT_FAILURE_001.json)。已按文件号、路径和实际字节变化逐一拆分用户操作。内存附注首次离线复算另有一次同名局部变量错误，修正后沿用同一批收发。无现场重投。

## 重放

在原实施树使用工具 Python，带 `-B` 执行本目录脚本。先读 `stage103.py` 与输入清单。脚本会验证独立副本，遇副本已存在时只校验，不写历史原件。以 `audit103.py --output D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/LOCAL_REPLAY.json` 可离线核账，选未存在目标文件。须保留公开文件身份与登记副本。若已清理可再生副本，按源清单重建时物理文件号可能变化。

如确需新实机工程复现，使用 `ordinary103.py <新目录名> <动作> --commit 44c9035ea0961526dd1de1f2012d684bcf97afce --product product_B`。动作分别为 save、strict、revert、discard、overwrite、missing，Lee 需加 `--branch lee`。错配和用户改图控制依赖既有独立保留件，`--peer` 取相同来源的普通保留代号。不得对旧目录重发或将用户文件作为测试目标。
