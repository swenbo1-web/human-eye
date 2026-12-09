# M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096

受控雷彻动作的正常近接通过普通入口和一格自然题。姿态局部修形未达到落笔条件。实际插件已重新识别穿插和范围，也能读回独立的预览授权，但围边拟合和两侧正常姿态未能共同支持许可点的向外修正。本轮无修形交件。

## 冻结输入与作用范围

- 固定合同 `046bf8305dd37139839b7be8054148fd3849aae1`。开始交付 `675db95ac5447686e7a08d42317dc5f5eebc8693`。普通 A `9782fa79d5a3cd7dc0db444c02661bbc0e1d6caa`。近接 B `c7b196f61bec11eb4bca881b435e303f0534be7e`。修形候选 `2529a3fc965929a86fe240ad04993ade6394f617`。
- 同一雷彻骨架、原蒙皮权重和原动作来源上，沿用 095 的人为过程控制。原角色真实动作与这个受控副本分开。写入许可由 696 张原生袖面入射关系限定，裸臂 1,456 张面只用于量测。许可 220 个袖内点，保护袖口、袖根、连接面、裸臂和其他点。单点 / 全笔上限为 4 / 8 毫米。所列区间只在独占副本有效。[公开原件与许可](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/fixture/release_001/PUBLIC.json)
- 求解按原生物料点追踪交线，在完整判为分离的两侧姿态核同侧，再用绕开已碰袖面的围边做局部刚体配准。只有两个方向都支持离开裸臂、且超过围边拟合误差时才计算原生形态键位移。标准线性蒙皮映射由当前骨架读出。先冻结 1/32 帧扫描和最多四次只取奇数 1/256 帧的转折细分。两个指定近接时刻和独立 1/128 帧的中间验收点未用于位移求解。造伤键、健康原网格和私有评分未进入产品注册或模型。[候选源码控制](source_controls.py) · [独立验收冻结](fixture/ORACLE_PLAN.json)

## 普通 Blender 与生产 stdio

| 路线 | 实际回包 | 该槽全程 |
| --- | --- | ---: |
| A 复现 | 49、49.5、50 帧横穿对为 0、7、0。六张原图；编辑 op 在目录缺席，显式请求拒绝。登记表未覆盖 49.34375。 | 5.840 秒 |
| 近接 B 当前 | 49.34375 帧 0.634244674951246 毫米，横穿、相切和共面重叠均为 0，正面和斜视重取。 | 6.458 秒 |
| 近接 B 反向留验 | 49.65625 帧 0.589087055352 毫米，三类均为 0，正面和斜视重取。 | 6.924 秒 |
| 姿态局部试修 | 只读准备成功，`authorize=false` 被拒。明确授权的一次冒烟在 `fit_native_displacement` 停止，零笔、零另存。 | 17.028 秒 |

第一次 A 槽因旧资料绝对路径在当前专用目录之外，初始化前被拒。复制并验证原字节后恢复。第一次 App 零模型预飞在启动宿主前遇到夹具字段缺项，修正预飞脚本后通过。两次准备失败均保留。

试修普通调用的观察、准备、无授权拒绝、真实授权分别用时 1.590、0.317、0.022、7.336 秒，已授权操作原生段 7.054 秒。实际测 38 个姿态，其中 11 个有横穿。取样支持的入端为 49.36328125 到 49.37109375，出端为 49.62890625 到 49.63671875。这是采样间隔。期间连续变化、精确首次接触、实体厚度和穿入深度未知。0 个点取得两侧共同支持的向外解，停在添加形态键前。实际七个现场快照、当前帧、源动作、原形态键、保护区域和文件均保持。保留该候选失败，未换方向、增剂量或重试几何。没有试后角度、边长、速度、接触质量或画面改良可以评分。未运行修稿审阅、试后撤回、另存和冷开新稿。[A 生产回包](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/engineering/a_stock_002/midpose/RESULT.json) · [B 试修完整回包](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/engineering/b_trial_001/midpose/TRIAL_PREVIEW.json) · [普通试修状态](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/engineering/b_trial_001/midpose/RESULT.json)

即使在有编辑许可的 B，单看 49.34375 帧也只返回近接，准备接口回 `unchanged`、零写、无试笔请求。跨会话失配和真实外改均拒绝，原人工外改仍由操作员撤回。沿用 A 的真实前景保留了横穿证据和图像遮挡，姿态改变后旧图引用失效。边界相切控制仍独立。三个附加普通槽全程 9.609、7.132、5.116 秒。[有许可的近接及外改](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/engineering/b_guards_001/midpose/RESULT.json) · [前景与旧引用](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/engineering/a_guards_001/foreground/RESULT.json) · [相切](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/engineering/a_guards_001/touch/RESULT.json)

## 独立验收与自然题

独立 Blender 对 49 至 50 帧的 129 个实样本和 10 个窗外姿态复算原场。原生中点确认七对横穿，两个近接留验均证实正间隙、无横穿。原稿加零位移层的程序控制正确判定原穿插仍在，并在全部 139 个原态核对中读回保护与开关。该控制属于验收器自检。普通候选根本没有写入的层或文件。[原生数值预检](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/fixture/QUALIFY_001.json) · [独立零层控制](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/fixture/oracle_zero_001/READBACK.json)

近接单格采用原六项生产服务加既有细部工具和 Sol/medium。独立复量与原生照片先在真实 App 无模型预飞。正式自然题只发一次。模型实收相同 49.34375 帧正面、斜视两张原图。2 次业务均实际到服务并返回，第一次业务 +31.850 秒。+33.205 秒已入模足够证据，终答 +75.840 秒。全槽 92.214 秒。模型报告 0.6342447 毫米、无横穿/相切/共面重叠、无写、见证在图中受遮。完整覆盖 1,013,376 对，95 对做原精算。独立枚举和普通回包在同一个原袖点选择了两张相邻面，同点到裸臂的精确平方距离一致。2/2 链接可打开。68,474 token，其中输入 66,891、命中缓存 42,496、输出 1,583。现有订阅界面无单格货币金额。[正式原件索引](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/consumer/natural_near_001/near/FORMAL_EVIDENCE.json) · [实际终答](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/consumer/natural_near_001/near/turn_1/FINAL.txt) · [分段成本](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/consumer/natural_near_001/near/COSTS.json) · [共享点与平方距离](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/fixture/REOPEN_001.json)

本批结论为正常近接自然验收 1/1，局部修形普通工程停手 1/1，局部修形有效试稿 0/1、正题 0 次投递。095 原角色自然近接的 0/1 沿用其原分母。未将受控副本结果移作原角色动作的证据。

普通工程共八个独占启动槽和 23 次生产工具调用，准备失败单列保留。近接模型首次可见正确数值 +68.103 秒，两条图链和完整结论齐备 +75.206 秒。试修范围有 220 个许可点，已观测横穿面中只覆盖其中一个。独立状态复核核对了八组普通、App 与真实模型原生记录。[普通成本与收尾总账](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/engineering/ORDINARY_096.json) · [模型实收与可见时间评分](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/consumer/natural_near_001/near/NEAR_SCORE.json) · [独立零改状态核对](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/cleanup_096_receipts/INDEPENDENT_STATES.json)

## 复开与清理

清理 740 个本轮可重建文件，共 558,340,777 字节。该范围由 1,544 个文件降至 804 个，收据随后单独封存。原样本独立 Blender 冷开并重新读回姿态，用户原图链接重新打开。所有归属本批的宿主和监听均已回收。Agent Learning 在本宿主要求重新绑定，本批采用固定本地证据登记。[清理字节与资源核对](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/cleanup_096_receipts/CLEANUP_RESULT.json) · [独立 Blender 冷开](/D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/cleanup_096_receipts/NATIVE_REOPEN.json)
