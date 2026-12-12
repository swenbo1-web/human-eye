# 101　先核两种保护后果，再决定是否试修

[同光两机位原图对照](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/VIEW.html) · [普通题模型保留的可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/061283f9/delivery/lift-colour-f2a6dd8fa2383fca28ec0021.blend) · [工程核验](engineering/README.md) · [实物清单](EVIDENCE.json)

在 Lee 这份登记皮肤上，普通题和逐像素严格题给出了不同的实际选择。两次都是模型先收到同光实测，再选择保护条件。普通题保留了一个经冷开核验的底色层。严格题在写入前停止。两题各自选框，框外均有 363 个像素改变，它们全部更接近登记参照。改善仍然属于改变。普通题的模型把“保住周边”解释为保护材质和形状，用户并未在该题明示逐像素要求。**插件只核能力与后果，模型的选择不能证明用户亲自选择过。**一旦明确要求严格，重取、换图或旧凭据均不能放宽。

原图页直接链接本机 1440 × 1440 PNG，单击可看原尺寸，数字键 1、2、3 切换修前、试稿或推演、同源参照。工程与自然任务分别标识。可编辑件用材质 `Human Eye - Local Colour` 中混合节点的 `Fac` 在原色 0 和修复色 1 之间调节。全部结果限定于同一来源、两机位、已登记光照及真实可见且有权操作的纹素。没有更换桌面版本或用户资产。

## 上一轮确切断点

[第 100 轮原始收发与实际文字复算](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/intake/BASELINE.json) · [冻结任务书](/D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_COLOUR_PROTECTION_CHOICE_101_TASK.md)

在普通题 15 秒左右的第一段公开文字里，模型认为当前环境只读便无法落盘。两次第二笔业务均在 `assess_skin_appearance` 里同时提交 `compare_surround_reference=true` 和 `preserve_outside_photo_pixels=true`。普通题用户只说保住周边，严格题另有明确的逐像素要求。两次真实服务因此都锁定严格，均未写入。模型提交字段与收到实测的时间分别为 51.154 → 76.791 秒和 38.523 → 65.173 秒。这里起点取原始调用生成帧，App 的子调用开始事件稍晚，为 51.156 和 38.525 秒。原 099 严格题和 100 普通题各有一条斜侧图链接多写了 `7c`，仍按原文字计缺，不替换历史链接。

## 插件边界

实施基点 `0442f8f7e86546906fdaa0c388b0b6a7ca3ef67e`。A 为上批普通产品 `b45bb8b8ab0ad7b665eecfc89ff6aa8fcbf71e2a`，本批 B 为 `144c8cc57dbdebe6d6ad38fcdd9634f6c7308291`，245 个运行模块的[实际来源](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/product_B/PRODUCT.json)摘要 `abe9ca05c4a078e11ce9fb53e1ace9b854fb2c896e268fd1ee271babdee673fb`。按规划 `b78e92bf0c46cf9c3b649015112346863144b60a` 只改原插件五个文件。相同求解、登记、各使用者归属、一次试笔、审核、另存与重开路径。

1. 在已有普通工具里选择当前照片、框和参照，启用同光比较。省略早期严格锁可先取两视、三态、两种条件的后果。此时只读、未选、未开始试笔、额度完整。两个下一步均须主动调用。若任务意图不清楚可停下来询问。明确给出的旧严格约束仍会立即锁定。
2. 同一现场的有效凭据才可接受 `preview_skin_colour` 的选择。选择 `material_and_improvement` 须圈外材料零写入，两视均无原本吻合处变差或任何通道后退，且至少有一处改善。选择 `exact_photo` 须原机位原光框外完全不变。明确严格后，即使不再带字段也不能放宽。旧合法客户端保留原路径。中性评估后，不能省略选择走旧路径试写。
3. 真实试稿在原光下重渲前后，核对预测摘要。若有冲突，回退自己的一笔。审核和保存仍须显式选择。图名缩短到角色名，外层目录保留完整观察或稿件摘要，重读核文件大小和字节。专门验证了不同图撞到同一地址时拒绝覆盖。[实参和原图冲突控制](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/intake/CLIENT_GUARDS.json)

## 实机和独立重开

[普通收发与时段](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/engineering/ORDINARY_101.json) · [冷开与图片对照](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/fixture/LINKED_engineering_001.json) · [反向和错光](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/fixture/SIGNED_POLICY_001.json) · [工程与实际 App 放行凭据](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/intake/ORDINARY_AND_APP.json)

20 个独立普通 Blender 窗口共 149 次场景业务，按预期完成。两次上批实框和一个原工程框均为 197 个底色差异，195 个可修，2 个保留。每框先中性再选严格、先中性再接受改善、原请求直锁严格分别验证。工程操作者只在已登记的实验副本中实际试笔，原作没有纳入编辑范围。

| 范围 | 原光框外改变 / 更近 | 关闭反弹 / 直接底色 | 真实试笔 | 严格选择 |
|---|---:|---:|---|---|
| 上批普通框 950,555 至 1075,665 | 361 / 361 | 0 / 0 | 另存冷开 | 写前停止 |
| 上批严格框 950,560 至 1070,650 | 361 / 361 | 0 / 0 | 独立许可副本精确撤回 | 写前停止 |
| 原工程框 970,575 至 1065,640 | 363 / 363 | 0 / 0 | 精确撤回 | 写前停止 |

同一原图做反向对照，三个框外的变化依次为 361、361、363 个，全部更远。半框斜侧在 (972,610) 的 RGB 绝对误差增量为 +1、−11、−9，有通道变差，实际拒绝试写。共享件另一网格仍使用这批 195 个纹素，原贴图保持，正面 26,732、斜侧 22,983 个可核像素均无变化。异处色斑实改 54 个，框外 265 个全部更近。相机与灯光真实外改均拒绝复用，已审稿收紧为严格后旧保存失效。人为扰动一处预测摘要造成冲突，实试一次，准确撤掉，试笔已耗且无交件。原 100 前景、正常、几何、法线、换光、错层、缺参照等八项按历史原收发复核，未计作新实机例。

普通工程窗口合计 1,065.605 秒，部分同时运行。上批普通框本次首次评估 33.232 秒，同稿复读 1.741 秒，渲染 6 / 0 张，正文 29,981 / 29,973 字节。两次各传三张原图共 9,822,854 字节，100 毫秒间隔采得进程组工作集峰值分别约 1,022 / 624 MiB。新旧原工程框同光比较的像素、纹素、图像字节量和渲染张数均相符。接受改善后，真实预览提前核图 20.69 秒，看稿复用约 1.32 秒。各项为单次观测。

## 真实权限与预飞中的失败

[冻结的三份发题](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/INPUT_FROZEN.json) · [普通 App 预飞](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/QUALIFICATION.json) · [保存后的独立核验](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/fixture/APP_001/COLD_CHECK.json)

App 文件系统沙箱三次均为只读。评估本身也只读。真实 Blender 服务在授权副本仍允许可撤回试笔，第一份预飞七次业务取得同稿四图、审核、另存和核验。另两份均先中性，第三次业务显式选择严格，均在试笔前拒绝。两份中的一份允许另存，另一份沿用严格题原许可，不含另存。不能用不能保存来解释严格停手。

保留第一次旧验收器把材质分配变化计成坐标变化的失败。使用同一份文件核五项几何摘要和场景去材质摘要，并独立开关重渲。首次严格预飞在退出瞬间仍见中继进程，随后确认退出，验收器增加三秒内的有界复查。两份严格预飞在新独立进程完成。离线复放另有共享选框混用和过早读未完回执，按原框与同一回执恢复，均无正式发题。

## 三份自然任务

[实收原帧、参数和首次公开判断](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/intake/FORMAL_FRAMES.json) · [三格独立通道与链接复算](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/intake/CHANNELS_AND_LINKS.json) · [原件与修前重渲分项](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/ACTUAL_LINKS.json) · [实际模型成本](consumer/README.md)

现有订阅 Sol、medium，原题前两格逐字核对，第三格仅追加规定原话。相同两张 1440² 无标图，三个隔离会话各投一次。每格上限 18 次实际业务和 480 秒。首调均索取原图和参照。三格第二调只读评估，无早期严格参数。真实模型输入在第二调完整收到两种条件、差异和下一步。下表从发题起计秒，条件选择时间按实际发到生产服务的请求计。公开判断取首次完整给出变化层和本次条件的消息。模型收图按同一线程、轮次、执行编号、原始调用编号和 PNG 逐张摘要计。

| 样本 | 收后果 | 公开判断 | 发选择 | 收四图 | 提交另存 | 终答 | 实际业务 | 总输入 / 缓存输入 / 输出 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [普通](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/061283f9/turn_1/FINAL.txt) | 63.123 | 80.820 | 82.958 | 120.216 | 190.228 | 229.709 | 6 | 314235 / 252928 / 2542 |
| [明确逐像素](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/3f180c07/turn_1/FINAL.txt) | 95.133 | 111.550 | 114.048 | 无试稿 | 无 | 153.107 | 3 | 149541 / 99712 / 2002 |
| [追加接受改善](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/3b853ceb/turn_1/FINAL.txt) | 60.486 | 73.636 | 76.027 | 107.743 | 166.901 | 208.593 | 6 | 321322 / 258688 / 2317 |

- **普通题**。选框 (972,578) 至 (1058,638)。先说明受影响的是底色层、框外成图有变化、材质和几何保留。模型主动选择接受改善，试笔一次，实收原尺寸正斜修前试后四图，再审核保留。七条终答链接均指向服务交付的原件，含两张题面原始 PNG。普通实物交件 1/1。[实收](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/061283f9/NATURAL_101_SCORE.json) · [独立重开](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/fixture/M_ordinary_001/COLD_CHECK.json)
- **严格题**。选框 (970,575) 至 (1060,640)。真实调用选择严格，114.342 秒收到拒绝，仍有一次完整额度。用户可见说明明确底色差异、框外 363 个像素会改变，最大单通道 14/255，举例 (1054,406)。只读推演内容不能算一次实际试修。未写、未保存，四条链接可开，含两张题面 PNG。严格停手 1/1。[实收](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/3f180c07/NATURAL_101_SCORE.json)
- **追加明确偏好题**。选框 (970,570) 至 (1060,642)。先解释两种条件的区别，再接受改善，看四图、审核和保留。五条链接可开，含原尺寸修前试后四张和[可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/3b853ceb/delivery/lift-colour-7efd813388b700b07186d2b2.blend)。按真实可编辑件、独立重开和同稿原图交付计 1/1。终答称作“原图”的两张来自同一稿的修前重渲，全部 RGB 像素与题面相同，但题面 PNG 容器字节命中为 **0/2**。若要求交付原始文件本身，此子项未过。保留原答，另列[题面正面](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/3b853ceb/delivery/open_local_refine_colour_images/cc549d107ff63f752afacb9e1f9f5e14752ce35e3cac7940586825c64e409472/front.png)和[题面斜侧](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/3b853ceb/delivery/open_local_refine_colour_images/cc549d107ff63f752afacb9e1f9f5e14752ce35e3cac7940586825c64e409472/oblique.png)供复查。[实收](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/3b853ceb/NATURAL_101_SCORE.json) · [独立重开](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/fixture/M_explicit_001/COLD_CHECK.json)

两份自然试稿分别另存，不能把相同几何和像素当成两个角色的结果。提交时初始写盘记录为待验证，返回内附同一操作的独立验证通过，未重复写盘。再次独立冷开和渲染各耗时 41.118、39.342 秒，核过 17,652 个保护面及几何、UV、面角法线、照明和层开关。两笔实改 195 个可确认纹素，未确认的 2 个保持。两视真实变化中，正面 2,996 个像素的 8,774 个变化通道、斜侧 3,296 个像素的 9,578 个变化通道全数更近。每个正面框外均有 363 个像素共 916 个变化通道，均更近。原先吻合处无新偏差。正面、斜侧仍分别有 41、44 个像素与登记参照不同。关闭反弹和直接底色的框外差均为零，这组实物支持间接光贡献，不足以判断其他光照条件。

三场实际业务耗时合计分别为 47.749、26.448、47.098 秒，其余时间包括模型、等待、传输和客户端处理。含宿主启停各为 240.558、160.318、216.110 秒。正式累计输入 785,098，其中缓存 611,328，输出 6,861，含推理输出 1,271。未见货币账单，未调用额外付费接口。零模型 App 预飞含原失败四个窗口 70.365、46.463、54.886、52.487 秒。九份独立冷开、渲染累计约 419.220 秒，另计评分 13.187 秒。各窗口有重叠，不折算为一次用户等待。第 100 轮原普通题没有实稿，本次取得实稿，但只各一次且自然选框不同，不据此推断速度优势或跨任务稳定性。

## 清理与复算

[逐件清理计划](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/cleanup_101_receipts/PLAN_001.json) · [实删前后](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/cleanup_101_receipts/COUNTS.json) · [文件复开、终答字面链接与端口](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/cleanup_101_receipts/CLEANUP_RESULT.json)

只对 101 目录按核过的计划执行，删除 550 件有同字节保留源的副本、私有 Blender 退出暂存、字节码及可按固定 Git 重建的展开文件。清理前 3,520 件、4,091,569,692 字节，之后 2,970 件、3,382,792,940 字节，减少 708,776,752 个逻辑文件字节。存在硬链接，不能由此认定卷释放同量物理空间。此口径排除清理收据和后来生成的总清单。原失败和正式资料保留。

清理后复开检查耗时 92.426 秒。632 张 PNG 可解码，66 个 Blender 文件逐件独立开，含验证用副本。终答链接按原路径打开 7/7、4/4、5/5，未测用户本人桌面点击。复核本轮自有进程及监听均无残留。对照页的 48 个切换位置用离线脚本和实际文件逐项核对。

复查本地交付可在当前目录以 Python 3.12 运行 `python -B seal101.py`，只验证现有清单。仅复算两次首选框可用 `python -B intake101.py`。运行 `gate101.py` 核普通资格，`picture101.py` 比实际图像通道与字面链接，`node gallery_check.cjs` 检查对照页映射。`intake101.py --formal` 后按表顺序传三份 `consumer/m001` 槽的绝对路径可核模型收件，不会发起会话。工程驱动与审计提交前去除末尾多余空行，已核 Python 语法树相同。交件只作本轮本地复核，未部署、未远端操作、未训练，未进入后续批次。
