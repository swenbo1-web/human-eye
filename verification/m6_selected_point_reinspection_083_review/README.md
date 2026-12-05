# 083 独立复核 · 同点斜视与眼下试修方向

正式实验第一次看到模型自己点两处眼下皮肤，由 M4 实拍新的斜视，再由 M6 复认原图上的同一材料点。新版的一次 Artec 会话两次做到。两组 Artec 在继续试修时分别停在不同环节，均没有生成试稿。**复核发现了一处可以用原网格证明的方向换算错误**，应优先处理。[复算数值与原帧位置](RESULT.json) · [实施报告](/D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_selected_point_reinspection_083/REPORT.md)

## 对照组为何停手

A 最终选择正脸像素 (1002.5, 570)，用沿脸颊方向的坡度比较同姿态旧稿。插件读到了对应面 73260，两稿的八个采样站都有证据。距中心 3.5 mm 的远端在面 219218。该面三个原生顶点在两份网格中坐标逐位相同。独立复算确认，当前中心比历史中心向内 **0.907712 mm**。远端的两次查询因输入投影小数略有不同，轴向差小于 0.000001 mm。[A 的普通请求和回包](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_A/service_wire) · [A 最终答复](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_A/turn_2/FINAL.txt)

| 沿登记的向外轴测量 | 当前稿 | 同部位旧稿 |
|---|---:|---:|
| 中心高度，mm | −2.661152 | −1.753440 |
| 远端高度，mm | −0.818949 | −0.818950 |
| 从中心到脸颊的坡度，mm/mm | 0.526339 | 0.266990 |

工具将坡度定义为「远端高度减中心高度，再除以 3.5 mm」。要让所选中心回到参照，中心的向外改变量等于**远端向外改变量 + 3.5 ×（当前坡度 − 参照坡度）**。本例两条独立路径给出 +0.907712 和 +0.907718 mm。普通回包给出 **−0.907719 mm**，据此返回保持原稿。A 与 B 的这段产品源码是同一 Git 对象 `011e468970add4237ab09e592655f2967457135b`。自然任务中 A 实际走过这条坡度分支，B 所查的是横向起伏。[受测源码](/D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_plugin/local_refine_guided_reference_native.py:251) · [独立复核程序](audit_083.py)

因此 A 的停手符合它实收的回包。终答还称“精确点绑定后”，原始业务仅完成比较。+0.908 mm 描述本例在已核参照下的中心差；许可、该笔实际可达的位移、与周围如何接顺仍须逐项实测。远端跟着移动时，坡度差只约束两端的相对变化。两端一起平移也可以有完全相同的坡度。复算程序另保留五个解析对照，涵盖只动中心、方向反转、只动远端、两端平移和零改。它们单独计为数值检验。

## 新版的两张斜视提供了什么

B 先在未标记的 1440 像素正脸上指出画面右眼下及左侧易混淆的边界，随后明确给出两个像素。对每个像素，复核从 30 万个原生三角面计算首层交点，按实机相机矩阵投到新斜视，再查回该材料点。每张图都从 M4 的三次原生请求一路核对至模型实际输入，图片字节一致。[右侧自选斜视](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_B/delivery/open_point_reinspection/e39abda7d1a1964a2784ba0c74d8667357843269924a861232679d0c55e5937b.png) · [左侧对照斜视](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_B/delivery/open_point_reinspection/2c6ca0a77d85b6af15bcc5215197d5b50c7150ccbad4e79879f1577812481ce7.png)

| B 首问的自选像素 | 新斜视复认的原面 | 整数像素中心偏离原点 | 图片入模 | 独立测得当前相对旧稿 |
|---|---:|---:|---:|---:|
| 右侧 (1004, 566) | 73271 | 0.02655 mm | 69.041 秒 | 向内 0.857411 mm |
| 左侧 (445, 468) | 120424 | 0.02918 mm | 157.898 秒 | 0 mm |

85.951 秒时，模型明确用第一张斜视确认了位置，并指出光照太暗。两个目标附近各 31 × 31 像素的 RGB 各通道都只有 56–58。右侧目标在原正脸的相同大小像素窗为 100–129。两种机位与显示条件不同；这些范围描述交付图像的局部可读性。

122.800 秒时，模型已收到自己选框内的同侧历史网格比较，81 个位置可比，32 个向内超过复量界。该回包给出格点 (1002, 577)、对应的历史点以及按原许可准备试笔的选项。第二问在 254.777 秒明确改选这个点，距第一次原点 0.83015 mm。295.205 秒收到精确比较，面 73263 的横向起伏差为 +0.853218 mm。原网格同点轴向位移为 −0.871207 mm，两种量有各自的定义。模型选择的证据来自历史取样；精确落点最先出现在插件回包。[B 第一问原答复](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_B/turn_1/FINAL.txt) · [B 第二问原答复](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_B/turn_2/FINAL.txt)

第一问用了 14 次实际业务，含 8 次直接请求和 6 次 M4 下游请求，其中有 3 次直接请求因参数不合被拒。第二问余下 4 次，首次精确比较缺必需原图，随后取图、比较和定位。最后一笔已到面 73263，下一步检查许可范围的请求在转发前触及 18 次上限。实际试笔额度仍为 1。模型没有调用第一问给出的准备选项；即使走该入口能否完成同稿看图与保存，本轮也没有正式实证。[B 逐笔台账](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_B/COMBINED_BUSINESS_ATTEMPTS.json) · [六笔 M4 原始请求](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/artec_B/INTERNAL_M4_BUSINESS.json)

## 风持、工程试稿与实际成本

| 正式会话 | 实到业务 | 原生结果 | 完整窗口 |
|---|---:|---|---:|
| Artec B | 18 | 两处自选原点复认，确定新的比较点，未绑定、未试笔 | 373.290 秒 |
| Artec A | 10 | 当前与旧稿精确点比较后保持原稿，未绑定、未试笔 | 308.531 秒 |
| 风持只读 | 3 | 网格保持，两张斜侧原图均可打开 | 111.530 秒 |

风持两框各自能量截线，跨稿同组织配对为 **0/81**。插件将恢复方向标为未知，模型读到了这个字段，仍建议收掉外鼓、沿旧稿浅凹回接。这个建议缺实际对应证据。三格均核入场与离场的原生坐标、形态键及静态摘要，全数相同。正式五问均有终答，总输入 1,089,019 token，含缓存 980,736，输出 15,996，按每个会话最后累计实收用量计算。[风持原答复](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/wind_readonly/turn_1/FINAL.txt) · [原始成本](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001/COSTS.json)

普通工程在另一处预先指定的面 73246 对两版各实际试了一笔。两次试稿的 150,002 点与面序一致，64 点移动合计 7.840 mm。固定 524 面的面积加权 RMS 从 0.305150 降至 0.277105 mm，超差面积从 59.698862 降至 59.469014 mm²。许可内原正常 729 点、下睑 1,115 点、对侧 2,224 点与许可范围外均零位移。原生复核对 158 张变形面未检出新增穿插或翻面，坐标固定处仍有 204 个面角的求值法线变化，最大 3.596°。两稿均看过同稿四图并逐位撤回。[普通工程原件](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/ENGINEERING.json)

工程还核了三处旧自选点。父帧取整数像素时两处落到邻面，另一处虽然同面，仍偏离 0.02565 mm。斜视连续射线三处都复认了原面。旧 082 两组模型实收同稿四图的结论经原帧复放保持 2/2；083 正式两组均在试笔之前停下。正式比较只有一对 Artec，会话耗时不能推为等质量修复速度。[082 独立复核](../m6_m4_guided_refine_082_review/README.md)

**后续优先级。** 先用面 73260 的真实请求验证中心与端点的换算。用已知中心向内、向外、仅远端改变和两端一起移动的对照，查误放行和漏放行，缺同组织或远端约束时保留未知。再用面 73263 验证模型能否接续自己的区域选择，到真实试笔、同稿四图与保存或撤回。沿用同一 18 次额度，分别核数值资格和模型实际完成度。本次保留隔离复看能力；风持的理想曲面仍待能对应到同一位置的证据。

083 固定实施提交 `6ef5c0cf342e8f1092f12c2d0d8c69b67f0aa4c9`，最终隔离产品 `67ccca2b309849ca20b94eba6f98d95e3191fc06`。规划侧复算了 1,881 份原件，共 388,576,148 字节。删除回执中的 757 个可重建路径已逐个核实消失，共 500,885,381 逻辑字节。清理后独立解码了 18 张本批图和 16 张沿用图，退出记录覆盖 25 个私有端口。[完整清单](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/RAW_INVENTORY.json) · [清理回执](/D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/cleanup_083_receipts/CLEANUP_RESULT.json)
