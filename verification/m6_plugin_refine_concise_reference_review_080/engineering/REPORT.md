# 080 普通插件工程验收

最终候选 `71983bc4b` 通过普通 Blender 与生产 stdio 工程门。A 固定已验收的 `fe554235c`。本节是操作者工程验证，模型是否看到了这些证据另按 App 和模型实收计。[工程回执、原始线包及可打开的原图索引](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/ENGINEERING.json)

## 真正冷查与原图

| 场景 | A 显式逐点正文 | B 冷首查正文 | 半数上限 | B 原 PNG 合计 | 生产 stdio 整帧 | B 首次往返 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Artec | 13,912 B | 5,131 B | 6,956 B | 3,479,268 B | 4,644,739 B | 1.305 s |
| 风持 | 8,178 B | 4,009 B | 4,089 B | 3,633,598 B | 4,849,323 B | 0.861 s |

A 的未签收会话实际拒绝两框别名，使用确切图号也要先收到原图。调用普通图库收到原图以后，两框和显式逐点都成功。B 从新会话第一条两框业务同时收到短表和两个 1440×1440 PNG，真实 SHA、文件、视角及像素尺寸逐项一致。当前图上两个 Artec 框共发一份当前原图，另发实际同部位比较所用的历史图。暖查保留两个原图的地址及元数据，图片块为零，显式重看则重新发两张。Artec 暖查 0.944 秒，显式重看约 1.32 秒。显式逐点回包 15,237 字节，保留与 A 一致的网格、见证和逐点数值。[A 冷图号拒绝](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/a01/A_artec/COLD_REF_IDS.json) · [Artec 冷查](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/COLD_REF_ALIASES.json) · [风持冷查](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_wind/COLD_REF_ALIASES.json)

Artec 原目标框 56/81 点能核对，56 点均未超 0.021 毫米复量界；原借形框 81/81 点能核对，3 点向内，最大 0.79888 毫米。交换读角色保留原读数，偏移框和明示旧稿供体各按自身原图求值。风持现稿 37/81 个采样点有登记皮肤证据，两稿均为 0/81 可信同材料对应。现稿向颊截线 4/8，旧稿 8/8、实测斜率 −0.02146 毫米/毫米，普通回包明确说明两条单稿曲线不能定恢复方向。双方都保留未知和已有点比较。[Artec 交换读角色](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/ARTEC_REVERSED.json) · [风持错层控制](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_wind/WIND_WRONG_LAYER_CONFIRMED.json)

真实窄前景使受挡采样降至 80/81，明确指明该射线先命中其他对象。切换真实帧及预览形成后，原图库位置按各自失配原因拒绝。歧义返回四个登记视角供选择，错会话、错图、倒序坐标和风持直接试笔均被拒。首版在私有复制图上截去 4,096 字节，整次拒绝且零图片。恢复同一原图字节后，冷状态用确切图号实际签收两张完整原图。原资产两次哈希完全相同。[前景回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/REAL_NARROW_OCCLUSION_BOX.json) · [原图损坏拒绝及恢复](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b01/B_damaged_original/RESULT.json)

## 显式试笔、撤回与另存

在两个独立 Artec 副本上，操作者用冷包指出的实际有变化点对明确换选可信同部位旧稿，经普通点比较、定位、原来源读取、原许可绑定和量测。绑定前的关系凭据被普通评估拒绝。绑定回给原点重比所需的完整请求，新凭据和原凭据不同，实际预览回包指认绑定后的凭据。每个副本各用一次真实笔触。两份工作副本试稿的原生坐标和拓扑完全相同。[绑定前关系拒绝](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/PRE_BIND_POINT_CREDENTIAL_REFUSED.json) · [真实试笔回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/TRIAL_VIA_EXACT_RETURNED_ACTION.json)

固定 524 张未标面的面积加权 RMS 由 0.305150 降至 0.276432 毫米，超差面积由 59.698862 降至 59.457560 平方毫米。实际移动 64 点，位移总量 7.840000 毫米，峰值 0.276682 毫米。729 个许可内原正常点、原硬保护、已绑硬保护及圈外均零位移。外向超差面积为零，最大额外折角 5.749°，无新增超限折角或翻面。普通审查通过实际终态的接触检查。两张近景、同机位修前与试稿整脸等共八张 1440² PNG，经原线包逐张解码匹配同一稿件及四条退出后可开的原图链接。[固定 524 张面复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/UNALTERED_524_FACES_SCORE.json) · [普通保护和接触核查](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/ACTUAL_PROTECTION_AND_REVIEW.json)

撤回格的全部求值坐标和面恢复至笔前。另存格按普通产品保存，通过产品独立 Blender 读回，再由第三个 Blender 进程切换可编辑相对形态键。开启与关闭的全部世界坐标分别精确等于实际试稿和实际修前，拓扑逐项相同，恢复到开启也精确通过。[撤回证据](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_artec/ACTUAL_ROLLBACK.json) · [独立重开回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_save/VERIFY_DELIVERY.json) · [最终可编辑 Blender 文件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b02/B_save/delivery/lift-ordinary-04e6255c0dfe85304041d4afb0b2c51d.blend)

## 成本与首次失败

最终候选工程整窗含关闭分别为 Artec 撤回 98.568 秒、风持 9.910 秒、Artec 另存冷开 81.701 秒。另存格 Blender 及目录分别在 3.620 和 4.375 秒就绪。实际量测 14.727 秒、试笔 20.695 秒、同稿图 9.241 秒、另存 0.838 秒、产品读回 2.607 秒，再开一进程复验 3.965 秒。A 的两个只读全窗为 8.276 和 7.509 秒，用例数各异。完整回执逐调用列出墙钟、正文、图片、原生计数和关闭证据。[分段成本及所有原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/ENGINEERING.json)

首版 `64a60116e` 的真实 Artec 首包 5,348 字节合格，风持 4,497 字节超出上限 408 字节。两格随后均在驱动处理歧义回包时因断言误停，保留真实的选择提示及服务错误标志。候选只精简短表的重复字段和无法成立的位移计数，工程驱动接受已证实的歧义回包。首版原图损坏控制及独立选存另列且保留。最终候选重复同一个已选择的实际点，冷首、保护、图、撤回和另存复核均通过。九个工程槽的所属 Blender 和 stdio 均已正常关闭。[首版 Wind 实收正文](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b01/B_wind/COLD_REF_ALIASES.json) · [首版实际选存](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/engineering/b01/B_save/RESULT.json)
