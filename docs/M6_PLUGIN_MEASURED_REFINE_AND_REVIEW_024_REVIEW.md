# 024 独立复核　模型第一次在 Face 上用插件量、修、看图并选稿

接收有同姿态参照的局部修复、同稿复量和原尺寸变化区域裁图。Face 留下了能在 Blender 调节的模型选稿。风持留下两个技术比较稿，正式模型在该角色上撤回了试笔。五个正式会话均只投一次，其中两个给出终答。正式桌面继续使用 006。[实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_measured_refine_and_review_024/REPORT.md) · [独立复算结果](../verification/m6_measured_refine_024_review/RESULTS.json)

## 修到了什么程度

Face 有授权的同姿态参照。用独立 Blender 重开后的实际坐标，按修前就确定的同一方向、源三角和可写点重新计算。表中“超差面积”按每个源三角的面积分给三个顶点，统计可写区中仍欠修超过 0.105 毫米的部分。“整体误差”是同一组 210 个可写点相对参照的三维距离均方根。

| Face 同一位置及范围 | 修前 | 固定提拉 | 按实测深度提拉 |
| --- | ---: | ---: | ---: |
| 眼周指定点还凹多少 | 2.7791 mm | 2.1154 mm | 2.1011 mm |
| 210 点整体误差 | 1.3050 mm | 1.1616 mm | 0.8774 mm |
| 仍超差的面积 | 163.45 mm² | 163.45 mm² | 127.74 mm² |

两路一次轻档上限同为 0.680 毫米。按实测提拉比固定笔触的整体误差低 24.46%，中心只多补了 0.0143 毫米。单笔从修前向外最多走 0.680 毫米，中心理论上至少还凹 2.0991 毫米。实稿只比这个下限多 0.0020 毫米。即使暂时忽略保护过渡和网格连续性，让每个点自由选择最佳方向，可写区误差的理论下限也有 0.8296 毫米。由此能说明本档的可达范围。换更强档对正常组织的影响，仍须实测。

本法实际移动 144 点，28,985 个原本正常点、硬保护和可写区外都零位移。另存和重开在不同 Blender 进程；形态键关开后修前与选稿的几何指纹逐项吻合。模型选稿的求值网格与独立工程评分的网格相同。模型在 67.30 秒获得六张图片，92.96 秒首次明确保留，120.48 秒完整答复。雷彻过冲题的实测数值约 −1.993 毫米，模型看过八张图，在 86.02 秒明确停止向外提，零写入。这题模型同时拿到了负残差。[可调的 Face 成品](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/runtime/formal_001/face/delivery/lift-selected-024.blend) · [工程实测](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/FACE_PAIR_AUDIT_002.json)

## 模型看到了什么，哪一步中断

逐条匹配普通插件原始回复和模型所在线程、回合的真实收图事件。024 共传入 28 张工具图，风持另有三张作为提问附件的旧图。风持在一个新稿上取了六张图，随后撤回；活稿裁图会碰到 Blender 图像数据块，触发了外部改动保护。模型又尝试了宿主的目录查询，控制器中断，缺少选稿与终答。修正后的取图路径用现有 PNG 直接裁取，两张裁图逐像素等于实际全脸的对应部分。真实施加 0.10002 毫米外部位移后，核验和保存继续拒绝。修正版本已走完工程保存、另进程重开；本批模型用的是修正前的产品。[风持工程恢复](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/WIND_GUARD_RECOVERY_AUDIT.json)

脸颊留出和真零改两题都在首份四张眼周图到达后收到服务端 Bad Request，缺少对脸颊或全脸的模型结论。对照上轮实包有一个可复现细节。023 的 q08 和 024 的这两次，四张 PNG 的顺序、全部字节都相同，合计 5,771,558 字节。每个视角的修前、当前相同，实际仅有两张不同的局部图，三次均中断。023 的 q07 则收了相同四图再加一对相同的全脸，顺利完成。024 的雷彻过冲一题首次四图共 5,802,766 字节，也完成了。现有记录足够定位中断前的输入，也表明相同局部无法区分“脸颊变了”和“全脸零改”。服务端只给通用错误，原因尚未查明。[原始客户端逐格重建](../verification/m6_measured_refine_024_review/RESULTS.json)

实际工程收件中，旧下巴窗口 330 × 330 像素，脸颊新窗口 288 × 288，均为全脸原图精确裁取。两态可见原生三角分别 108 和 36 个。脸颊窗内仅 109 个像素的任一色彩通道差达到 10/255，峰值 12/255。真零改的整张原图逐像素相同。插件已经有能力把这个细小位置交给模型，正式脸颊题在拿到这张图之前中断。后续应先验证把实际变化处送到模型后，它是否能正确定位、判断影响或明确说看不清。[普通入口工程回执](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/impact_runtime_002/RESULT.json)

## 成本、外观与范围

逐件重算 4,684 份原件，共 2,673,955,424 字节，26 项交接指纹一致。两版各 156 份来源与 Git、归档和运行目录字节相符。五个会话的工具回复、收图顺序与任务对应均可重建。全程约 480 秒。实施计分器记录输入 738,099、输出 7,249。独立读取原始通道时发现风持同一回合在中断收尾又出现一条累计用量更新。按五个回合各自最后一条真实记录合计，输入 768,938（含缓存 671,104），输出 7,322（含推理 1,844）。原提交的计分读数保留，差异只涉及风持的收尾用量。费用金额未提供。[复算程序](../verification/m6_measured_refine_024_review/recompute.py) · [正式逐格](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/runtime/formal_audit_002/SCORES.json)

风持没有已认可的健康眼周三维参照。两份稿件可由用户在 Blender 下真实放大比对。构图依次为修前、1 号、2 号，编号对应关系留在私有盲评记录，当前意见待本人补充。技术安全、肉眼改善和是否适合保留分别记录。[正面眼周](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/wind_review_001/02_detail_front.png) · [斜侧眼周](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/wind_review_001/03_detail_oblique.png) · [全脸](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/wind_review_001/01_full_face.png) · [1 号可编辑稿](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/wind_review_001/draft_01.blend) · [2 号可编辑稿](D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/wind_review_001/draft_02.blend)
