# 084 独立复核 · 眼下中心、脸颊过渡与模型交件

**保留从同姿态旧稿复核中心与远端的几何修正。** 普通 Blender 工程有一笔可重开的局部改善，两个应保持正常中心的工况均被拦住。两个自然会话中，A 看稿后交出一份可编辑文件，B 保持原形。两组实际都选了横向截线；新修正的颊向判断由工程验证。B 增加接续操作提示的收益仍待实证。[冻结方案](../../docs/M6_PLUGIN_REFINE_CHEEKWARD_CENTER_DIRECTION_084_TASK.md) · [规划侧复算结果](RESULT.json)

## 插件怎样判断哪里能动

用当前和历史网格的原生顶点、三角形与正斜两视重新取得每条颊向截线的八个材料位置，再与普通服务实际返回值逐项比对。表中正号为向外回到同姿态旧稿所需的距离。最后一列是确实发生的行为。

| Artec 工况 | 中心应移 | 3.5 mm 远端应移 | 普通插件实测 |
|---|---:|---:|---|
| 面 73260，远端正常 | +0.908 mm | 0 | 旧版报负值并拒绝。修正版实际外提中心 0.273 mm，仍差 0.635 mm；向颊侧的前五站改善，后三站保持 |
| 面 73295，两端均偏 | +0.155 mm | +0.206 mm | 若锁住远端，只靠中心恢复坡度，中心需反向移动 0.052 mm。该点的外提准备被拒 |
| 中心正常，只有远端造凹 | 0 | +0.197 mm | 在有效新登记上认回八站，中心零移动，试笔次数保留 |

健康同稿、整段同移、中心本已偏高也保留现状。只遮远端时中心仍可见，八站余七站，方向返回未知。风持的两个区域各有 81 个候选采样位置，跨稿对应均为零，本轮在普通只读入口确认恢复方向仍未知。[原始收发与控制](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/scoring/REAL_ORDINARY_CONTROLS.json) · [冻结源与射线复算](../m6_cheekward_center_direction_084/PREFLIGHT.json)

工程同点、同档的两版试稿逐点相同。固定 524 个未标面相对旧稿的面积加权 RMS 从 0.30515 降到 0.27607 mm，改善 0.02908 mm，超过冻结的 0.021 mm 复量界。64 点共移动 7.840 mm；许可内原本正常的 729 点、下睑 1,115 点、对侧 2,224 点和许可外坐标保持。158 个相关面通过原生接触与翻面检查。相邻 253 对面最大折角增量 5.16°；204 个坐标固定的面角仍有派生法线变化，最大 3.09°。这些量限定了本次对过渡与保护的结论。[工程实存件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/engineering/b04/B_save/delivery/lift-prepared-selection-081.blend)

## 模型选择的稿件

**A 的精确点来自模型圈选与插件测量两步。** 模型先圈画面右侧眼下，插件随区域测量返回框内点 (1012.5, 570)，模型采纳后实际绑定面 73358。横线起伏差为 0.801 mm，中心距旧稿为 0.842 mm。一次试笔实际向外 0.128 mm，中心仍差 0.714 mm。原模型输入在 361.803 秒收齐同稿修前、修后近景及全脸；393.001 秒文字表示倾向保留，417.139 秒实际请求保存，随后普通入口核验成功。另开 Blender 将形态键从 1 置 0 再回 1，全部 150,002 个顶点和 300,000 个三角形复现相应状态。[模型实际保存的稿件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/artec_A/delivery/lift-ordinary-9234436c3be5f46c2219ffe6c3421b0f.blend)

模型稿的 524 面 RMS 从 0.30515 降到 0.28921 mm，差 0.01594 mm，小于该项复量界。仍有 59.594 mm² 超差。原正常点和保护点的坐标零误动；253 对相邻面的最大折角增量为 **4.13°**，超过 8° 的有零对。模型终答写的“无新增折边”应限于这个阈值。原尺寸近景有 6,922 个像素至少一个 RGB 分量相差 4/255，全脸为 520 个；美术自然度留给看稿者。[局部修前](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/artec_A/delivery/open_local_refine_images/559236377e373dc311ae911fff06d8f57213c122a5d325e0895867d5253094a1/closeup-before-707c3c1f9ed5e43b9bea2d43.png) · [局部修后](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/artec_A/delivery/open_local_refine_images/559236377e373dc311ae911fff06d8f57213c122a5d325e0895867d5253094a1/closeup-preview-1afeb6f08c61f41674b9b92f.png) · [全脸修前，与入模原图同字节](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/engineering/b04/B_save/delivery/open_same_draft_review_originals/portrait_before-4e877c20dd70c1208bde.png) · [全脸修后](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/artec_A/delivery/open_local_refine_images/559236377e373dc311ae911fff06d8f57213c122a5d325e0895867d5253094a1/portrait-preview-772975ad2ac0d4c811f28e4b.png)

**B 自己点了两处，实际收到两张 M4 新斜视。** 两套完整原回包和两张不同的 PNG 在第 96.106 秒进入同一个模型输入事件。模型后来采纳框内量出的另一点 (1007.5, 568.75)，面 73271。独立网格复算该点中心距旧稿 0.887 mm、横向起伏差 0.873 mm。最后一笔实际绑定采用了正确的原生面，却把“保护其他正常皮肤”的比较条件也抄进了只收两个具名硬保护组的绑定字段，产品拒绝。后续两次绑定均在转发前用完额度。原生退出状态与入场相同。[逐次调用及额度](RESULT.json) · [正式收发](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/AUDITED.json)

## 下一步应从哪里省下一次调用

| B 的真实进度 | 已有依据 | 18 次中还剩 |
|---|---|---:|
| 第一问，两框回包共同入模，134.718 秒 | 当前和历史原图、候选点与可选力度已到。两框重复送了同一对原图 | 6 |
| 第一问再查可见接缝，168.651 秒发出 | 30 万面的输入触及该查询的网格上限 | 5 |
| 第二问，对该点精确比较成功，254.835 秒 | 一次多带 `include_originals=false` 的拒绝后收到同点数值和可用准备请求 | 3 |

实际零模型 App 工程的末六次依次为准备、试笔、看稿、复核、保存、验证。正式 B 收到精确比较时，只剩三次，走简化的准备、试笔、看稿、撤回也需要四次。**优先测试第一问在两处已经查明后能否结束，以及第二问能否用模型确认的点、参照、保护与所选力度直接准备。** 重看、逐步定位和停手机会均可保留。六次完整保存链已在工程点走通；改选后的面 73271 未实际落笔，其适用性仍需普通入口验证。两个自然会话各两问，完整交件 1/2，样本和交付不同，无法估计提速或通用成功率。[操作者两臂原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/app_gate_002/SUMMARY.json)

## 封存

固定实施提交 `d0fd9bfedd6fcfdb26d5d669d4d31512c35c37c1`。逐份重算 2,129 件、1,094,599,804 字节的清单；清理收据中 1,251 条删除路径均已消失，共 514,291,372 逻辑字节。规划侧另行冷开工程与模型各一稿，重新解码本批 35 条及沿用 16 条 PNG 路径。实施端的关闭收据核到五份 Blender 重开、24 个私有端口释放。复核首遍沿用 083 的单次图片事件判据，漏认 B 合并回传的两图；按原事件类型、顺序、执行和字节复核，两份原文与两张图片均成立，正式会话未重投。[复算脚本](audit_084.py) · [封存清单](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/RAW_INVENTORY.json) · [清理收据](D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/cleanup_084_receipts/CLEANUP_RESULT.json)
