# 081 · 一次准备明确选定的参照试笔

同期 A `71983bc4b390789764f0b6cec6998238b7896743`，隔离候选 B `aba88a2f5a6509f25032e525fed75e7abd6e4929`。已登记可编辑同侧参照的普通 `human_eye_local_refine` 新增 `prepare_reference_trial`。调用者给出两个已发原图上的具体点、比较特征、保护和合法力度，得到已经过核验的单独预览请求。准备没有写形态键或坐标、没有扣试笔、没有生成照片或文件。旧工具和逐项路径保留。[冻结规则](FROZEN.md)

## 实机准备与安全边界

同期 A 在同一普通入口完成比点、定位、实时范围、绑定、绑定后比点、评估六次业务，合计 **31.941 秒、79,208 字节正文**。B 首次真实回包合为一次业务，**18.407 秒、3,651 字节正文、0 图块**，原生前后各次核验仍实际执行。初次 B Artec 约 18.302 秒在宿主内部，评估占 13.859 秒。显式相同准备可取回同一范围、相同凭据和同一预览请求，首次真实重取约 0.905 秒。保留 A、首版 B 和最终候选分段原件，耗时取各自实测。[同期六步复算与首次 B](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/scoring/ORDINARY_BASELINE_INDEPENDENT.json)

原生比点核相机、姿态、首层、授权面与同材料对应，绑定前凭据只用于定位，后一道评估明确采用此次选择的历史面。等待预览期间只暂存范围和收据。已打开稿、冲突范围、失效原图、错会话、保护点和试笔用尽都保留原状态。实际截断隔离副本的求解参照，前五步均通过，评估明确拒绝变动字节，原合法定位凭据仍可重用。独立普通编码注入和并发控制验证失败时保留原连接器状态，两份请求无法交叉发布。真 Blender 精确重试单列。[组包与并发故障控制](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/PUBLICATION_AND_CONCURRENCY_CONTROL.json)

首次 B 的风持只读宿主启动失败，因为准备模块过早加载编辑依赖。最终版只在编辑准备被调用时加载这两项，原失败和产品指纹均保留。

| 最终 B 原生准备阶段 | 真实秒 |
| --- | ---: |
| 比点 | 0.414 |
| 定位 | 0.326 |
| 当前完整采集和源面区域 | 3.103 |
| 绑定 | 1.632 |
| 绑定后比点 | 0.246 |
| 选定参照评估 | 13.794 |
| 原生总计 | 19.834 |
| 单次普通往返 | 19.901 |

上述撤回工程副本的准备仍是 3,651 字节正文。模拟调用者没拿到第一次回包时，保留第一份真实线包、在相同请求重取后才执行预览。真实重取 1.028 秒，范围和独立预览实参相同，重取前底稿逐点不变。工程 App 实际回包与生产 stdio 逐项核证；候选现场准备的 App 宿主往返 20.284 秒。风持只读程序回归通过。[最终 B 原始准备](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/engineering/b02/B_artec/ONE_REAL_PREPARATION.json) · [模拟回包丢失](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/engineering/b02/B_artec/APPLICATION_REPLY_LOSS_SIMULATION.json) · [真实 App 收发复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/scoring/ACTUAL_APP_PREFLIGHT_INDEPENDENT.json)

最终 B 在两份副本上分别完成实际试笔、同稿原尺寸近景和全脸、审核以及撤回或另存。撤回逐点恢复原坐标与形态键，并保留已花试笔。保存件由独立 Blender 冷开，具名形态层实际开、关、再开吻合对应状态。固定 524 面的 RMS 从 0.305150 降到 0.276432 mm，超差面积从 59.698862 降至 59.457560 mm²，64 点总位移 7.840000 mm、峰值约 0.276682 mm。原本正常点、下睑、对侧和圈外零误动，实际终态未见新增穿插或翻面。两份实测世界坐标和面索引均与 080 同选择的原生试笔一致。[工程稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/engineering/b02/B_save/delivery/lift-prepared-selection-081.blend) · [工程总回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/ENGINEERING.json)

最终 B 的独立保存场准备 19.917 秒。旧式手动六步在 B 仍可用，实测 32.264 秒和 79,208 字节。已有同一合法绑定时实际复用，其准备为 16.937 秒；不同已验证合法目标遇上一作用域时按冲突保留。上述实测是同一点、同配置的工程对照。[独立原生和线包复核](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/scoring/ORDINARY_FINAL_INDEPENDENT.json)

## App 权限与额度

最初 A App 预飞的控制器在向普通服务投递前递归调用自身，原故障已保留。修复后 A、B Artec 与 B 风持三套真实 App 均通过普通目录、调用和资源关闭。新操作只在可编辑候选显示；控制器两臂使用相同阶段名单。对旧真实第 18/19 次和原截止完成实际帧回放。[原帧回放](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/replay_001/SUMMARY.json)

另一次真实两问资格会话先实际收两张原图。第一问调用准备在编辑阶段前拦截，未到生产服务。同线程追问用同实参，在实际服务得到准备正文并由 App 收件。无试笔、截图、保存或原生位移。资格全窗 104.575 秒，两问到终态 46.793 / 48.146 秒。输入 80,681 token（缓存 70,144），输出 1,092，另列于正式任务。[真实阶段资格](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/phase_qualification_001/QUALIFIED.json) · [资格费用](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/phase_qualification_001/COSTS.json)

## 正式模型

Artec B 首问正确区分两框，指出原借形框约 0.799 mm 的内凹并建议查同部位旧稿，实际用了 15 次业务。追问只发一次旧比点操作，回到原目标框的左侧点，收到保护或不在原许可的结果后决定保持现稿。余 2 次额度，没有尝试新准备、试笔、同稿看图、撤回或保存。首次判断到追问实际点选出现反转，属于选区与参照决策失败。[首问](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/formal_001/artec_B/turn_1/FINAL.txt) · [追问](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/formal_001/artec_B/turn_2/FINAL.txt)

Artec A 在追问纠正一次保护名错误，发题后约 169.757 秒实际收到绑定。它随后选择同部位旧稿与右框实测点，在第 18 次、追问后约 230.505 秒实际收到评估就绪。评估依据是 `selected_comparison`，力度是它自行选择的 `moderate`。第 19 次实际试笔尝试在额度拦截，随后追问触及原整格截止仍无最终回答。底稿实际保持。[完整 A 原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/formal_001/artec_A/RESULT.json)

风持 B 收到了两个斜侧原图并保留可打开链接。它正确引用现稿仅开头四站可靠，以及跨稿材料对应不足，却仍把不同锚点的局部截线解释成应当消除现稿前段外鼓。该方向超出测量证据，风持的未知控制未通过。实际过程只读。[风持终答和原图](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/formal_001/wind_B/turn_2/FINAL.txt)

| 正式格 | 两问到终态（秒） | 全窗（秒） | 两问尝试／实际执行 | 实际入模图块 | 输入 token（缓存） | 输出 token |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| Artec B | 258.521 / 49.000 | 316.913 | 15 / 15、1 / 1 | 8 | 574,140（509,824） | 6,993 |
| Artec A | 186.534 / 到期 | 489.448 | 12 / 12、7 / 6 | 12 | 831,278（737,408） | 6,181 |
| 风持 B | 123.209 / 52.085 | 183.538 | 7 / 7、1 / 1 | 4 | 184,763（163,584） | 4,999 |

正式三格六问各投一次，五问实际完成。42 次真往返合计输入 1,590,181 token（缓存 1,410,816），输出 18,173；三个全窗合计 989.898 秒。超时格用量算到最后一次真实通知，整格全窗包含启动及关闭。产品本身的拒绝按 B Artec 1+0、A Artec 0+1、风持 4+0 计；A 另有一次额度前置拒绝。A 第二问的同参复比发生在绑定后，按不同范围身份保留。模型分别实际收到 B/A 正脸原图约 33.085/33.356 秒，风持两斜侧图约 57.695 秒。所有图块均对到原回执与 SHA；同稿试笔图为零。现有订阅无单格金额。[逐项模型真实收件](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/formal_001/AUDITED.json) · [逐问成本](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/consumer/formal_001/COSTS.json)

**本轮判断**　保留普通入口的零位移准备、真实重取和可编辑工程稿证据。正式候选采用为 0/1，两组 Artec 都没有完成模型自主试笔和选稿（0/2），风持只读恢复方向判断未通过（0/1）。三格真实网格均未改变，候选继续隔离。

## 清理和交付

只清理本批可再生的运行目录及验证字节相同的重复输入。1,989 件、984,266,618 字节降至 1,239 件、617,328,237 字节，移除 750 件、366,938,381 字节。新 Blender 进程重新打开可编辑工程稿，14 张本批 PNG 和 16 张既有图库原图重新解码。15 个自有 Blender 租约和端口、14 对直接 App 转发启动记录已核，结束时无相关进程或监听。本批没有正式模型稿件可另存。[清理收据](D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/cleanup_081_receipts/CLEANUP_RESULT.json) · [可打开交付索引](DELIVERABLES.json)
