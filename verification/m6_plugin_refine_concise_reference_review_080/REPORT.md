# 080 · 简明双框复查、原图与原许可试笔

同期 A `fe554235c10eeb1886dbb59dff4c514f9477d855`，隔离候选 B `71983bc4b390789764f0b6cec6998238b7896743`。双框仍走普通工具 `human_eye_local_refine` 的 `compare_reference`。给出两个框、各自原图或已登记版本和视角、要比较的特征，一次返回两区已测与未知和所需原尺寸 PNG。单独看原图和显式逐点读继续可用。两区、横线与颊向截线采用原采样和原求解器。[冻结规则](FROZEN.md)

## 普通入口实证

| 冷启动原题 | 首版 B 正文 | 最终 B 正文／门槛 | 两张原 PNG 总字节 |
| --- | ---: | ---: | ---: |
| Artec | 5,348 | 5,131 / 6,956 | 3,479,268 |
| 风持 | 4,497 | 4,009 / 4,089 | 3,633,598 |

表中为普通 stdio 实收 UTF-8 与解码 PNG 字节。风持首版多 408 字节，存下原回包后，仅从简表删去缺对应时无从建立的方向统计、重复摘要与说明。显式逐点的采样值和原像素保持原内容。最终风持冷包整条线级响应 4,849,325 字节。原图在首包内每份一次，复量可复用，显式重看再发同字节。真实原图、数字正文和整包分别计量。[首版与最终独立逐项回读](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/scoring/ORDINARY_FIRST_B_INDEPENDENT.json)

Artec 的原目标框依旧是 56 个可比且无超限、25 个未知；原参照框 81 个可比、3 个向内变化、最大约 0.799 mm。风持的原斜侧两框横截线和颊向部分可分别读，跨稿同组织 0/81，首次简表明确把恢复方向置为未知。错层和窄前景按实保留可证的另一侧。原图损坏、错会话、倒序框和过期图像保持原安全失败。缺视角时实回可选择的四个实际视角。[Artec 冷首包](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/COLD_REF_ALIASES.json) · [风持冷首包](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_wind/COLD_REF_ALIASES.json)

区域读取不生成写凭据。显式选择具体点对，第一次凭据只定位。绑定回包给出同参点比较，第二份凭据绑定当前范围；第一次凭据对绑定后的评估拒绝。试笔仍使用原形变、保护和审阅。Artec 实际预览走完同稿原尺寸近景、斜侧和全脸、接触审阅与精确撤回。524 张未标面的 RMS 从 0.305150 降到 0.276432 mm，超差面积从 59.698862 降到 59.457560 mm²。64 点共移动 7.840000 mm，峰值 0.276682 mm；下睑、对侧、原正常点和圈外未动，新增最大折角 5.749°，未见新增穿插和翻面。[原生试笔复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/UNALTERED_524_FACES_SCORE.json)

普通编码层注入错误的专项检查表明，失败时两份 PNG 和点选择凭据均未标成已发；正常路径包装了相同原像素。专项验证属于本地组包，真实 App 和模型收件单独核验。[编码失败控制](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/PUBLICATION_FAULT_CONTROL.json)

最终候选在另一份 Blender 副本走完同一入口、重选、试笔、同稿图、审核、保存和独立重开。实际保存件仍有可切换的形态层。插件验证进程与额外的冷开进程分别读回，开、关、再开逐点和拓扑吻合活稿、修前、活稿。撤回工程槽 98.568 秒，选存和冷开工程槽 81.701 秒。真实 App 保留七工具和同等权限，已有 A 冷框请求拒绝，A 暖查成功，B 两案冷首包、重复、明示重看和详查均实证。独立逐条核了 22 份 App 收件与普通 stdio 原回执。[工程总回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/ENGINEERING.json) · [可编辑工程件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_save/delivery/lift-ordinary-04e6255c0dfe85304041d4afb0b2c51d.blend) · [App 实收复核](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/scoring/ACTUAL_APP_PREFLIGHT_INDEPENDENT.json)

## 两问通路

使用 079 实际 4,800 字节的第二问原回包，重演真实执行编号、第 18 次放行和第 19 次不转发。错误文案读取当前真实上限 18，同线程认领、时间、计数与调用裁定逻辑保持相同。第四条题面与原计划同字节的摘要证实原四句都已锁定。[实际帧回放](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/counter_replay_002/SUMMARY.json) · [题与预算指纹](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/PROMPT_AND_BODY_BUDGET.json)

收图探针首次启动时隔离 Python 找不到引导模块，真实投递数为零。恢复后只投一个实际只读回合，模型给双框请求多加了 `pictures:"none"`，在原参数层即被拒、无图；其第二次尝试在探针自己的单次上限处停止。实际探针问答 41.576 秒，全窗 52.815 秒，输入 35,144 token（缓存 31,360），输出 1,304。两案 080 真实 App 冷首包的原 PNG 与 079 实际模型输入逐字节相同，用作普通图像通路的独立旁证。探针结果保持失败，080 正式入模图另记。[放行依据与探针](PHOTO_QUALIFICATION.md) · [原图通路复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/IMAGE_CARRIER_EQUIVALENCE_RELEASE.json)

## 正式会话

Artec A 通过原入口查清两框，正确指出 56/81 处无超限、另一框 3 处内移，改选同侧旧稿。第一问实际用 12 次，第二问实际用 6 次走到范围绑定和计划评估。第 19 次请求才是预览，服务未收到，模型没有试笔、试稿图或另存。终答准确报出 18 次限制，原网格回读不变。全窗 440.546 秒。[A 首答](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/formal_001/artec_A/turn_1/FINAL.txt) · [A 最终决定](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/formal_001/artec_A/turn_2/FINAL.txt)

Artec B 第一问也实际用了 12 次。第 2 次普通执行返回同一份短表及两张原图。后续仍查了其他特征、重复比较、另外取图库和读逐点格式。第一问报对差值，借形表述一度偏向右侧现稿的截线相似；第二问按明确恢复目标改用右框内实际内移的位置及同材料旧稿。错误绑定带了不适用字段，随后成功绑定，又取得绑定后的新凭据。第 19 次评估未到服务，终态无试笔、同稿图或另存，原网格回读不变。全窗 413.237 秒。[B 首答](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/formal_001/artec_B/turn_1/FINAL.txt) · [B 最终决定](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/formal_001/artec_B/turn_2/FINAL.txt)

风持 B 两问都维持只读。终答引用了两稿各自锚点后的 0–1.5 mm、现稿从 2 mm 起的缺测和跨稿同组织配对 0/81，给出了两张可打开的原图。它把现稿这一段列为优先复看范围，将旧稿走势作为造型参考，没有把它当成已证明的压低或提拉方向。该只读判断通过。[风持终答与原图](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/formal_001/wind_B/turn_2/FINAL.txt)

| 正式格 | 两问到终态（秒） | 全窗（秒） | 两问尝试／实际执行 | 输入 token（缓存） | 输出 token |
| --- | ---: | ---: | --- | ---: | ---: |
| Artec A | 182.090 / 245.825 | 440.546 | 12 / 12、7 / 6 | 847,811（759,680） | 8,342 |
| Artec B | 166.790 / 233.482 | 413.237 | 12 / 12、7 / 6 | 925,888（821,760） | 7,595 |
| 风持 B | 132.645 / 36.029 | 176.485 | 7 / 7、0 / 0 | 158,525（122,112） | 5,309 |

三格共 43 次实际执行，输入 1,932,224 token（缓存 1,703,552），输出 21,246，全窗合计 1,030.268 秒。原 079 的历史分母按规划独立复核为 43 次。现有订阅没有对各格报告金额，资格探针另计。两组 Artec 第一问均超过 8 次，未完成完整修复决定（0/2）；本轮风持只读通过（1/1）。两臂原生证据和流程停止点不同，时间是逐格实测。[真实开销](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/formal_001/COSTS.json)

| 正式格 | 首问双框证据实际入模（秒） | 所需两原图入模（秒） | 已核入模图块（含重看） | 产品拒绝／两问剩余 |
| --- | ---: | ---: | ---: | --- |
| Artec A | 58.592 | 27.612 | 9 | 0、1／6、0 |
| Artec B | 37.172 | 37.172 | 12 | 0、1／6、0 |
| 风持 B | 55.269 | 55.269 | 2 | 4、0／11、11 |

三格模型实际同稿试稿图均为零。B 的第二问第 18 次与绑定前的点对请求文面相同，绑定身份已经改变，实际回了新的评估凭据。各格均未见相同状态、相同参照和实参的精确重复。新增调用主要来自继续对照版本或特征、单独取图库、细查和一次错误参数。产品拒绝和额度前置拦截各记；后者未调用 Blender。第一份审计的图片尺寸容器类型一度导致漏匹配，复核用同一原件恢复了全部图块，原始审计保留。[实际模型收件与逐事件台账](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/formal_001/AUDITED_RECOVERED.json)

**本轮判断**　保留证明成立的一次返回原图与区域短表、绑定后新凭据和对齐不足时的未知表达。模型端仍未给 Artec 试笔留出足够调用，两组均未走完自然修复。候选保持隔离。

## 清理

仅清理本轮已验证为重复或可再生的私有运行文件。2,162 件、1,170,574,200 字节降到 1,405 件、715,476,482 字节，实际移除 757 件、455,097,718 字节。冷开本轮两份工程 .blend，解码本轮 16 张保留图和早期 16 张原图。17 个自有 Blender 端口及关联进程均已释放。三格均没有模型另存件，最终工程稿在交付索引内。[清理收据](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/cleanup_080_receipts/CLEANUP_RESULT.json) · [保留文件索引](DELIVERABLES.json)
