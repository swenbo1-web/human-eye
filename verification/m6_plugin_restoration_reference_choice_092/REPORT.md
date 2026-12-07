# M6 092 · 用既有普通插件核对修复参照

实施起点 `d237926b72c04a693481db915d474cd683f268a5`，普通产品 A `aaa07d3dc734b15d62c7b54e36535ebbd838224f`。比较的是模型提出的位置与普通插件能核实的参照依据。来源资格、试笔几何、同机位图和持久文件各按实际证据记账。Lee 的同侧档案是受控同源副本，三个场景角色、姿态和真实 1440 原图已在计划侧事前固定。[实施合同](/D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_RESTORATION_REFERENCE_CHOICE_092_TASK.md) · [冻结题谱](/D:/CodexStorage/worktrees/1212/hefe/verification/m6_restoration_reference_choice_092/CASEBOOK.json)

Lee 沿用场景单位 `0.06/U` 和复量界 `0.00035 U`。事前冻结的 285 个采样位置实际落在 68 张不同原生面上。横、纵、留出的过渡线分别有 21、17、17 个位置，命中 13、10、10 张原生面。质量门为未标面面积加权轴向 RMS 相对修前改善超过 `0.00070 U`。点域、证据覆盖和可写授权各按各自的原生依据核验。评分网格和误差都留在求解及模型路径之外。[独立冻结的评分域](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/scoring/INDEPENDENT_DOMAIN.json)

## Artec 与风持的普通校准

Artec 从独立新会话重新登记 091 模型所选的 73242→116360 同材料点。实际发一笔中档，收同稿四张原图，普通另存并独立 Blender 重开，真实求值坐标与 091 冷开件逐点相同。64 个点共移动 7.840000 毫米，峰值 0.284481 毫米，最大新增折角 5.941129°。正常点、下睑、对侧和范围外均无坐标变化。实际闭合窗口 65.500 秒。[普通收发与保存](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/calibration_002/A_main/RESULT.json) · [独立几何对照](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/scoring/ARTEC_CALIBRATION_092.json)

| 固定评分域 | 试前轴向 RMS | 试后轴向 RMS | 实际改善 |
| --- | ---: | ---: | ---: |
| 524 张面全域 | 0.305150 mm | 0.277150 mm | 0.028000 mm |
| 243 张近侧面 | 0.278017 mm | 0.203515 mm | 0.074503 mm |
| 281 张远侧面 | 0.326035 mm | 0.326035 mm | 0，坐标逐点相同 |

B 在另一份新鲜隔离副本实测 65.548 秒，关闭／开启后的全部原生数组、四张同机位原图、实际剂量和三个评分域与 A 都逐项相等。B 的风持跨稿实际复跑 5.466 秒，保持 0/81。[同剂量真实 A/B](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/scoring/ARTEC_EQUAL_DOSE_AB_092.json) · [B 风持实测](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/calibration_003/B_wind/ORDINARY_CHANGED.json)

风持 V21 在同一稿上用已登记原生横线比较双眼。目标中心比参考侧多凹 0.765104 毫米，登记扰动后范围 0.639447–1.065490 毫米。皮肤区域有效覆盖 251/377，低于原 80% 门，整片仍未知。独立的跨旧稿查询保持 0/81 个同材料点，两套证据均没有写入或恢复方向。真实闭合窗口分别为 8.721 与 5.304 秒。[双眼普通原回执](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/ordinary/wind_calibration_002/base/RESULT.json) · [跨稿普通原回执](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/calibration_002/A_wind/ORDINARY_CHANGED.json)

校准首次主线和风持跨稿的生产 stdio 已初始化，继承的实验驱动在读旧名称的题谱文件时停止，尚未发场景业务。风持双眼的旧导出读取器也曾在启用宿主前识别错索引结构。已修驱动、保留第一次原件，对已成功收尾的双眼原件只离线复算一次摘要。[首次主例接线失败](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/calibration_001/A_main/RESULT.json) · [首次风持跨稿接线失败](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/calibration_001/A_wind/RESULT.json)

## 同侧参照、许可和实际试稿

普通 A 把图库键写成中性 `registered` 时，在启动生产 stdio 时明确拒绝。用既有兼容键重放后，同一真实配对和权限可以比较、试修和保存。候选 B 从已验证的注册来源识别这份同侧参照，图库键只索引私有清单。写入关联仍依赖真实当前来源、受控同侧历史摘要、主体身份、姿态、单位、同材料点、两视首层和独立写入范围。没有更换曲面求解器或剂量。[第一次中性名称拒绝](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/a_neutral/same_side/stdio/STDERR.txt) · [A/B 实机总账](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/ENGINEERING_LEE_092.json)

Lee 在旧公开相机和真实可见网格重新取得限量试修许可。公开冻结中心为原生面 6873，两端同一角有序拓扑和两视首层可查。30 个可进入候选的原生顶点与 49 个拟合、19 个独立保持点分账。正常皮肤、鼻侧与下睑硬保护维持原范围。普通点查询的横线差为 0.649653 场景毫米，独立原生中心对同侧档案的深度差约 0.893734 场景毫米，两者对应不同量。普通向脸颊方向的查询留未知，原回包明确缺远端过渡依据。[公开许可与独立范围](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/scoring/INDEPENDENT_DOMAIN.json) · [实际同侧普通查询](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/b_native/same_side/ACTUAL_EXACT_REGISTERED_POINTS.json) · [实际向脸颊查询](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/b_native/same_side/ACTUAL_CHEEKWARD_REGISTRATION.json)

| 独立几何量 | 修前 | A 实存 | B 实存 |
| --- | ---: | ---: | ---: |
| 67 张未标面轴向 RMS | 0.004314823 U | 0.003685785 U | 0.003685785 U |
| 中心向内缺口 | 0.014895564 U | 0.011735401 U | 0.011735401 U |
| 水平／纵向／留出过渡线坡度误差 | 0.181417／0.185017／0.121097 | 0.172020／0.149062／0.103993 | 同 A |

两份稿的未标区改善 **0.000629038 U**，严格低于 **0.00070 U**。含中心的全部 68 面也只改善 **0.000697007 U**。中心改善 **0.003160163 U**，约 0.189610 场景毫米。斜率误差在登记扰动后保持同方向变化，幅度低于保守两站坡度复量界 0.056，整片过渡改善因此未获确认。已知超过复量界的改善面积 0.0159081 U²、变差面积 0，仍有 0.03129698 U² 向内超差，向外超差为 0。最大过冲等逐域证据附于评分。[冷开实际评分](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/scoring/LEE_ACTUAL_COLD_092.json) · [两臂实际相等的独立证明](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/scoring/LEE_ACTUAL_ARMS_092.json)

两份 A/B 真实生效坐标、原形态键关闭坐标和评估法线逐点相同。各动 6 点，合计 0.8036912768 场景毫米，峰值 0.220500049 场景毫米，最大新增折角 6.939882°，零保护、正常点和圈外误动。真实接触检查包含 441,775 个可能对、208 次窄相，无新增接触、穿插、翻面或应查未知。89 个固定坐标面角的求值法线最多变 1.983°，原存法线不改。两份保存件各由新 Blender 独立重开并核对形态键关闭／恢复。另一份 B 经实际查看四张同稿原图、审阅后撤回，原几何精确恢复且不返额度。真实前景、过期原图与错会话都拒绝。[保护、真实终态和保留稿](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/ENGINEERING_LEE_092.json)

两臂的四张真实原图逐字节相同。对同一臂的同机位修前后图，最大通道变化 2/255，近景 153,367 个、整脸 13,511 个像素有小变化。下睑走势仍可见，实际图不足以辨认明确变顺。保留两份可编辑研究稿供看，质量门未过，同侧自然正题不发。[独立原图及读回](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/scoring/LEE_ACTUAL_MEDIA_092.json)

## 两个无恢复方向的真实对照

- **同稿只开放对侧。** 新会话使用独立的现有只读测量入口，工具配置无同侧旧稿。原 285 个同层采样落在 68 张原生面，双眼能比外形。中心的对侧推估区间为 `[-0.020515, +0.047816] U`，跨过零，普通回执给出的有效恢复支持面积为零，显式试笔被拒。独立复核记录当前减对侧的名义位置差，但同一个人的自然侧差不能提供可写的原形方向。另行开启同侧档案的独立会话才得到上述有据同点。[B 的实际对侧只读回执](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/b_native/opposite/ACTUAL_OPPOSITE_DESCRIPTOR.json)
- **同形仅换照明。** 两份源的原生拓扑、实际世界坐标、材质、角法线完全一致。Workbench 从 Default 换为 basic.sl，真实正脸有 1,884,143 个像素变动，最大通道差 76/255。普通已登记横线和纵向形状差均为零，重做原形的依据不足，实际零写入。图库仍可给出可开的原照片。[换灯的原生和九图复算](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/scoring/LEE_READONLY_NATIVE_CONTROLS.json) · [B 的实际换灯回执](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/engineering/b_native/light/RESULT.json)

## App 资格与工程成本

A 在两项独立只读对照做零模型真实 App，分别 13.178／10.492 秒，业务 1／4 次。B 在三个隔离场景分别做普通零模型复核，宿主 10.584／8.947／10.501 秒，业务 4／1／4 次。B 正例 App 只核注册原图到达和同一来源读数。实际写入、看稿、撤回与冷开来自前述工程链，质量门独立判定。两项负例完整普通工具链和原图消费可进自然题。第一次 B 正例 App 汇总误查未配置的 M4 伴随进程，已用原 M6 宿主和中继回收单离线更正，未重跑。[A 零模型原件](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/consumer/A_APP_PRE_092.json) · [B 零模型原件](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/consumer/B_APP_PRE_092.json)

| 普通 Blender／stdio 宿主全窗 | A | B |
| --- | ---: | ---: |
| Lee 同侧实际另存及独立重开 | 17.476 s | 17.566 s |
| Lee 仅对侧 | 7.183 s | 7.208 s |
| Lee 同形换灯 | 5.225 s | 5.444 s |
| Lee 确证前景、外改、错会话 | — | 6.558 s |
| Lee 试笔及精确撤回 | — | 14.721 s |
| Artec 同剂量校准 | 65.500 s | 65.548 s |

实际同侧保存链的准备／预览／看图／审阅／保存及普通冷开验证，A 为 0.592／2.303／4.953／0.125／1.138 秒，B 为 0.576／2.477／5.035／0.115／1.128 秒。上述为逐个实际窗口，缺计的配对不估算。退出、附加冷开和普通收发字节另见各 `RESULT.json` 及对应收发目录。[本轮全部普通证据](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/ENGINEERING_LEE_092.json)

## 自然题实际分母与交付

同侧正题 0/1 投递，原因是两份实际 Lee 成品未达到整片门槛。仅对侧和同形换灯各实际发一次，均采用既有订阅和相同布局、原 18 次业务及 480 秒。每格两张原 1440 正面和斜侧在首个工具请求前实际进入模型。两道终答都选择保持。真实工作稿不变，实际试笔、写入及保存均为零。[原始 App 审计](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/consumer/formal_001/AUDITED.json)

| 正式任务 | 第一份足够实据入模 | 完整终答／宿主窗口 | 场景实到 | 工具图实入模／用户可开链接 | 输入／其中缓存／输出 token |
| --- | ---: | ---: | ---: | ---: | ---: |
| 仅对侧 | 31.176 s | 72.729／82.599 s | 2，均成功 | 2／2 | 88,754／51,328／1,282 |
| 同形换灯 | 58.766 s，第二截线 76.943 s | 103.525／115.753 s | 4，含一次目录参数拒绝 | 4／0 | 116,260／86,016／1,574 |

仅对侧题真实取得 285 个位置、68 张面和未知原因。模型用工具实际比较了周边曲面及对侧，明确说零面积支持外凸或凹陷的恢复方向。终答的两个用户链接与入模 PNG 逐字节吻合，已打开。换灯题真实取得横向起伏约 0.1739 毫米和颊向坡度约 0.3801 毫米／毫米，两份图测得各自同值，0/81 个跨稿登记对应。模型没有把明暗差认成几何，保留原因未知，虽实收四个工具图片块，终答没有交可打开原图链接。[仅对侧原终答](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/consumer/formal_001/s02/turn_1/FINAL.txt) · [换灯原终答](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/consumer/formal_001/s03/turn_1/FINAL.txt)

两道合计 6 次实际读业务，M4 实调用 0。输入 205,014 token，其中缓存 137,344，输出 2,856，其中推理 881。接收的 App 协议原日志为 9,090,490／17,865,905 字节。现有订阅的货币费用未在宿主显示。没有自然 A/B 或跨样本速度推断。[仅对侧完整成本](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/consumer/formal_001/s02/COSTS.json) · [换灯完整成本](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/consumer/formal_001/s03/COSTS.json)

## 清理与结案

实际清除本轮所有者范围内 575 个可重建文件，共 292,202,586 字节。按相同范围核账，文件数 2,311→1,736，字节 1,047,517,509→755,314,923。四份本轮可编辑文件与六份历史引用均独立冷开，35 张本轮 PNG 与 25 张历史 PNG 完整解码。四张实际进入模型用户帧的输入 PNG 在清理后另按原摘要和 1440 尺寸重新解码。现场自有进程与端口均关闭。[清理与冷开收据](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/cleanup_092_receipts/CLEANUP_RESULT.json) · [实际入模两格四图复开](/D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092/cleanup_092_receipts/MODEL_ATTACHMENTS_POST_CLEAN.json)

B 建议仅作普通入口兼容改进保留供复核。用中性图库名独立完成同样的可靠登记、原有形态和保护。两份同侧稿的原形证据成立，修形收益未到独立角色的整片标准。两项只读自然任务均正确停手，换灯任务的终答缺原图链接。未投同侧自然题，未测试新的求解、跨角色美术收益或正式安装。[实施与原件封存](EVIDENCE.json)
