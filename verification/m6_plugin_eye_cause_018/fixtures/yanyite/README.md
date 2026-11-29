# 岩屹独立眼下成因夹具

五种当前状态均从同一份真实角色网格独立保存，由不同 Blender 5.2.1 LTS 进程重新打开。源取自 011 已封存的正常私有副本，文件 SHA256 为 `91fa69bc6dc05fabae842c221f98d0803c2fbefad5d7d9ae69408a10033b2b05`。011 记录了原项目中的 `Yanyite_Appearance.blend`。当前和同姿态认可参照共用相机、着色网络、嵌入贴图与实际眼下读区。

- 正面及斜视均有 49/49 个主表面首命中。每个样本用 Blender 场景射线与独立构自原生三角面的树交叉核对，确认原面行和重心坐标。着色法线取同三角角点着色法线插值，几何法线来自实际世界三角。
- 形状项只内移 172 个顶点，31 个正面首命中达到预先锁定的 0.0015 世界单位深度。原始编码角点法线保持，几何改变可导致派生着色方向改变。
- 着色项坐标、原三角几何法线和照明完全相同，40 个正面首命中的着色方向差达到锁定的 3°。光照项位置及两类法线均相同，灯的实际数据变化。
- 正常项与参照坐标、两类法线、灯和 RGB 相同。参照另做一次相同渲染，RGB 逐像素相同。
- 混合项各保留实际单因素对照。固定几何后添加着色改动，局部有 3,295 像素任一 RGB 通道变化至少 4 级。匹配相同的角点着色编辑设计后添加几何改动，有 6,628 像素变化至少 4 级。这两个对照含实际渲染，不将物理外观拆成简单的像素和。

原始 RGB 由保存后重开场景的两机位真实 EEVEE 渲染取得。公开参照图作为 PNG 重新编码，像素逐一校验且不含原 PNG 元数据。普通公开材质名、对象标签和贴图地址不含状态名。原作者着色网络的节点名、节点标签、属性语义和贴图字节在所有状态及参照间完全相同；网络保留原资产的眼部及烘焙明暗相关描述。标签回读对照覆盖场景、集合、对象、材质节点、着色组、图像、文本和库。角色文件、图像及逐状态答案均仅留本机。

## 复算与原件

固定构造参数见 `RECIPE.json`。控制器 `prepare_yanyite.py` 使用现有 006 Python 环境中的 NumPy 和 Pillow，核对源哈希，记录 Blender 的独立运行命令、PID、退出和耗时；原生脚本 `native_yanyite.py` 读取每一份磁盘资产并写出原生数组与 PNG。正式构造采用 12 个各自退出为 0 的 Blender 进程，保留一次角点整数赋值失败。恢复只将 NumPy 整数转换成 Blender 接收的 Python 整数，沿用原已冻结物理条件与已保存的首个状态。另一个标签核对用原文件逐一重开，首轮把 Windows 分隔符格式差异当作地址差异，保留该运行日志，归一化分隔符后实际通过。无模型回合。

- [公开清单](D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/public/PUBLIC.json) SHA256 `013940c628d7f70f98d89ad8f805a69c6b7dee674c572f2d22b2d869db599233`
- [制作及重开索引](D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/private/RESULT.json) SHA256 `949dff138e2511af4df3775bb6d822f17bac4301a45e71ce0505017bd2e267d9`
- [私有独立真值](D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/private/TRUTH.json) SHA256 `cf200e32e12bf32eb5bca6c0bb1e806adc84ce805335bc19a05f7f3b57057934`
- [原生标签回读](D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/private/NATIVE_LABEL_AUDIT_002.json) SHA256 `7aa0ea15584e289972f6a12d0b888f8a086c37600a26ee6b674d7267fd3f6d08`

## 已认可眼下相邻皮肤锚点

候选观察遇到整件网格的宽形状界时，另从已认可参照中核定同机位主皮肤锚点。只读认可参照的实际网格、相机、原生面和参照图，在四个公开可见的下方脸颊像素中取第一个非掠射、最小重心分量不低于 0.05 且场景和原生三角首命中相符的像素。锚点在 [439,410]，与 6,359 个按顶点连接的原三角同组。脸颊锚点只能认定该可见层，眼睑或其他独立层仍按当前实读处理。主公开清单字节保持，新增侧车及参考图定位；不使用任何异常状态制作锚点。复现原生部分使用 `approve_anchor.py`，首次 Blender 脚本导入失败原件已保留。

- [主皮肤锚点](D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/public/SKIN_ANCHOR_001.json) SHA256 `ac8a1b45a7f752a6d508a22af64a1ce62b55e5bd61218518a687c9c79fcbb85d`
- [实际批准参照重开见证](D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/private/APPROVED_CHEEK_NATIVE.json) SHA256 `6b767b9962be6946edeac184a3842c87459e004ca1967085b5d254df91efc22d`
