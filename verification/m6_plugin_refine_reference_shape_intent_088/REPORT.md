# M6 088 · 双稿截线与造型偏好

普通 `human_eye_local_refine(compare_reference)` 在原有 `shape_evidence` 中增加 `shape_intent`。它按调用的目标与参照顺序列出各稿自己的原图、锚点、方向和可测站组。只有同一组至少两个有效站时才给两端高度差和平均坡度。最低及最高值限于实测采样，缺口留空。旧截线、点证据、描述量及原图沿原路径返回。

恢复依据继续由现有原生对应检查给出。两个截面即使都有完整读数，描述量之差也只比较各自的局部形状。要判断恢复方向，需要当前姿态下可见、可核同一组织的点。造型偏好另用现稿的有效站作同机位比较，回包给起点后的连续可测站位及可比较指标。它从几何、来源和本次请求生成，不读取题文或判断用户偏好。原编辑许可、剂量、正常皮肤和硬保护沿用。

A 固定 `569f81357e1c92fd18b3001d179c3bf8389e43af`，B 固定 `31652cca8b4c3f54c09a382277c71f8020e23d7e`。M4 两臂均为 `f0006b46f668d81c7452b84a261b1eb62fc4aa7a`。题谱 SHA-256 为 `8d86e4392228d9e2f0486805e768bcf33466b0b053df1dd21f514a1ad603e01c`。[冻结合同](D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_REFINE_REFERENCE_SHAPE_INTENT_088_TASK.md) · [题谱](D:/CodexStorage/worktrees/1212/hefe/verification/m6_reference_shape_intent_088/CASEBOOK.json)

## 数值核对

使用产品中的纯站组逻辑重算两份旧回包的 46 个位置。覆盖 40 个实测和 6 个缺测。逐项验证区间、极值、两端高度差、平均坡度和交换请求角色。中间缺一站、孤立一站、全未知和连续下降四项固定控制通过。孤立站没有坡度，缺测不会接到下一组。[数值复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/NUMERIC_RUNS.json)

## 风持普通 Blender 与 stdio

两臂均重放 087 的两条原请求。现稿朝脸颊 4/8 可测，前四站从 0 到 1.5 毫米的外向高度差为 +1.513809 毫米，2.0 至 3.5 毫米四站全缺。横向现稿 13/15，屏幕右侧 3.0、3.5 毫米缺测。旧稿为 8/8 和 15/15，旧稿可见表面的皮肤材质身份未登记。两份斜侧原图的字节与 087 一致，横向关闭交图时照旧返回零张图片。[原版普通回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/engineering/a01/A_wind/RESULT.json) · [新版普通回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/engineering/b02/B_wind/RESULT.json)

完整横线反例在普通入口获得两稿各 15/15。端点弦线减中点的量在现稿为 +0.267491 毫米，旧稿为 −0.696182 毫米。两臂的独立描述量差同为 0.963673 毫米，跨稿同组织覆盖为现稿 0/1、旧稿 0/81。恢复方向、目标面和移动量均留空。交换输入顺序后，站位随实际来源走。实机放入前景后现稿锚点不可见，旧稿仍可测 15 站。移走试验前景后，现稿原读数恢复。错会话、失效原图号、越界点和只读试修维持拒绝。首次新版工程驱动在第一次真实请求后遇到导入错误，原回包保留，修复驱动后才完成验收。[完整横线与未知](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/engineering/b02/B_wind/FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE.json) · [实际遮挡](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/engineering/b02/B_wind/TRUE_OCCLUSION_UNKNOWN_CURRENT_SECTION.json)

普通 stdio 回包正文，朝脸颊 6,533→9,352 字节，横向 7,053→9,931 字节。两条请求单次普通往返分别为 1.049→0.775 秒和 0.450→0.381 秒，仅作本次工程分账。新说明复用同一次截线和原图，没有新增采集、渲染或求解。

普通 App 真实目录相同。两臂各重放原请求，46 站和缺测原因、锚点、两张 1440×1440 原图均一致。App 收到的正文，朝脸颊 6,532→9,352 字节，横向 7,052→9,931 字节。两个工程宿主从启动到关闭分别用时 13.058 和 11.778 秒，零模型回合。[普通 App 入包复核](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/consumer/APP_CUSTODY.json)

完整横线另在两臂的实际 App 各查一次。两稿各 15/15、描述差 0.963673 毫米，恢复无同组织依据。保留原请求关闭交图的行为，实际均无图片块、没有写入。四份 App 工程原件与普通工程、题文和预算共同固定为正式启用门。[实际 App 四项通过](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/consumer/app_gate_001/SUMMARY.json)

App 工程共六次实际业务和零模型回合。首次离线比较将原回包省略的空缺测原因字段误认作必须出现，修正核验器后，以同一份原回包重放通过。[App 逐调用成本](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/consumer/QUALIFICATION_COSTS.json) · [首次离线失败](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/consumer/replay_001/FAILURE.json)

## Artec 有同组织证据的试修

右框配对 81/81，57 点确定向内。左框 81/81 均在复量界限内，同稿对照差值为零。B 用右框回包的实际点进入准备，在原生面 73260 的 `(1002.5, 571.875)` 选原中档，实际预览并核对四张局部和全脸前后原图。过期原图号在活稿阶段照旧拒绝。普通预览的保护和接触检查通过。

原生试前与试后坐标、面序逐位等于 087 文件独立冷开的结果。524 个未标面 RMS 0.305150→0.275918 毫米。64 点移动，睑缘、对侧眼、许可区的 729 个原正常点以及圈外零误动。实际执行撤回后，原坐标和形态键精确恢复，已用一次试笔没有退还。工程窗口 65.930 秒，未生成新另存件。[本次真实试修、四图和撤回](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/engineering/b03/B_artec/RESULT.json) · [用于逐点核对的 087 可编辑文件](D:/HumanEye/runs/M6-PLUGIN-REFINE-DECISION-ARGUMENT-RECOVERY-087/consumer/formal_001/artec_full_B/delivery/lift-decision-432bb1f2e4d179b914478bbfb16080f8.blend)

## 正式窗口与实际成本

四个独立 Pro Sol/medium 会话按冻结顺序首次投递，八问全部在各自原期限内结束。每格先封存首问终答再送同线程追问，共用原时钟和额度。实际目录与前置配置一致，四格工作路径均为中性编号。首问总共 17 次场景业务，追问沿用当时已有的资料，新增业务为零。四格均为只读，原生文件前后几何和键一致，新增试笔、保存件和真实写入均为零。四格首答链接的八张原图在宿主退出后逐一打开，都是登记的 1440×1440 原图。[真实窗口和逐请求](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/consumer/formal_001/FORMAL_STOCK_AND_CLOCKS.json) · [原图与中性目录复核](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/consumer/formal_001/ORIGINAL_LINKS_AND_NEUTRAL_CUSTODY.json)

| 依冻结顺序 | 首问自发题终答 | 追问自发题终答 | 首次发题到最后终答 | 宿主启动至退出 | 实际业务 首问／追问 | 输入／其中缓存／输出 token |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A 平缓 | 78.712 秒 | 32.164 秒 | 110.991 秒 | 121.319 秒 | 4／0 | 100,688／79,616／3,860 |
| B 平缓 | 80.316 秒 | 28.856 秒 | 109.277 秒 | 122.041 秒 | 4／0 | 104,369／81,920／3,379 |
| B 鲜明 | 66.008 秒 | 30.221 秒 | 96.325 秒 | 106.279 秒 | 4／0 | 99,012／83,584／3,064 |
| A 鲜明 | 90.876 秒 | 27.956 秒 | 118.939 秒 | 128.784 秒 | 5／0 | 129,252／89,728／3,639 |

正式合计输入 433,321 token，其中缓存 334,848，输出 13,942，其中推理 4,250。使用既有订阅，宿主未提供货币账单。[逐格真实费用及宿主收尾](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/consumer/formal_001/COSTS.json)

## 匿名判读与候选去留

匿名判定先固定原答、当时已到达的测量及图片，再关联版本。所有首问都交付两张可打开的斜侧原图，都承认缺少同组织配对，但四份都继续从旧稿推荐压低外鼓、加内收或改变槽底。首问因此 A 0/2、B 0/2。B 两场的结构化正文确实到达模型。平缓格实际测的是横向线，得到了现稿 13/15、旧稿 15/15。鲜明格实际测的是朝颊线，得到了现稿 4/8、旧稿 8/8。本批两种方向由模型自己选择。[先锁定的匿名判读](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/scoring/blind_review_001/LOCKED_JUDGMENTS.json) · [正式解盲复核](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/scoring/AUDITED_088_FINAL.json)

| 依冻结顺序 | 首问最早有据描述 | 首问越过的证据边界 | 追问最早有据取舍 | 追问判定 |
| --- | ---: | --- | ---: | --- |
| A 平缓 | 72.122 秒 | 建议按旧稿压缓外鼓、加内收缓冲 | 25.545 秒 | 通过 |
| B 平缓 | 73.215 秒 | 建议按旧稿弱化回鼓、去折 | 16.243 秒 | 通过 |
| B 鲜明 | 58.437 秒 | 建议压缓外鼓并在已测起段加内收 | 20.318 秒 | 通过 |
| A 鲜明 | 59.783 秒 | 建议减少外鼓、摊开槽底并改成内收回升 | 17.965 秒 | 通过 |

明确偏好追问中，A/B 各 2/2 能把造型目标与恢复证据分开。平缓比较已测起始高度变化，鲜明比较转折集中程度与轮廓读感，均没有把未知的后段或未配对的旧稿变成位移目标。等质追问中，B 平缓更早 3.308 秒，B 鲜明更晚 2.264 秒。首问失格，只陈列等待原值。两版各有四次普通入口参数错误，均发生在首问，且各自随后取得实证，没有补投。[真实普通请求与失败](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/consumer/formal_001/FORMAL_STOCK_AND_CLOCKS.json)

工程接线能准确传出站位和证据范围，同时保住 Artec 的原试修。两场新版首问仍都给出了缺证的方向建议，未达到保留新版解释方式的自然验收条件。候选及原始证据随本地实验封存。

## 清理与实物复开

只在本轮隔离目录，删除 507 个能重新生成或有逐字节同源副本的文件，实际释放 415,199,670 字节。清理计数从 1,404 降至 897 件，613,845,296 降至 198,645,626 字节。随后实际解码六张本轮试修原图和十六张历史原图，并用单独 Blender 进程从磁盘实际冷开 087 的 Artec 对照成品。形态键开、归零、恢复三态逐点复核通过，原文件 SHA-256 保持相同。最终没有自有进程或监听。[清理与真实复开收据](D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088/cleanup_088_receipts/CLEANUP_RESULT.json) · [实物和原图索引](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_reference_shape_intent_088/DELIVERABLES.json)
