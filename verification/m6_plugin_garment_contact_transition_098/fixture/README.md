# 098 独立实物复核

普通 B 在原动作和时间平移副本上都实际创建过临时层，然后由原生检查拒绝并逐点恢复。没有普通另存件，也没有自然正题结果。以下把实际现场停止点、可复算的隔离回放和已知边界分开记录。[普通入口原件索引](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/engineering/ORDINARY_098_FINAL.json)

## 独立时间与有限面

从同一受控 Blender 源将所有原生动作关键帧整体平移八帧。原骨架、顶点、面、单位、原图和只针对登记袖片的许可保持。两个动作有 860 个时间成对以世界坐标和原生编码逐值等同。新时钟的起点与原注册的原图绑定都在实际新 Blender 冷开后重验。30 帧/秒下，相邻可区分原生时间约为 1.271566×10⁻⁷ 秒。[平移动作原件与配对检查](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/SHIFT_PRIVATE_001.json) · [冻结时间](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/independent_001/FREEZE.json) · [860 姿态分别求值](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/baseline_001/BASELINE.json)

入口和出口各有一例。同一浮点32编码的潜在点既可得到相穿也可得到分离，两例均有独立严格有限三角面反例。规划所列另一个边界姿态在当前和时间平移动作中等同。独立核对既包括跨另一面平面的两个严格相反端点符号，也包括三条有限面边的同号条件。对参与每个行列式的四点，枚举各坐标舍入区间共 4,096 个角点。五个原生面组合都有有效证明。[两个同编码反例](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/independent_001/ROUNDING_AND_FINITE.json) · [三个旧边界逐项核验](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/PLANNING_CASES_AUDIT_001.json)

## 普通试笔与独立后验

- 实际 A 的活动预览快照在冻结分母内无可信剩余横穿。其 70 个原来已分离或边界未知的姿态仍发生实际移动，含 097 两处已证的释放尾部误移。正常近接与窗外保持。原宿主实际撤回，独立冷开关／开也逐点恢复。[普通 A 活动快照冷复查](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/A_COLD_001/COLD.json)
- 原动作和平移动作的实际 B 都在第 33 条原生写后检查拒绝。该姿态实际移动 0.000481983 毫米，编码严格横穿 5→0，原生产检查没能证明舍入区间内分离。独立以更紧的局部精确谓词证明同一原生状态的这五对在各自整个舍入区间均能分开。这个独立证明解释了原停止点的保守性。更早一个保持零权的姿态还保留五对可证横穿，因而即使改善这个停止点，现有笔触也未通过。[原动作写后回包](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/engineering/b_transition_current_001/midpose/PREVIEW.json) · [平移动作写后回包](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/engineering/b_transition_shifted_002/shifted/PREVIEW.json) · [写后更紧证明](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/AFTER_GUARD_CURRENT.json)
- 独立后验只用两个已经结束的普通回包中的实际原生方向和驱动键重建了临时状态，收据区中各 33 个普通已执行读回的权重及移动世界点逐值相同。全段每组 860 处中有 187 处严格编码横穿，174 处至少一对在完整舍入区间仍确证，13 处仅能保留编码结果。141 个已相穿姿态有新增已登记三角面组合，其中 136 个姿态的新增组合至少有一对具备完整局部舍入证明。另有 136 个姿态在受影响面与主体非邻接面比较时出现新增严格交线，两项统计可能包含同一面组合。相对于源的全部已分离及未确证姿态、原硬保护和窗外未实动。平移前后的回放世界数组 860/860 相同。[原动作绑定](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/b_refused_replay_001/BINDING.json) · [平移动作绑定](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/b_shifted_refused_replay_001/BINDING.json) · [后验剩余逐项证明](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/B_RESIDUAL_FINITE_001.json)
- 回放两组等间距网格测得源和试稿峰速均为 1.429139 和 1.429412 米/秒、试稿峰加速度 7,440.075 和 15,979.227 米/秒²。入口和出口原生最细网格两边名义峰速均为 2.554408 和 3.613695 米/秒。试稿峰速的舍入下界 1.934806 和 2.404211 米/秒均低于相应源上界 3.736167 和 4.823179 米/秒。回放的速度证据限于实际采样和原生坐标误差；超细步进的高离散加速度不得直接解读为真实连续加速度或外观结论。未核验普通提交、入模图或用户交付。[原动作后验轨迹与速度界](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/b_refused_replay_001/cold/COLD.json) · [平移动作后验轨迹与速度界](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/fixture/b_shifted_refused_replay_001/cold/COLD.json)

已清理 750 份可再生文件，释放 521,118,624 字节。原始输入、现场拒绝与撤回线包、两份后验的绑定和全部逐点证明、实际 A 反例均保留。118 张原图已解码，十份 Blender 逐个冷开。两组注册各六张图也核对了原字节。终末检测未发现本轮的 Blender、其他测试进程或监听端口。[精确清理与复开收据](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098/cleanup_098_receipts/CLEANUP_RESULT.json)
