# 063 独立验收 · 模型读对了两份 Yunhex 试稿

**保留研究版插件的逐点复量。** 两份稿使用同一个 Yunhex 网格、同两处眼下标注。操作员在 Blender 里各试一笔，模型在各自的场景中只读一次。两次都报对了实际提拉量和离标注下沿的距离。规划侧从原始网格的三角面和两台相机重算，并确认同一数值确实送进了回答问题的模型。[独立复算结果](../verification/m6_current_mark_readback_063_review/RESULTS.json) · [实施记录](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_current_mark_readback_063/REPORT.md)

| 当前试稿 | 画面上方标点，实际外提 / 离下沿 | 画面下方标点，实际外提 / 离下沿 | 按原容差 0.105 毫米判断 |
| --- | --- | --- | --- |
| 轻档半笔 | 0.188 / 0.190 毫米 | 0.071 / 0.073 毫米 | 下方接近，上方还欠 |
| 中档整笔 | 0.377 / 0.002 毫米 | 0.142 / 0.002 毫米 | 两处都接近 |

“下沿”指两张图给出的造型范围中，要求外提最少的一端。轻档两点距上沿仍有 0.355、0.237 毫米，中档均有约 0.166 毫米。两份稿各动了 26,819 个原控制点中的 10 个，下睑保护点、对侧和笔触范围外均无位移。当前网格与早先独立重开的对应实物逐行相同，两次常规撤回也都恢复了修前网格和形态键。没有健康曲面参照，本题无法判定整片外观。[实物、可见性与撤回复算](../verification/m6_current_mark_readback_063_review/review063.py)

062 的四条真实首次请求在旧版全部被拒，这次四条都直接得到逐点结果。去掉“逐点”选项后，旧读法在两版的业务内容一致。在岩屹的真实遮挡对照中，只有被前景挡住的鼻侧标点失去数值，另外两点保留。用完试笔机会仍能读取当前稿，重作预测保留额度已用完的反馈。规划侧逐件核过 1,698 份原件，共 307,550,942 字节，并将两版实测目录各 176 个源文件与 Git 核对。[固定交付索引](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_current_mark_readback_063/EVIDENCE.json)

**模型第一次就读对的前提值得保留。** 两格由宿主在问题后附上本次会话、编辑范围、试稿和标注的真实标识。充分证据分别在发题后 24.313、27.740 秒到达，首次完整有据回答分别是 40.611、42.556 秒。两格都没有图片或模型写入，也没有新旧版速度对照。轻档预飞能证实进程已离开，但未取得各中继独立退出码。[轻档原答](D:/HumanEye/runs/M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063/formal/formal_001/s01/turn_1/FINAL.txt) · [中档原答](D:/HumanEye/runs/M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063/formal/formal_001/s02/turn_1/FINAL.txt)

两笔普通试笔回包本身已经带有针对本稿的完整复量请求；由模型完成上一笔时，可以接着用。新读者只看到普通工具目录时，目录给了配置会话号，没有这两个随稿签发的编号。当前源码还要求活稿复量核对真实范围和试稿。现有证据尚未演示“只说检查当前这稿”能否靠普通只读操作补齐这些信息。064 先验证这条实际使用路径，有充分入口就直接复用。[轻档真实试笔回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063/formal/formal_001/s01/OPERATOR_PREVIEW.json) · [064 方案](M6_PLUGIN_REFINE_ACTIVE_DRAFT_REVIEW_064_TASK.md)
