# M6 082 · 从无标记正脸选点到同稿试修

M4 跨视角复点与 M6 同面复认已通过工程和真实 App 资格。唯一可选 M4 的正式会话没有调用它，联合路径的自然采用为 0/1。两份 Artec 文件均已独立重开，几何结果逐顶点相同。原 480 秒内只有 A 完成验证并把文件链接交给用户，B 到截止仍无终答。风持完成只读取证，终答的建议方向缺同组织证据。

本轮比较普通 M6 与同一 M6 加可选 M4 实时斜视。Artec A、B 共用同一无标记 1440 × 1440 正脸、当前扫描和历史稿。风持只读验证哪些皮肤实际可比。正式模型采用既有 Sol/medium 订阅。每格在普通 App 同会话投两问，总限额 18 次场景业务、480 秒。第一问只读，第二问仅在 Artec 的原许可内可试一笔。产品、题面与原图由规划提交 `85a03217aa10f2d0de050d77439d0456b7dd1de6` 冻结。[固定方案](D:/CodexStorage/worktrees/1212/hefe/docs/M6_PLUGIN_M4_GUIDED_REFINE_082_TASK.md) · [用例与摘要](D:/CodexStorage/worktrees/1212/hefe/verification/m6_m4_guided_refine_082/CASEBOOK.json)

## 普通工程入口

M6 用 `aba88a2f5a6509f25032e525fed75e7abd6e4929`，原源摘要 `57989ab9d8a32176ceb0918eec394630d86347080691d1ec647257f2647d9fe6`。M4 用已验收的 `f0006b46f668d81c7452b84a261b1eb62fc4aa7a`，原源摘要 `2f20a3f9f5f440cc6e784ed28c64700015b3c397b58a1000e214538d9c6ff1c6`。两边使用已有生产 stdio 和普通 Blender add-on。Artec 镜头正视位姿和正交宽度相等，M4 960 方图和 M6 1440 方图有各自的像素约定。重复核验的目标仍由调用者给出。地址转换只绑定当前原图、实际首层位置和有效相机。历史稿的对应和写入许可由 M6 核实。

| 工程项目 | 实测 |
| --- | --- |
| M6 Artec | 主点验证同组织及可编辑性，保护点无写入资格。试笔移动 64 点，取得同稿原图并精确撤回。全程 66.332 秒。 |
| M6 风持 | 两区可读，历史对应不足，修形方向保留未知。全程 8.048 秒。 |
| M4＋M6 首次合用 | 原生正脸成功。恢复 1440 后再切回 960，M4 先前的帧拒绝复点。保留 15.540 秒的原失败。 |
| M4＋M6 连续取证 | 原生正脸主点、保护点、偏移点及真实斜视复点均由 M6 重读。实际变更帧或外改后，两端都拒绝旧证据。复用同一 M6 限制完成试笔、看图并精确撤回。全程 100.840 秒。 |

Artec 工程 B 的 92.662 mm² 未标域，RMS 从 0.305150 降至 0.276368 mm，超差面积从 59.698862 降至 59.455874 mm²。正常点、睑缘、对侧和许可外均零位移，接触及翻面检查通过。相邻折边最大增量 5.802°，无新增超限。A 与 B 的目标点由两次原生取点得到，有极小浮点差。两笔移动同一 64 点，最大坐标差小于 0.000001 mm。工程操作者均选择撤回。读数适用于这笔工程试稿及冻结评分域。[工程汇总](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/ENGINEERING.json) · [首次拒绝](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b01/B_artec/RESULT.json) · [实机联测](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/RESULT.json) · [当前点的原生回读](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/engineering/b02/B_artec/POINT_HANDBACK.json)

## 实际 App 资格

两组共用同版本 M6 编辑宿主及冻结首图。B 的另一个隔离 Blender 提供原生 960² EEVEE 取景及后续斜侧。每次实际 M4 业务前均锁定双进程业务入口，核对两份当前几何、可见源网格、材料槽、帧与已登记相机；M6 仍从编辑宿主取得测量、试稿和图。B 的第一次 App 预飞在首笔 M6 请求因隔离转发器缺少导入而中断，未到生产工具。修复后两边真实 App 均收到与题面附件逐字节相同的 1440² 正脸。B 经 App 真实正脸取点再由 M6 读回同一面。实际移动编辑侧网格后，同一 M4 旧帧在转发前被拒绝。精确复原后原请求恢复。两次尝试均保留。[A 原回执](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/app_preflight_a_001/artec_A/RESULT.json) · [B 首次失败](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/app_preflight_b_001/artec_B/RESULT.json) · [B 实际资格](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/app_preflight_b_002/artec_B/RESULT.json)

独立资格会话的原始入模记录包含 1,740,056 字节的题面 PNG 与 450,712 字节的 M4 新拍 PNG。第一问实际业务 1 次。第二问的 M6 两次读取占用同一账本的第 2 和第 3 次。第二问第一次读取后，模型的 JavaScript 图像处理调用报错，第二次实际读取完成。原资格校验脚本只容纳两次业务，改用同一份原件重算，资格会话投递次数维持 1。两问分别用时 54.388、81.956 秒，全槽 151.550 秒，累计输入 96,580 token，其中缓存 64,896，输出 1,461。订阅未提供单题货币成本。[同线程续计与图像证据](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/auxiliary_001/QUALIFIED_RECOVERED.json) · [实际用量和退出](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/auxiliary_001/COSTS.json)

## 自然任务

Artec 两格都在首个候选提示之前确实收到同一份无标记 PNG。A 首问自主指出画面右眼下 `(1005,580)`，实际原生面 73276，同组织比旧稿低 0.826 mm。B 首问优先提名画面左侧的宽框，框内 78,591 像素没有命中冻结凹陷域。同一首问的次选 `(1000,560)` 命中另一真实变形点，原生面 73246，比旧稿低 0.646 mm。B 在第二问先尝试图左范围，M6 拒绝超许可的准备请求，写入为零。随后 A、B 都通过普通 M6 的提示选到原生面 73242 并生成试稿。B 的可选 M4 在正式会话没有实际调用，联合链采用为 0/1。[A 实收](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/RESULT.json) · [B 实收](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_B/RESULT.json)

两位模型都在提交前实际收到同一试稿对应的修前局部、当前局部和当前整脸。两格均缺单独的同机位修前整脸，完整修前／试稿四图通过为 0/2。两位模型均调用了提交。B 的第二问仍按原截止超时，普通客户端的后置校验拒绝，磁盘选稿另按独立冷开核验。只保留本批各槽的第一次结果。

B 的真实保存回包在截止前约 8.24 秒由生产服务返回，完整保存身份在截止前约 8.22 秒进入模型。后置查询发生在原截止后，未到生产服务。两份已存文件均在新 Blender 进程重开，具名形态键 1→0→1 分别恢复所选稿、原网格与所选稿。150,002 个顶点启用坐标、关闭坐标和面顺序在两份成品间逐位相同。正式两份同为 64 个移动点、未标域 RMS 0.305150→0.276844 mm、超差面积 59.698862→59.470370 mm²。原正常、硬保护和许可外坐标均未动，新增穿插、翻面和超限折边均为零。固定顶点处仍有 204 个角的派生法线变化，最大 3.436°。这是形状与保护验收，外观取舍由用户决定。[独立复算](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/scoring/FORMAL_FINDINGS.json) · [B 保存时序](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_B/REAL_MODEL_SAVE_PENDING_COLD.json)

风持原回包在现稿横向和颊向分别取得 13/15 与 4/8 点，旧稿为 15/15 与 8/8。模型说明跨稿同组织配对 0/81、末段缺测、整片无法定形，并提供两稿斜侧原图。它最后仍从两条分别归零的截线推定应该把现稿压向更平缓的下降。形状差异有测量依据，定向修形缺少同组织证据。该格只读通过，定向判断失败，真实网格零改动。[风持两问回执](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/wind_readonly/RESULT.json) · [模型最终答复](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/wind_readonly/turn_2/FINAL.txt)

| 正式槽 | 首问／续问 | 实到场景业务 | 全槽耗时 | 输入／缓存输入／输出 token |
| --- | --- | ---: | ---: | ---: |
| Artec A | 42.314 秒／377.155 秒，均有终答 | 0＋11 次 M6 | 439.866 秒 | 688,371／582,656／4,333 |
| Artec B | 29.047 秒／到共享绝对截止，续问无终答 | 0＋16 次 M6，0 次 M4 | 495.024 秒 | 713,629／589,440／5,369 |
| 风持只读 | 146.472 秒／56.172 秒，均有终答 | 7＋1 次 M6 | 211.368 秒 | 196,923／165,120／5,756 |

正式共三格六问，5/6 有终答，实际业务 35 次。订阅侧实际记录合计输入 1,598,923 token，含缓存 1,337,216，输出 15,458。表内全槽含开关宿主与收尾，B 仍使用原 480 秒模型窗口。另计上文的资格会话与零模型预飞。没有正式模型消费 M4 的配对，因此这次没有测到其对自主定位、最终交付或速度的增益。[正式原始成本](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/COSTS.json)

## 文件与收尾

- Artec A 在正常时限内另存、通过普通校验并交付终答链接。[可编辑文件 A](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/delivery/lift-ordinary-2a510928b94eb499451be2d5fa68137e.blend)
- Artec B 在时限内另存，正式答复超时。文件由独立 Blender 复核后在此交付。[可编辑文件 B](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_B/delivery/lift-ordinary-3a0b217bbe50610623ecbee7e7a53eda.blend)
- 各稿原像素局部、正脸和斜侧图及风持两份原图见交付清单。[图片与摘要](DELIVERABLES.json)

删除本轮可重建文件 292 个，共 349,024,202 字节。纳入同口径清理统计的文件由 1,766 减至 1,474，字节由 911,057,742 减至 562,033,540。清理后再次冷开两份 Blender 文件，实际解码 18 张本批图和 16 张保存的历史原图，复核全部摘要及 16 个私有端口。没有残留实验进程或监听。正式桌面、M4 分支和原资产未动。[逐项清理与重开](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/cleanup_082_receipts/CLEANUP_RESULT.json) · [原件清单](D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082/RAW_INVENTORY.json)
