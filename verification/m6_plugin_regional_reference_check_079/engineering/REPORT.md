# 079 普通入口工程验收

真实 Blender 配生产 stdio 的工程门通过。A 固定 078 产品 `10a046773`，B 是补齐普通 Blender 常驻源码装载后的 `fe554235c`。以下全由工程操作者发起，模型会话单独计。[合并回执与所有尝试](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/ENGINEERING.json)

## 两框的实际读数

| 角色及来源 | 双视、同材料位置 | 在已测点上的变化 |
| --- | ---: | --- |
| Artec 原目标框，现稿正面 | 56/81 | 56 点均在 0.021 毫米复量界内，25 点缺证 |
| Artec 原借形框，现稿正面 | 81/81 | 78 点在复量界内，3 点向内，最大实测 −0.79888 毫米 |
| 风持候选目标，现稿斜侧 | 37/81 同层可见，0/81 可跨稿对应 | 44 点首先命中未登记皮肤，其余缺原生材料对应 |
| 风持候选参照，历史斜侧 | 81/81 双视表面，0/81 可跨稿对应 | 历史材料未登记，两稿无可靠同材料位置 |

Artec 两个框交换角色后各自采样、源、读数逐项相同。换为历史供体时该角色保留真实旧稿身份，变化轴保持现稿减旧稿。重新请求调过位置的新框、原 078 的 A 近景框和原点、对同一现稿框作双重指定均走真实入口。按需逐点回包保留原读数和采样点。A 拒绝这些实际带框的错参并接受旧点选。测试使用包含端点的规则；规划侧均匀格中心的四点结果来自另一组位置，避免并入本次三点统计。真实 0.3 毫米窄前景恰在一条采样射线前，两角色均从 81/81 降至 80/81，原点比较也明确不可见。倒序、越图、过宽和未取得图片均早退。[Artec 双框原回包](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p03/B_artec/REPLAY_B_TWO_BOXES.json) · [窄前景覆盖](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p03/B_artec/REAL_NARROW_OCCLUSION_BOX.json) · [按需逐点回包](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p03/B_artec/ARTEC_POINTS_DETAIL.json)

风持区域代表点向颊截线在现稿仅 4/8，历史 8/8 实测斜率 −0.02146 毫米/毫米。横线在区域代表点则为现稿 13/15、历史 15/15，历史弦差 −0.69618 毫米。原有另一位置的横线仍可测，现稿 15/15。这个局部的两稿组织差仍未知。真实错层和风持直接试笔按各自原因拒绝。[风持原回包与原截线](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p03/B_wind/RESULT.json)

## 真试笔和复原

操作者改选原借形区里回包指出的一个真实变化点，明确选择该点的同部位旧面，再走原生定位、重新绑定、普通量测及明示试笔。从当前自身选择时无差，换另侧当前面时仍未知，均不提供旧稿修形路线。装入或移去前景、两个区域查询和量测阶段，当前真实几何及试笔次数保持。实际预览绑定至新选关系并消费一次额度。活跃时原图已过期，正常看稿和审核时当前预览不变。[真实选择回包](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec/REBIND_EXPLICIT_POINT_COMPARISON.json) · [普通审核与接触覆盖](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec/ACTUAL_PROTECTION_AND_REVIEW.json)

原 524 张未标面面积加权误差由 0.305150 降到 **0.276432 毫米**，超差面积由 59.698862 降到 **59.457560 平方毫米**，外向超差面积仍为零。实际移动 64 点，总量 7.840000 毫米，峰值 0.276682 毫米，729 个许可内原正常点、原硬保护、重绑后的硬保护和范围外均零位移。已核受影响的 158 个三角及 253 条邻边，最大额外折角 5.749°，无翻面。普通审核的终态接触检查通过。相邻固定坐标的派生法线变化和外观仍按实图另看。真实撤回后的原生求值坐标和面逐项回到修前，额度保持用尽。本工程槽没有执行另存。首次实笔和补齐照片的第二次工程链在三个状态下的所有原生数组逐项一致。[固定评分域独立结果](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec/UNALTERED_524_FACES_SCORE.json) · [普通真实撤回](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec/ACTUAL_ROLLBACK.json)

八张实收线包原图均按稿号、像素和散列复验，全部 1440×1440。图库回包和试稿原图有独立路径。普通 Blender 退出后，新 Python 进程重新打开四条交付链接，核对和实际传来的 PNG 完全相同。相同机位至少 4/255 的变化像素为近景 17,371、斜侧 1,935、整脸 1,880，外观去留留待实际判断。[同稿原图及可开链接索引](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec/INDEPENDENT_NATIVE_AREA_AND_PNG_REPORT.json)

## 运行代价与首次失败

Artec p03 双框首包 1.028 秒及 8,410 字节正文，区域内核 0.539 秒。按需逐点回包 0.848 秒及 13,912 字节正文，实际重新建一次历史树并重算，两个请求均零额外图片、零写笔求解、零消耗额度。风持双框首包 0.605 秒及 6,317 字节正文，随后横线 0.718 秒。p04 的 Blender 准备 4.519 秒，普通工具目录就绪 5.662 秒，首包 1.788 秒，按原动作量测 16.693 秒、试笔 26.500 秒、同一稿八张 PNG 到客户端 15.479 秒共 13,434,681 字节、审核 1.324 秒、撤回 0.620 秒。各格整窗含属主启动与关闭，A Artec 15.861 秒，A 风持 16.168 秒，B 风持 21.995 秒，B Artec 全控制连首次试笔 110.759 秒，补齐看稿的真实试笔链 106.631 秒。不同工程用例数不作性能比。[逐调用原始计时与正文](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/ENGINEERING.json)

p01 两格的驱动对实际合法拒绝码断言错误，p02 修正后两个 A 格通过。p02 两个 B 格暴露隔离常驻源码清单缺模块。候选补齐清单后，p03 Artec 的原生试笔、读回和撤回成立，但前缀断言误停在看图前。p04 保留同一候选和同一个运行时发现的点，重做最短工程链补齐照片和审查。此前失败及它们已产生的证据均保留。九个自有 Blender 和生产 stdio 实际退出并释放监听，无模型调用。[失败和关闭原件](D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/ENGINEERING.json)
