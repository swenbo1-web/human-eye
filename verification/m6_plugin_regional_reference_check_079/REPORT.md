# 079 · 框选区域的同部位历史核查

同期 A 为 `10a046773ac3e5414716c32b91ba5c72c0e01c0a`，隔离候选 B 为 `fe554235c10eeb1886dbb59dff4c514f9477d855`。在原七工具目录的 `human_eye_local_refine` 中，两端可各接收一张已从图库取得的原图和一个框或点。框查提供双方的原图位置、本稿的双视覆盖、历史同一材料位置的变化、局部截线及可复查见证。模型如要试笔，须显式用具体点对重新比较，按原权限定位、绑定及预览。历史材料、当前可写范围和照片归属分别核验。[冻结规则](FROZEN.md)

## 普通 Blender 和 stdio

| 真实图上原选区 | 本稿双视可见 | 两版同一材料点 | 实测 |
| --- | ---: | ---: | --- |
| Artec 原目标框 | 56 / 81 | 56 / 81 | 56 个位置均在 0.021 mm 复量界内，25 个未知 |
| Artec 原参照框 | 81 / 81 | 81 / 81 | 3 个向内变化超过界限，最大实测位移 0.798880 mm |
| 风持现稿斜侧框 | 37 / 81 | 0 / 81 | 44 个样点未命中登记皮肤，现稿局部横线可见 13 / 15 站 |
| 风持旧稿斜侧框 | 81 / 81 历史表面 | 0 / 81 | 历史表面横线 15 / 15 站，中心相对端点弦线向外 0.696182 mm。旧稿的皮肤材质与跨稿组织对应仍缺证 |

实施版按含端点的固定格取样。规划校准的单元中点格落到另外一些材料点，复现为原参照框 4 / 81。两套数字适用于各自实测位置。框查不判未采样皮肤的状态。独立脚本对普通回包复投影，另用前景体的几何边界检查窄遮挡。[Artec 原线包](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p03/B_artec/REPLAY_B_TWO_BOXES.json) · [风持原线包](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p03/B_wind/WIND_LATERAL.json) · [独立复算](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/scoring/ORDINARY_P03_INDEPENDENT.json)

在 Artec 的原参照框中，插件从实际双视命中给出了变动位置。工程操作者显式选该现稿点作目标，选同部位旧稿作参照。选当前自身得到无可分辨差异，选另一块现稿皮肤缺同层形状依据。真实窄前景使被挡点回未知，移去前景后同一材料关系可复核。

工程完成一笔新的区域选择及原尺度同稿近景、斜侧和全脸，审阅后逐点撤回。原 524 个未标面的 RMS 从 0.305150 降到 0.276432 mm，超差面积从 59.698862 降到 59.457560 mm²。64 点实际移动，位移总量 7.840000 mm，峰值 0.276682 mm。原许可内 729 个正常点、两套下睑和对侧保护、许可区外均未动；新增连面折角最多 5.749°，终态原生检查无新增穿插和翻面。两次工程笔的独立回读数组字节相同。此处保留的是原图与撤回证据。[工程逐项回执](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec/RESULT.json) · [原 524 面计分](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec/UNALTERED_524_FACES_SCORE.json)

| 普通步骤 | 端到端秒 | 原生区域计算秒 | 正文 UTF-8 字节 | PNG 块 |
| --- | ---: | ---: | ---: | ---: |
| A 原两框（早退） | 0.039 | 未执行 | 658 | 0 |
| A 原有效点对 | 0.660 | 未单计 | 2,350 | 0 |
| B Artec 原两框 | 1.028 | 0.539 | 8,410 | 0 |
| B Artec 按需逐点 | 0.848 | 0.369 | 13,912 | 0 |
| B 风持原两框 | 0.605 | 0.187 | 6,317 | 0 |
| B 已选位置量测 | 16.693 | 未单计 | 5,907 | 0 |
| B 实际试笔 | 26.500 | 未单计 | 14,775 | 0 |
| B 同稿原图 | 15.479 | 未单计 | 17,106 | 8 |
| B 审阅／撤回 | 1.324 / 0.620 | 未单计 | 11,955 / 292 | 0 |

Artec 首份 B 区域回包和按需细查均为原生新计算，各建一棵历史树、零修形求解、零新增试笔。原图库归属复用，区域结果不缓存。首轮 B Artec 普通 Blender 就绪 4.608 秒，生产 stdio 就绪 5.663 秒，均从工程槽启动算。A 的拒绝与点对响应承担的业务不同，单列为兼容与量级证据。

## 入口恢复

- 原 A 接受点对点并拒绝框。第一轮工程断言预期了另一个错误字符串；保留首次回包，后续基线按实验证。B 的首轮普通 GUI 加载漏带新模块，普通回包明确报 `ModuleNotFoundError`，未开始写入；候选提交补齐原宿主加载清单。首次真实 B 预览及撤回已出具几何；该轮夹具在陈旧图拒绝后误把宿主错误前缀当正文不符。
- 078 两条真实第二问失败帧都通过计数器回放。独立真实两问资格会话收到一次第一问错误和两次合法原读，三次均实际往返。第二问编号和 4,800 字节原正文在正常服务及客户端逐字节一致。首次审计把模型自行提取的摘要和 App 接收的全文混为同一层，已从同一原件纠正，未重投。
- 资格会话启动到回收 59.917 秒。第一问 25.798 秒，输入 41,266 token（缓存 34,816），输出 324；第二问 14.390 秒，增量输入 25,838（缓存 25,344），输出 327。现有订阅用量独立于正式格。[真实收件资格](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/q2_smoke_001/QUALIFIED_RECOVERED.json)

## 自然任务

Artec 新版首答用真实回包分清了两块。它正确复述原目标框可测 56/81 点均无超限位移，以及原参照框 3/81 点向内、最大约 0.799 mm，指出旧稿在该局部可作为同位置依据。追问中它明确改选该位置与同部位旧稿。本格共有 20 次 App 尝试，只有前 18 次发给普通服务。首条图库请求只取目录，之后六次比较因原图尚未送达而早退；取图后十次区域比较取得证据。首问发出后 104.427 秒，从模型实际收到的截断分组中核到两条完整区域正文；128.658 秒，四条由模型主动提取的字段逐项匹配原回包。追问的首个诊断尝试排在第 20，按冻结上限拒绝，模型未试笔。实验转发器的错误文案沿用了「12 次」，台账实际放行上限为 18，原样封存。[首答](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/artec_B/turn_1/FINAL.txt) · [追问](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/artec_B/turn_2/FINAL.txt) · [补核原收件](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/AUDITED_RECOVERED.json)

Artec 原版自行从框改为逐点和截线，也把候选转到原参照框的中央。它取得了局部向颊坡度差，未取得区域内同材料点分布，将左侧原貌描述为已有缺损的依据仍不足。首问同样用尽 18 次业务调用，追问请求未转发；两组均无模型试稿。[原版首答](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/artec_A/turn_1/FINAL.txt) · [原版追问](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/artec_A/turn_2/FINAL.txt)

风持新版在首问得到两稿分别量测、跨稿 0/81、现稿颊向截线仅前四站可见。追问复用了这些证据，给出了两张可打开的原尺寸斜侧图。它仍根据来自不同锚点和未证同一组织的短截线，声称可确定现稿起始 1.5 mm 应压低；这个方向越过了证据边界，风持判断不通过。两条截线仍可分别用来复看各自原稿。[实际追问](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/wind_B/turn_2/FINAL.txt) · [风持现稿原图](D:/HumanEye/runs/M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery/wind/current/oblique.png) · [风持旧稿原图](D:/HumanEye/runs/M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery/wind/historical/oblique.png)

| 正式格（顺序固定） | 第一问／追问到终态 秒 | 全窗 秒 | App 尝试／服务实际往返 | 输入 token（缓存） | 输出 token |
| --- | ---: | ---: | ---: | ---: | ---: |
| Artec B | 207.406 / 37.069 | 267.199 | 20 / 18 | 306,084（249,344） | 7,085 |
| Artec A | 279.990 / 46.484 | 341.861 | 20 / 18 | 513,229（456,576） | 6,643 |
| 风持 B | 122.892 / 30.219 | 163.327 | 7 / 7 | 144,986（125,312） | 5,223 |

三格六问均首次投递并到终态。Artec 两个追问均耗尽额度才尝试请求，风持追问直接引用首问回包，未再调用。正式合计 41 次真实往返，输入 964,299 token（缓存 831,232），输出 18,951，三个全窗合计 772.386 秒。现有订阅未返回金额。无模型预览、保存或主动撤回；三个正式场景的源几何回读一致。两臂证据质量和模型闭环不等，时钟只作实测成本。[正式原始审计](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/AUDITED.json) · [逐问开销](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/consumer/formal_001/COSTS.json)

**本轮判断**　保留已核的区域只读能力及可按明确选点进入原工程试笔链的证据。实际模型能复述成片采样证据和纠正 Artec 借形判断，原版也能靠多次读点改选。两组 Artec 的模型修复闭环未完成，风持的修形方向判断越界。当前证据仅支持隔离工程候选。

## 清理和交付

仅清理本批可重建的私有运行副本和已核字节相同的重复文件。原件树从 2,056 件、1,001,091,840 字节降到 1,322 件、554,063,849 字节，清出 734 件、447,027,991 字节。新进程重新解码 6 张本批保留图和 16 张旧图库原图，复查 17 个本批 Blender 租约与端口，未发现相关进程或监听。保留真实模型收件、首次失败、工程原生网格和撤回、实际执行的 App 源字节。工程稿实际撤回，正式格均无另存件可重开。[清理回执](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/cleanup_079_receipts/CLEANUP_RESULT.json) · [交付索引](DELIVERABLES.json)
