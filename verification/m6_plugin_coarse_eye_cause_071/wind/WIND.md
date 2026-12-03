# 风持眼下片状色带复看

风持当前眼下的亮暗分界有真实的同材质层叠，亮暗程度也受照明和实际着色法线影响。现有证据足以指出需要放大的位置和表面来源。正常眼下应该有的弧度、应移动哪个层仍无独立参照。此处保持只读。

## 当前画面与来源

使用 068 已交付的可编辑几何稿 01，源 SHA-256 为 4b1b5a3586d86a594644a5a0188349be0e7a7996f0986f885bbcaab1e30d9f29。新 Blender 在正式使用过的相机、真实材料和固定灯光下重渲。三张 1440×1440 PNG 各有 2,073,600 像素，冷进程原样重复和 069 归档逐张比较，RGB 误差均为零。算法普通入口只用公开的四个眼角、同一原生源、相机与已核皮肤材质。下面的画面小窗是独立的事后复看范围，未给排序器。[双眼正面](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/controls_001/baseline/front.png) · [斜侧原图](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/controls_001/baseline/oblique.png) · [全脸原图](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/controls_001/baseline/portrait.png) · [粗输入](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/public/APPROVED.json)

| 私有复看位置 | 首层材质槽 0 / 4 | 第二层换材质，距离不超过 1.5 毫米 | 只移主灯，任一通道变化至少 3/255 | 只停用自定义法线，任一通道变化至少 3/255 |
| --- | ---: | ---: | ---: | ---: |
| 正面 819,769 至 1054,848 | 11,583 / 6,982 | 337 | 12,645 / 18,565 | 17,428 / 18,565 |
| 斜侧 613,766 至 876,838 | 11,952 / 6,984 | 302 | 13,885 / 18,936 | 17,002 / 18,936 |

两个复看窗的首层几何全来自同一角色，没有另一场景对象首先遮住这些像素。337 和 302 个跨材质第二层都从材质槽 4 到槽 0。两材质的原理化 BSDF Alpha 都是 1 且没有接入其他节点，节点树没有 Transparent BSDF。这个数字记录射线穿过的实体层，屏幕上是否透出后层需另外取证。换成统一不透明材质后，小片与若干分界仍可见，两处原材料的贴图和材质各自贡献未分离。[正面四种实渲](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/evidence_001/front_band_compare.png) · [斜侧四种实渲](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/evidence_001/oblique_band_compare.png) · [射线与像素统计](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/evidence_001/RESULTS.json)

正面 (924,787) 至 (924,788) 发生同材质的首层切换。后一像素的首层在一层同材质皮肤之前约 0.237 毫米。斜侧经过相应小片的扫描在相近位置也读出实体遮挡。两像素的正面显示亮度差从原样 −23.80/255 到换光 −28.66/255、法线停用 +25.15/255 和统一材质 −19.00/255。几何原样和独立光照、着色控制共同解释小片随光和法线改变又持续存在的证据。233 个跨原生面与 303 个同面显著亮度阶差可在正面小窗的两个像素轴上逐项复算，两轴计数可以重叠。[小片逐像素深度和亮度](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/evidence_001/PATCH_LAYERS.json)

独立重开按重心材料点核对三处可放大的位置。三者在正面和斜侧都先中登记的同一原生面，误差最大 0.000670 毫米。它们只帮助定位色带，能否据此断定几何异常或恢复理想形态仍未知。对侧在同样的照明和着色干预下也出现明显变化。[三点原生证据](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/witnesses_001/witness/ACTUAL.json)

| 正面像素 | 斜侧像素约值 | 原生三角 / 材质 |
| --- | --- | --- |
| 924,787 | 697,785 | 49918 / 0 |
| 985,814 | 761,810 | 50751 / 4 |
| 1030,809 | 814,805 | 50688 / 4 |

## 成本和原件

六次成功的私有后台 Blender 进程总墙钟 20.526 秒，整图渲染、射线和活动源读回均在内。首次换灯诊断因在临时场景查询的世界矩阵未反映灯位而退出，耗时 2.360 秒。事前固定的主灯位移和取景继续使用，改为直接验证无父级、无约束灯的实际位置与欧拉旋转，之后成功。源及进程内复原逐值核对，零保存，源文件和副本 SHA-256 全程未变。[首次失败](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/controls_001/light_shift/BLENDER.log) · [试验成本与指纹](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind/evidence_001/RESULTS.json)

由固定实施树里的 wind/run_wind071.py 创建私有原件目录并运行 Blender。analyze_wind071.py 复算图像、实际层和三点来源。band_layer_wind071.py 交叉读取两视的几何首层和小片像素。证据根目录的固定公开输入、失败目录、正常回执和图像都保留。
