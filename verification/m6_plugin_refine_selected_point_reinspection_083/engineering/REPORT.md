# 083 普通插件工程验收

真实双宿主工程通过。A 沿用 M6 `aba88a2f` 和 M4 `f0006b46` 的分步路径。B 加入点复查，最终候选 `67ccca2b`。三个位置来自冻结的上一轮模型提名，由工程操作者调用。本节和正式自然使用分开计。[原件与独立射线复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/ENGINEERING.json)

## 从原图位置到实际新视角

| 上轮指定的 1440² 原图位置 | 连续原点的原生面 | A 的 M4 实际父像素及原生面 | A 的采样点与原点距离 | B 在新斜视证实的原生面 |
| --- | ---: | --- | ---: | ---: |
| 1005，580 | 73276 | 列 669，行 386，面 73263 | 0.058809 mm | 73276 |
| 首选原框中心 490，515 | 93614 | 列 326，行 343，面 93580 | 0.026014 mm | 93614 |
| 次选点 1000，560 | 73246 | 列 666，行 373，面 73246 | 0.025650 mm | 73246 |

A 的每个位置实际用 M4 拍同一采样点的斜侧原图并复点，再由 M6 分别复认采样点和连续原点。1005，580 位于取列边界，按尺寸比例会选 670，真实相机选 669。B 也读取真实整数父像素及子像素，另用实际子相机对连续原点重发射线。三个位置均复认同一原生三角、顶点顺序和原材料，独立世界点最大差低于 0.000024 毫米，每份真实 960² 子图均能按线包逐字节和对应原生帧复验。首框仍是读证，实际 M6 料源对照没有写入依据。三角复认只证明所见位置，照片明暗含相机、光照和采样条件。[B 第一处实际回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b01/B_artec/A_EXPLICIT_FIRST.json) · [B 原框回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b01/B_artec/B_ORIGINAL_FIRST_BOX.json) · [B 最终版实际次选点](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/B_EXPLICIT_SECOND_UNIQUE_CURRENT_FRONT.json)

## 原点试笔与身份边界

两个双宿主工程分支都按原 1000，560 连续点，面 73246，显式选择同部位历史和中档。B 的依据可追到复查回包里的同一个当前地址。已核交付快照，准备本身没有动点、产生新文件或消耗笔次。真正单独发出的预览移动 64 点，合位移 7.840000 毫米，峰值 0.281409 毫米。冻结 524 张未标面的面积加权 RMS 由 0.305150 降到 0.277105 毫米，超差面积由 59.698862 降到 59.469014 平方毫米。原正常点、下睑、另一眼及圈外零位移，外向超差面积为零，最大额外折角 5.067°，无新增超限折角和翻面，终态接触检查通过。A、B 的真实坐标和拓扑逐项相同。每格实际看齐八张 1440² 修前及试稿原图后执行审核、真实撤回，全部原生坐标、拓扑、形态键恢复。工程没有另存试稿。[固定未标面评分](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/UNALTERED_524_FACES_SCORE.json) · [带原图的同稿实收](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/SAME_DRAFT_NEUTRAL_ORIGINALS.json) · [真实撤回](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/ACTUAL_ROLLBACK.json)

最终 B 先只交付历史原图。得到实际新斜视后，普通点比较仍因当前正脸尚未交付而拒绝；实际取得当前正脸后，原检查和准备均成功。错旧图、错会话、真实外部变动均被拒绝。实际外改失败前后 M4 日志逐字节相同，未派发观测业务或返回图片。已有真实试稿时再次使用原票也被拒绝，试稿保持。风持回归仍可各量局部，0/81 跨稿对应，恢复方向未知。原始用户文件继续只读。[原图实际交付关口](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/REINSPECTION_DID_NOT_ISSUE_UNSENT_M6_FRONT_ORIGINAL.json) · [外改零派发](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/STALE_GEOMETRY_NO_OBSERVER_BUSINESS.json) · [已有试稿时拒绝旧票](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/ORIGINAL_TICKET_REFUSED_AFTER_ACTUAL_PREVIEW.json) · [风持原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/a01/A_wind/RESULT.json)

## 成本、首次失败和恢复

B 首版三个复查分别为 21.537、18.655、18.452 秒。最终版次选点复查实测 18.762 秒、11,181 字节正文及 407,911 字节实际子图。内部三次独立 M4 业务各为正脸 6.484 秒、斜侧 9.945 秒、实际复点 0.225 秒；原生验证、启动及退出分别有实录。A 的此次同点分步为正脸 7.275 秒、父像素选点 0.194 秒、斜侧 12.035 秒、斜侧复点 0.232 秒；M6 独立复认另计。A 正脸可供多个点复用，本组测量不推算普遍提速。B 的试前准备 20.366 秒，实际试笔 21.885 秒，同稿图 10.165 秒且八张 PNG 共 13,438,854 字节，撤回 0.575 秒。[首包分段](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/B_EXPLICIT_SECOND_UNIQUE_CURRENT_FRONT.json) · [逐业务与资源关闭收据](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/ENGINEERING.json)

A 首轮三份 M4 子图和复点实际收到，第三点送回 M6 的工程驱动因平面投影容差过紧停止，实际误差约 0.000011 毫米。保留全线包，只补第三点和实际试笔。B 首轮完成三份真实复查，在工程驱动断言错误格式时停止；下一次真实外改保护通过，准备已成功，工程驱动误把已交付的斜视 PNG 当成准备新写输出而停止。最终版本修复正脸签收边界，工程断言比较实际输出快照，完成精确试笔和撤回。前三个停止的原件均保留。所有工程所属 Blender、普通 stdio 与短期 M4 子进程已实际退出，本节零模型调用。[A 首轮原结果](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/a01/A_artec/RESULT.json) · [B 首轮原结果](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b01/B_artec/RESULT.json) · [B 第二轮原结果](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b02/B_artec/RESULT.json) · [最终实际结果](D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/engineering/b03/B_artec/RESULT.json)
