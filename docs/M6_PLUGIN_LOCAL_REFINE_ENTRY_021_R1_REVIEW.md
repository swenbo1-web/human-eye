# 风持右眼下精修 · 021-R1 独立验收

**两项接入均通过。** 在配置为可编辑的普通插件会话里，调用方能先看修前与当前笔触的同机位对照，再决定减弱、撤回或保存。保存后即使上一个客户端和工作用的 Blender 都已退出，新客户端仍能查询交付文件是否独立重开成功。此次沿用 021 的同一角色、姿态、已标部位和提拉算法。正式桌面版本为 006。[原接入要求](M6_PLUGIN_LOCAL_REFINE_ENTRY_021_REVIEW.md) · [独立复算结果](../verification/m6_plugin_local_refine_entry_021_r1_review/RESULTS.json)

## 保存前实际看到了什么

021 普通观察的两张局部图只覆盖约 1.36 毫米，取景中心还随笔触移动。R1 的正面和斜侧取景固定，分别宽 31.73 和 33.43 毫米，一起容纳眼下、下睑缘及脸颊过渡。六次实际取图均早于正式保存。22 份 PNG 附件共有 8 张不同的图，按修前、轻档、轻微档和相机逐一比对，全部与独立 Blender 渲染的裁图逐像素一致。放弃旧草稿或外部切换帧后，旧请求得到明确拒绝。撤回再试同一力度，新草稿能复用正确图片。两张局部对照图均为左列修前、中列轻档、右列选存的轻微档，全脸图为修前与选稿两列。[正面局部](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/fixture/client_comparisons/front_comparison.png) · [斜侧局部](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/fixture/client_comparisons/target_angle_comparison.png) · [全脸](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/fixture/client_comparisons/portrait_comparison.png)

## 保存后交出的是哪一笔

同一操作的首次保存答复被主动丢弃。原 GUI 关闭后，新客户端取得另一个 Blender 进程的 7 项核对结果。重复查询得到同一文件，未存的操作返回未知，已损坏的副本核验失败。另两次真实试笔，一次产生 1 对新增穿插，一次有 2 对接触无法确认，均拒绝保存并成功撤回。[客户端读回及文件](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/runtime/primary_002/RESULT.json)

本次独立复核另启 Blender 5.2.1 打开选稿，调节文件里名为 `Human Eye · Local Lift` 的变形层。全力度有 59 点移动，最大 0.24811 毫米。归零后全网格 28,318 点逐位回到 021 修前。半力度最大位移 0.12405 毫米，再调回全力度又逐位吻合 021 选稿。全过程中下睑缘 518 点、对侧眼 483 点及许可区外的坐标保持。读回前后文件字节一致。本次复核针对该姿态，外观尚无本轮用户评分。[可编辑成品](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/runtime/primary_002/delivery/lift-r1-keep-001.blend) · [独立重开检查](../verification/m6_plugin_local_refine_entry_021_r1_review/read_layer.py)

## 成本与下一项判断

单次工程流程从准备到收尾 33.54 秒。首次准备修前图 4.74 秒，每档首次取两视角对照约 3.74 秒，重复看图 0.44–0.52 秒。重复读取省掉渲染，每次仍传约 0.81 MB 的局部图片。提交写盘 0.35 秒，首次独立重开核验 1.21 秒。六次取图累计传送 PNG 7,613,104 字节，含一次按需全脸。以上为真实工程请求用时，模型试用会话为零。

候选具备开展真实模型对照的工程条件。下一项决策依据应是同一模型面对相同首笔时，反馈能否帮助它保留、减弱或撤回，能否交出经独立重开且用户愿意保留的成品。本轮独立核验了 1,042 份原件、11 个提交文件，以及候选源码和按补丁复现的源码各 158 个文件。首次同进程取景触发保护的失败记录已保留。[复算程序](../verification/m6_plugin_local_refine_entry_021_r1_review/recheck_r1.py) · [实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_local_refine_entry_021_r1/REPORT.md) · [原件清单](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/RAW_INVENTORY.json)

## 用户看过文件后的反馈

用户评价选存的轻微档为“还行，但是眼周的皮肤没有完全修复”。记录为外观仍有残留。具体残留位置、成因及最终保留意愿没有单独判定。原客户端第 7 条和第 22 条回复分别核验较强试笔与选稿，两档均通过当时的接触及保护检查，实际各动同一组 59 点，最大位移分别为 0.55135 和 0.24811 毫米。此项核对说明工具的力度范围，无法给出理想皮肤形状。用户要求优先把修复算法做在插件内部，后续先验证插件自身能否生成更合适的笔形。[真正发出的工具请求](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/runtime/primary_002/ordinary/TX.jsonl) · [插件计算位移的位置](D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/candidate/src/human_eye_plugin/local_refine_native.py:407)
