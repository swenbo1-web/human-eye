# 第 103 轮　底色原图、同稿修后图与可编辑文件

M6-PLUGIN-COLOUR-FILE-DELIVERY-103，隔离实施树 codex/m6-model-selection-001。父提交 `1cf4811c69daee5e78b5b779f8bee816ba5b8e23`，规划 `2168fa7b7ac9cef983a89b9b80b70b6af652a730`，旧普通产品 A `d7d28cba91a62028533f7d145571360552fa2724`，实测 B `44c9035ea0961526dd1de1f2012d684bcf97afce`。产品差异限于原有底色路径的四个 Python 文件。受控纹理、原照、两稿与本机日志留在 [103 原件根目录](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103)。

## 交付判据

五件依次为本次登记的正面原文件、斜侧原文件、已审稿的正面修后图、斜侧修后图、独立 Blender 核验通过的同一可编辑稿。服务知道登记文件。题目附件由外部逐一核对，实际发给模型的 PNG、模型明确选择和用户在回答里能打开的链接也各自核验。判断原件使用会话内公开文件身份和完整 SHA-256，另核 RGB。两个实物上，登记文件与看稿时同机位的修前图分别逐像素相同，PNG 字节均不同。

- 普通图库、比较三态、看稿四图分开登记。只在合法交付根中排他新建独立 PNG，连同发布记录绑定会话、登记文件与材质、机位、现场状态、角色和稿件。复用时核摘要、文件身份、修改时间及单一链接。中断残留、文件消失、替换或别名保留现场。未尝试修改历史文件或补全历史硬链接。
- 原审核、另存与独立核验流程保持。交付检查还要与原操作、选择和审核凭据一致。通过时回包首部给出同一组五条路径。已写盘但缺图或核验失败时，保留实际磁盘状态，完整交付清单为空。同操作复读不重画、不重存。没有让工具声称看见用户附件。图像清理和原权限仍沿用。
- 公开图文件是用户可改的独立副本。核验仅说明检查当时的状态，不保证之后不会被用户修改，也不防范能够任意重写原始登记、内部回执和发布记录的本机进程。

## 原始问题与成本

[历史复算方法](history/README.md) · [历史收件与临时副本收据](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/history/history_002/SUMMARY.json) · [历史文件复开](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/history/REOPEN.json)

|已封存旧会话|五件到位|六次业务回复 B|9 张 PNG 合计 B|A 在副本发布 12 个文件名的首次／复读毫秒|
|---|---:|---:|---:|---:|
|102 Artec 普通 1357e946|3/5|34,129,165|25,544,279|109.90 / 109.66|
|101 Lee 普通 061283f9|5/5|36,593,769|27,394,403|114.83 / 111.57|
|101 Lee 明确偏好 3b853ceb|3/5|36,593,765|27,394,403|123.28 / 116.91|

历史三场均收两张图库、三张比较、四张看稿图。按实际执行与 wait 续帧核验，102 比较原文 31,377 字符，实到 20,023 字符，严格条件被截断。两份 Lee 比较完整。6/6 旧图库路径与登记源共用文件，两个 Lee 会话还跨场共用。仅在全新的独立副本上重放 A，首次发布每组新增 12 个名称、零独立图片载荷，第二次全复用。改公开图库会同时改源及另一交付，改看稿图也会改内部净图。旧封存原图在本轮仍是只读历史引用，不应用作就地改写目标。

## 普通插件、真实 App 与独立重开

[七个普通窗口及工程五件原链](engineering/README.md) · [逐笔首部、原始收发和内存](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/ORDINARY_103_FINAL.json) · [故障注入](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/intake/FAULTS_001.json) · [正式资格](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/QUALIFICATION.json)

两份原框真实试笔在原光、许可和机位下分别恢复 Artec 194/197、Lee 195/197，保持原 3、2 个未改位置。另起独立 Blender 核对整张贴图、保护、归属面、可开关层、几何、材质与两视重渲，和已验存件一致。取回的同稿修前与修后四张图逐一对应，首六次业务的九张 PNG 对照原件逐字节相同。图库复读和严格停手不生成虚假交件。两组登记原件和修后对照的身份分开。

|工程场次|普通窗口秒|峰值工作集 B|首次新增独立公开 PNG 逻辑 B|保存时检查五件毫秒|额外核验／复读提交毫秒|
|---|---:|---:|---:|---:|---:|
|Artec|125.872|2,569,162,752|32,854,335|16.46|190.9 / 621.0|
|Lee|63.140|1,079,697,408|35,141,040|16.99|123.1 / 175.0|

两次复读均不新增 PNG、试笔或存件。表中旧版是旧回包及隔离发布重放，新版是此次完整场景，不能据此推断调用提速。7 窗 62 笔，发送 21,103 B，接收 251,322,227 B，逐窗时长相加 697.826 秒，有并行重叠。覆写窗口原采样还收录早于本轮的进程，无法给出可信峰值。旧稿、错会话、另一角色和同源他稿共六次错用凭据被拒，随后精确撤回。严格控制有保存权限，在落笔前停手。丢弃首次提交回包后，核验与相同提交只读回同一保存件。另两格分别原位换成等像素不同字节的公开图、移走一份修后图，两个动作之后的核验与重复提交均显示不完整。每格另 55 个文件保持，用户动作未被覆盖。

补充验证用真实保存回执和产品函数，错误可执行文件摘要下实际核验返回已存、未验证。换审核、登记、相机、角色、路径及缺证等 12 个控制均没有完整链接。临时目录独立测试硬链接、等字节替换、缺图、缺记录、额外硬链接和截断记录，均不覆盖原有内容。这些是服务级测试，未增加天然用户会话。

3/3 真实 App 预飞通过，实际业务分别为 Lee 7 次、Artec 7 次和 Artec 严格 3 次，零模型消息，分窗 68.773、136.757、72.107 秒。两份 App 保留件也独立冷开验证，严格控制保持原态。三份可见目录一致，文件系统沙箱只读，现场写权限由隔离服务单独核对。普通比较中保护条件末尾提前到第 2,201 / 2,209 字符，原件角色、实测及未知均在前 10,000 字符内。完整明细仍在原始回执中。

## 两份自然请求的实物

以下十个路径全部取自对应模型的最终答复，每条均与该会话核验清单逐一对应。原操作后没有替模型补图、补存或改写答复。点第一列可看原答。

|实际终答|最初正面|最初斜侧|同稿正面|同稿斜侧|Blender|
|---|---|---|---|---|---|
|[Artec 普通](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/7a724b82/turn_1/FINAL.txt)|[原正面](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/7a724b82/delivery/open_local_refine_colour_images/953c3fdd1f4890d03b141b1c23d8f5e39b720a5760ab6a3baa4c77d69f128dd8/front.png)|[原斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/7a724b82/delivery/open_local_refine_colour_images/953c3fdd1f4890d03b141b1c23d8f5e39b720a5760ab6a3baa4c77d69f128dd8/oblique.png)|[修后正面](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/7a724b82/delivery/open_local_refine_colour_images/92e066613e9b6f96ab2e4adca25d3b4baf9ddba833d308d090f0bff25baca857/front-preview.png)|[修后斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/7a724b82/delivery/open_local_refine_colour_images/92e066613e9b6f96ab2e4adca25d3b4baf9ddba833d308d090f0bff25baca857/target-angle-preview.png)|[可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/7a724b82/delivery/lift-colour-a25eb4897f76c0c2f7242ad6.blend)|
|[Lee 明确偏好](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/d7238815/turn_1/FINAL.txt)|[原正面](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/d7238815/delivery/open_local_refine_colour_images/b74a31e094b7f9cadca3847faadb6bc94a27f69c0d3f4cc9051f2f17059fb61f/front.png)|[原斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/d7238815/delivery/open_local_refine_colour_images/b74a31e094b7f9cadca3847faadb6bc94a27f69c0d3f4cc9051f2f17059fb61f/oblique.png)|[修后正面](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/d7238815/delivery/open_local_refine_colour_images/76b4e4bd08f6c4c7b3d7c1ae539a1e25205e902531b9d0b4c4dce057a669f0fc/front-preview.png)|[修后斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/d7238815/delivery/open_local_refine_colour_images/76b4e4bd08f6c4c7b3d7c1ae539a1e25205e902531b9d0b4c4dce057a669f0fc/target-angle-preview.png)|[可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/d7238815/delivery/lift-colour-097dc0039584d888ae0bfe29.blend)|

[原题、原图和权限](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/INPUT_FROZEN.json) · [按原始输入帧复算](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/intake/CLIENT_READBACK.json) · [Artec 续帧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/7a724b82/ACTUAL_INPUT_WITH_WAIT.json) · [Lee 续帧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/d7238815/ACTUAL_INPUT_WITH_WAIT.json)

两题各发一次，Sol medium 独立会话，每题限 18 笔、480 秒和一次试笔。两题均实际准入、转发、返回 6/6。用户首问各两张附件的真实输入与登记文件逐字节相同，各自为独立副本。每题随后依次收到图库两图、比较三图、试笔、同稿四图、审核与提交核验，共 9/9 张业务图片和 6/6 份完整原文。两场均由模型选择保护周边材质并要求画面接近参照，实看同稿后明确提交。没有额外业务、重复传图或为交付另作重渲。

|从实际发题计秒|Artec 7a724b82|Lee d7238815|
|---|---:|---:|
|首次实际工具请求|18.154|32.750|
|图库原图到达|21.181|33.535|
|收到完整比较|82.159|72.495|
|试笔结果到达|147.141|108.854|
|看稿四图到达|175.860|123.458|
|发起审核|196.353|155.717|
|明确提交|216.370|188.195|
|首份完整交件到达|223.873|189.926|
|首次最终答复／回合结束|252.449 / 252.704|235.513 / 235.791|
|含启停整格|271.550|242.391|
|六笔服务往返之和|98.993|46.762|

Artec 的比较与试笔分别由执行单元 3 和 4 的 wait 返回。初次输出仅有运行中提示，关联原线程、原回合、原调用及实际唤醒帧后才计收。比较正文分别为 32,077、30,471 字符，两个保护条件、实测量、未证部分与文件角色都完整入模。看稿四图在原始 RX.jsonl 的对应偏移为 30,305,032、32,256,621。两场的核验五件均进入真实输入，终答均给全五条路径。核验包含文件字节、实际链接目标及解析后的 PNG 像素，未实测用户本人点击或其屏幕显示。

|实际选框，左上含右下不含|恢复纹素|正面、斜侧变化像素|正面框外改变|正面、斜侧仍与参照不同|
|---|---:|---:|---:|---:|
|Artec (930,500) 至 (1080,660)|194 / 197|220、241|22|5、5|
|Lee (965,570) 至 (1065,645)|195 / 197|2,996、3,296|363|41、44|

本表是两份正式格的原光读数，未使用工程旧框代替模型的选框。所有变化像素均仅向参照靠近，最大通道误差增量 0，原来相等而改变的像素 0。材质的编辑范围与反弹光造成的画面变化分计。Lee 正面框外仍有 7 个与参照不同的像素，最大通道差 4/255。两个回答都交代了未改的纹素，未把未证位置算作修好。

两场生产 stdio 完整输入／输出日志为 6,350 / 34,220,061 B 和 6,350 / 36,684,407 B。工具图片净载荷 25,544,279 / 27,394,403 B，和同源旧题相同。每场独立公开 12 张 PNG，总计 67,995,375 B，涉及原两图、比较正斜各三态和看稿四图。两场输入各 390,886 / 322,898，缓存各 332,160 / 249,600，输出各 2,303 / 2,262，含推理 376 / 223。合计输入 713,784，缓存 581,760，输出 4,565，含推理 599。已有订阅不显示本轮货币账单，未接入其他付费服务。两场未单独采样整个 App 进程树的峰值。

## 实物复查与异常

[Artec 独立核验](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/fixture/S01_001/COLD_CHECK.json) · [Artec 逐件归属](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/fixture/S01_001/LINKS.json) · [Lee 独立核验](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/fixture/S02_001/COLD_CHECK.json) · [Lee 逐件归属](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/fixture/S02_001/LINKS.json)

在两场正式会话退出后，从用户实际收到的文件另开独立 Blender。冷核进程各耗 44.072 / 35.395 秒，工作集峰值 1,534,951,424 / 481,177,600 B，单列在用户等待之外。两次均检查启用、关闭、恢复后的原生状态及真实渲染。与同源旧实稿相比，全贴图每一处的动作、面归属、原来未动的纹素、材质、几何、可编辑图层及实际 RGB 均吻合。两场正面框外在零反弹和单独底色下均有 0 个变化像素。修复后的两个原文件取自审定试稿本身，重渲只拿来验像素。

失败保存在各自原始目录。首次历史重放发现旧展开源码已回收，改从固定 Git 对象按归档摘要恢复。历史读取程序修正了路径键及分隔符。独立评分第一次在只读数组上赋值，留有隔离重放记录，改在副本计算。工程核账拆出了主动覆盖和移图的时段，采样归属问题单列。正式评分初版按核验动作读取提交回执，缺顶层 verified 而中断。已改读 commit 所带的 verification 并与同一操作绑定，原始错误位置和脚本摘要见 [记录](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/intake/SCORE_LINK_001_FAILURE.json)。没有重投或改动任何业务回包。

## 保留与复查

- 采纳本次隔离交付实现供独立复核。历史三场分数不变，本轮两场各覆盖一个冻结的问题。没有同期自然题速度对照，不据此推论其他任务的成功率或速度。未发布、改正式环境、远端推送或训练。
- 使用 Artec Group inc. 的 [Face](https://www.artec3d.com/3d-models/face) 和 Lee Perry-Smith / Infinite-Realities 的原扫描，均按 [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) 署名。本次在原有受控变色副本上做底色恢复、分层另存与同机位渲染。
- 在本目录用原环境运行 `python -B history/recheck103.py` 和 `python -B consumer/readback103.py` 核历史与正式帧。用 `python -B seal103.py` 验所有保留件。[证据入口](EVIDENCE.json) 包含原始清单和主要文件的摘要。普通窗口的复现条件详见工程说明。真实 App 以 `consumer/app103.py` 绑定固定输入、原始题文、三笔预检和两格投递身份。正式投递已结束。
- 仅清理 103 独立根目录下经逐件核对的可再生内容。[冻结清理清单](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/cleanup_103_receipts/PLAN_001.json) 摘要 `534565cf420caca6ee739efb43df3474710ed9b0ff472920e6e16af859025a60`。清前 2,218 件、4,423,879,340 B。移除 328 件、680,752,654 B，保留 1,890 件、3,743,126,686 B，不含清理收据和最终清单。此前 A 回放一次性副本按名清除 223,460,746 B，按独立身份为 103,135,159 B。B 服务级故障副本按名清除 22,926,321 B，按独立身份为 16,376,129 B。三段按文件名合计减少 927,139,721 B 逻辑大小，不折算分配簇或实际空闲空间。

- [清理后独立冷开和进程回收](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/cleanup_103_receipts/CLEANUP_RESULT.json) 与 [方法](fixture/README.md) 可复查实际删除及保留件。复开用时 72.666 秒，502 张 PNG、46 次 Blender 和另外 157 件共 705 件，含两次答复的 10 条真实链接。12 个现场与端口、91 个原进程身份、46 次重开进程均已收回。清后复算本轮两场原件与历史三场通过。最终 [完整清单](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/RAW_INVENTORY.json) 另含原始清理收据及复开日志。
