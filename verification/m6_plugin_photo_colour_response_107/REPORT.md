# 107　只在复测时保留唯一变差的颜色通道

**M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107**　·　普通入口工程验证　·　[原光对照与边缘放大](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/intake/Compare.html)　·　[新增可编辑试稿](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_new_001/texture/delivery/lift-colour-901cf62f9f7ccb45750b6769.blend)

已知四例从 **1/4 到 2/4**，新增一份 Artec 渐变稿。新留验两版均 **1/1**，同一整步直接通过。两个角色合计从 **2/5 到 3/5**。方法只在已公开的渐变例真实触发一次。保留它的工程结果，跨位置迁移尚缺触发样本，两个 Lee 仍不合格。新位置没有重选。未做模型实验、部署或外部发布。

## 用户拿到的是什么

这份渐变稿保留了绿色。贴图总误差下降 11.13%，实际改动 166 个偏色纹素，另外两个因 Linear 采样边界证据不足保持原样。正常纹素误动为零。相对于旧照，正面有 186 个像素更近，斜侧有 187 个，两视均没有任何通道离旧照更远。正面框外 13 个像素变近，最大变化为一个 8 位色阶；关闭反弹和直接显示底色时，框外均零变化。若用户要求框外画面逐像素保持，实际入口拒绝这笔。

[登记修前正面](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_new_001/texture/delivery/open_local_refine_colour_images/6c4df0367fb10fb0a102ab608dfcd77620d83a2c1e3d03975d0271cb52bfee86/front.png) · [登记修前斜侧](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_new_001/texture/delivery/open_local_refine_colour_images/6c4df0367fb10fb0a102ab608dfcd77620d83a2c1e3d03975d0271cb52bfee86/oblique.png) · [实际试稿正面](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_new_001/texture/delivery/open_local_refine_colour_images/87058d7a925d8bfd25ca4224bf14c261aa1061433f9caba08856c6b752cfd35a/front-preview.png) · [实际试稿斜侧](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_new_001/texture/delivery/open_local_refine_colour_images/87058d7a925d8bfd25ca4224bf14c261aa1061433f9caba08856c6b752cfd35a/target-angle-preview.png)

[同输入普通 App 存件](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/consumer/p001/7618e8c3/delivery/lift-colour-2e6c3bdfa85d63afd299ecd7.blend) · [工程件与五条真实链接索引](engineering/README.md) · [原图清单](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/intake/OPENABLE.json)。对照页按原像素链接，正面滑杆只调浏览范围。两份 Lee 仅显示只读预测。原图的颜色、残差与边缘是否自然应由人看稿判断。素材来自 Artec Group Inc. / Artec 3D Face 和 Infinite-Realities Lee Perry-Smith，沿用原 CC BY 3.0 许可和来源，实验偏色为受控制备。

## 锁定和信息边界

| 项目 | 固定值 |
|---|---|
| 任务与起点 | `d865ed0784bc6a0b3eb3afbd03a09f91bd627a90` 下的 `docs/M6_PLUGIN_PHOTO_COLOUR_RESPONSE_107_TASK.md`，实施父提交 `dcba9c1f087585df5c54806f0739b0f0f3052d0e` |
| A 与 B | `99a6eac3de58e32eda8897adfa9a5ee0b6ef3341` → `377e361f6f53bdee4d2bacd7945c8c2c16d6537c`，B 运行源摘要 `9c216e8691bc81992d4068ea350f6a99d52bfab6860e4442dfcb29c905da439b` |
| 事前定样 | [制备方法](source/README.md) · [冻结](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/vault/FREEZE.json) · [开发完成后签发的新例](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/source/NEW.json)。仅按来源、邻域、几何和登记资格确定，保留未触发结果 |
| 评分隔离 | [原评分锁](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/SCORING_LOCK.json) 覆盖 103 个脚本和 89 件材料，连同实际评分依赖的压缩封存一起复核，SHA-256 为 `3228bb9dfcf410f6e6e363307ed638adbcf5cdde1de3c0b457dd36a20bff3399` |
| 顺序 | [登记](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/START.json) → [四例输出锁](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/B_LOCK.json) → [新例放行](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/vault/AUTHORIZED.json) → [双臂输出锁](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/TEST_LOCK.json) → 独立评分。两次输出锁均重查评分脚本和数据摘要 |

普通宿主只登记当稿、同机位的净化旧照、原相机及许可信息。健康贴图和标签仅供制备、输出固定后另进程评分。完整底图功能另用既有对照。规划预验没有给产品提供点号、色值或选择表。运行证据包括登记文件、普通协议、调用及子进程记录，未做系统级全盘文件访问追踪。

## 实现及复算

仅在原有一次复测中改颜色分量。首轮将当前、候选和登记参照的两张全幅 RGB 图逐通道比较，按每个通道的绝对误差增大计数，合并两视。核对相机、PNG、RGB、原生状态、会话和票据。只有单连通块、唯一恶化通道、该通道向零减半后仍有量、另有非零分量时，才把它固定。按新方向检查原点、原父边、两视逐分量同号、各视种子中位投影的四分之一、邻边和色域。失败保持原稿；其他合格情形用旧规则。每个申请最多两次原光预测，明确选保护且主动试笔之后，才会生成实际预览。

[独立逐点复算](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/REPLAY.json) 由当前三角面、UV、双视旧照和当稿重新取值。旧渐变 112 个种子，四邻第一层 43 个、第二层 11 个。保留绿色后两视最小投影比例为 0.39582 和 0.42386，邻边最大比率 0.75。所有申请的首轮提议、原生面、父边及两视整步 RGB 均与同输入 A 匹配。没有第三步或按失败点缩域重试。

| 输入 | 整步 RGB | 整步变差通道计数，正面 / 斜侧 | B 复测 | A → B 实际终态 |
|---|---|---|---|---|
| Artec 原处 | −18,9,0 | 0,0,0 / 0,0,1 | −9,4,0，蓝本来为零 | 冷开通过 → 冷开通过 |
| Artec 旧渐变 | 12,−5,−12 | 0,2,0 / 0,0,0 | 6,0,−6，保持绿色 | 预测拒绝 → 冷开通过 |
| Lee 原处 | 0,12,9 | 8,0,0 / 23,0,0 | 0,6,4，红本来为零 | 两版均写前拒绝 |
| Lee 边缘 | 15,−5,−10 | 0,0,0 / 0,2,1 | 7,−2,−5，两个通道变差 | 两版均写前拒绝 |
| Artec 新留验 | −13,10,−11 | 0,0,0 / 0,0,0 | 两版都未复测 | 两版各自另存并冷开通过 |

已知 A 复放来自 [106 真实收发](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/A_REPLAY.json)，主例 14 次、其他 19 槽 57 次，不计为本轮新运行。新例 A 和 B 都在新进程执行。

## 整贴图、逐边和远端证据

下表在两臂输出锁定后独立读取当稿与健康底图。计量为所有纹素 RGB 绝对误差之和，以及横纵相邻点带符号色差相对健康底图的绝对误差之和。单边最大增加指三通道合计。Lee 两行对应拒绝方案的隔离重建，实际场景均零写入。

| B 输入 | 涉及 / 原偏色纹素 | 贴图误差 | 降幅 | 相邻误差 | 变好 / 变差边 | 单边最大增加 |
|---|---:|---:|---:|---:|---:|---:|
| Artec 原处 | 197 / 197 | 16548 → 13987 | 15.48% | 5712 → 4828 | 68 / 0 | 0 |
| Artec 旧渐变 | 166 / 168 | 17898 → 15906 | 11.13% | 8086 → 7334 | 68 / 6 | 12 |
| Lee 原处，仅预测 | 197 / 197 | 12179 → 10209 | 16.18% | 4620 → 3940 | 68 / 0 | 0 |
| Lee 边缘，仅预测 | 38 / 47 | 4324 → 3792 | 12.30% | 3680 → 3428 | 29 / 11 | 14 |
| Artec 新留验，两版相同 | 160 / 161 | 18945 → 13505 | 28.71% | 8970 → 6726 | 68 / 2 | 34 |

- **旧渐变的实际取舍**。A 常规半量是 (6,−2,−6)，整贴图和相邻误差可到 15574、7210，但正面 (1005,583) 的绿色从 83 变成 82，登记旧照是 83。B 把该像素从 (105,83,71) 改成 (106,83,70)，绿色保留，与旧照 (119,83,66) 仍有距离。B 的整贴图和相邻误差相对 A 被拒方案分别多 332 和 124，换来了原光逐通道通过。A 没有交件。[真实配对](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/PAIR_B_new_001.json) · [实存冷开](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/B_new_001/DIAGNOSTIC.json)
- B 旧渐变正面原光总误差 9848 → 8721，斜侧 10622 → 9414。边缘 74 条的误差从 7233 到 6481，内部 295 条仍为 603。6 条变差边都在颜色改动的交界，单通道最大增加 6。既有 UV、材质接缝和本次纹素的相邻变化分别核验。[边缘清单](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/B_new_001/OUTPUT/GRADIENT.json) · [材料面边界](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/B_new_001/OUTPUT/SEAMS.json)
- 原 Artec 的全贴图与边缘结果等同原成功稿。新留验两个文件的整贴图解码结果均为 `90d13d3feb56d9d02c99c52c9e6db7f987dd26867f2a177e5b00c0c4c9856ad7`，四张 PNG 分别逐字节相同。未动的一颗因 Linear 外围影响未获证。原光正面 11626 → 8239、斜侧 12046 → 8562。上述合格稿的正常纹素没有误动，均未完全消除原偏色。[独立留验](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/PAIR_B_fresh_001.json)
- **Lee 原处**。复测正面 RGB 恶化像素数为 (3,0,0)，斜侧为 (10,0,1)。14 个位置中，8 个直接底色与零反弹均变化，6 个均不变且离外扩 2 像素后的影响片投影仍有 111.88 至 282.88 像素。**Lee 边缘**。正面清零，斜侧 (729,234) 从 (120,80,68) 变到 (134,85,71)，旧照为 (140,83,68)，蓝误差增加 3。该处离相同投影边界约 374.79 像素，直接底色和零反弹不变。两份原光照片的变化不能只用直接着色范围解释，具体光路未知。这些像素仍进入否决判据。[原处](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/B_lee_001/DIAGNOSTIC.json) · [边缘](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/B_holdout_001/DIAGNOSTIC.json)
- Lee 边缘未提议的 9 颗中，5 颗也被未许可面使用，3 颗落在滤镜余量内，1 颗跨框。两份 Lee 的试笔、保存及已存文件冷开均未运行。为诊断而计算的贴图数值不构成交付。

## 保护、复用和费用

[生产核收](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/ORDINARY_107.json) · [同机位冷开对账](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/intake/CHECK_RECEIPTS.json) · [本轮时钟及旧 A 分账](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/intake/COST.json)

- 本次 10 个独立普通工程槽，60 次业务。四个已知 B、两份同源新例、四个控制分别为 20、16、24 次。槽墙钟合计 1255.547 秒，业务 RPC 合计 1080.618 秒，渲染进程时间合计 558.013 秒，三者有重叠。30 个渲染进程共 96 张全幅帧。单槽进程组采样峰值 2,664,419,328 字节。业务发送和接收分别 19,600 和 398,372,843 字节，含初始化和目录为 22,090 和 398,804,721。
- 旧渐变 B 单槽 154.29 秒，选框预测 82.32 秒，显式预览 39.29 秒，看图 3.64 秒，审核 2.95 秒，保存 7.49 秒，核验 0.16 秒，同一操作重发 0.47 秒且沿用原件。预测包括整步与唯一复测，各四帧。新例的两版均只走四帧。四份已知样本与新样本分别计时，不以历史耗时证明提速。
- [独立撤回](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_revert_001/texture/RESULT.json) 同一原输入预测 76.50 秒，重复 11.03 秒。拒绝异会话票和前次票后，重取本次票成功试笔。审核后外改触发拒绝，恢复改动并撤回，原生状态恢复，试笔没有返还。[严格保护](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_strict_001/texture/RESULT.json) 实际拒绝，未耗笔。[共享使用者](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_shared_001/shared/RESULT.json) 实测隔离与撤回。只挡边缘的前景未命中任何中心，仍使最后一层从 7 减至 6，合计从 197 减至 196。[独立检查](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/PLATE_001/OUTPUT/previous_rim.json)
- 健康、只换光、无明确方向、无来源、错照、错相机、单视、矛盾、缺失或过期登记及旧完整底图均复放原版实际证据。B 没有为每个旧控制重开 GUI。离线小样单列缺视、截断或矛盾的通道证据、多个连通块、零余量和新方向失效等条件。计数齐全且只有示例坐标省略仍可复核。新增 5 项和旧 8 项测试通过。
- [实际 App](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/consumer/p001/7618e8c3/APP_ZERO_MODEL_ATTESTATION.json) 独立会话共 155.42 秒。文件沙箱只读，插件对隔离副本按已有逐操作许可执行。7 次调用依次为取图 3.20、选框 75.59、显式试笔 38.12、四原图 3.53、审核 2.93、保留 7.24、确认 0.16 秒。选框前后保持原态，两步各两视和提议坐标逐项核收。四图与工程同稿原始字节相同，App 的另存文件另行冷开。[摘录及原帧绑定](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/consumer/p001/7618e8c3/APP_EVIDENCE.json) · [App 交件核验](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/P_new_001/LINKS.json)。零模型回合、零模型令牌，无额外付费调用。没有取得自然选择和用户终答开件的证据。

## 首次失败、独立检查与收尾

[制备首错](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/vault/new_001/FIRST_ERROR.json) 发生在发布新样本的 Blender 启动之前。原脚本按上轮目录定位依赖，重试仅重定向依赖记录路径，沿用同一封存样本。资格及发布的 Blender 分别耗时 1.868 和 7.329 秒。[准备日志](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/PREPARATION_NOTE.json) 另列两项驱动问题。旧核验器直接索取已清的重复裁图，改为核同源保留件及已封存线包。预试连续读取多个来源时混用了前一次登记，改为每次按当前作用域读取。两项均未重投实际槽。主核收脚本曾在第二份 Lee 独立读回尚未完成时找不到输出，待原工作进程结束后核收同一份原件。实机原始拒绝全部保留。

[独立评分及复现](fixture/README.md) · [独立控制](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/fixture/INDEPENDENT_CONTROLS.json)。评分方 10 个 Blender 进程合计 473.038 秒，CPU 815.563 秒，工作集峰值 1,283,309,568 字节。包括原图、仅底色、关闭反弹、开关层、保持及撤回前独立副本。只有真实存件参与交付计数，撤回前的核验件和 App 重复验证均不增加样本数。

[逐件清理计划](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/cleanup_107_receipts/PLAN_001.json) · [实际清理](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/cleanup_107_receipts/COUNTS.json) · [复开与资源收据](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/cleanup_107_receipts/CLEANUP_RESULT.json)。计划 SHA-256 为 `274ff90a75da19559487f7aafbe5b222116b7a980e91f8ed604ba976e755ee52`。仅删除本批 642 件、980,794,955 字节，包括 91 份逐字节相同副本、11 份临时退出文件、34 份字节码与两份 Git 归档及其 504 个展开文件。清理内容口径从 2526 件、6,087,039,192 字节降到 1884 件、5,106,244,237 字节。随后另留计数和复开收据，最终封存用 [独立清单](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/RAW_INVENTORY.json) 核对。

实际复开 870 件，用时 77.785 秒，含 500 张 PNG、42 个 Blender 文件及其他 328 件。核实五套每套五件链接。11 个独占宿主和端口、75 个进程编号以及冷开进程均无本轮残留。原有角色、正式安装、其他工作树和远端保持原状。

从本目录用现有带 NumPy 和 Pillow 的工程解释器加 `-B` 运行下列只读检查，保留已有归档盘符。首次签发与清理命令均无需重跑。

```text
seal107.py
fixture/seal107.py verify 3228bb9dfcf410f6e6e363307ed638adbcf5cdde1de3c0b457dd36a20bff3399
replay107.py
check_receipts107.py
gallery107.py
consumer/extract107.py
cost107.py
test_response107.py
../m6_plugin_coherent_photo_colour_106/test_patch106.py
```

[本地归档入口](EVIDENCE.json) 同时登记产品以外的工程代码、原始清单及入口文件摘要。
