# 102 独立实物复核

本目录复核候选顺序、首层、普通交件、原图和资源。[本机复核原件](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/fixture)包含独立结果及分项耗时。App 预测复算只证明服务端返回的图文。模型收件、决定和终答由客户端另验。

## 全部使用者与三处保留

从 Artec Group inc. 的 Face 原 PLY 重建面、tn 与 UV，核 300,000 个有向面和 900,000 个面角。规划许可清单仅用于断言，SHA-256 为 3e0c33d0ca493df3113d73a3559389fb110c6c06d5b0e3e3f95b230cac5ea8d3。原许可与派生追溯见 source/origin/REGISTRATION.json。

footprint102.py 将 197 格与全体面逐一比盒，共 59,100,000 对。保持 UV 裕量，以有理数枚举单格重心域七条边界两两交点，再验完整顶点集合及顺序。按面号、Blender 底起行、列升序对每一对取 SHA-256，非空片另附每个有序重心三元组。实测普通入口两序列完全相符。

| 穷举 | 数量 | SHA-256 |
| --- | ---: | --- |
| 候选对 | 605 | aa3eb110820676a6bcb72e727a70c25c0f55db9788a6657b772e5a9e7c14af66 |
| 非空片 | 333 | b79c11e80a3666c1651090506e5a738756b69f7023bb37f8be4c4850ac7ef175 |

用两台 076 相机的实际观察方向和独立有理投影基逐片求交。每视 17 面各与全场 30 万面比盒，正面、斜侧再验 822、778 对，分别计 394 次同一原生缝上接触。另向 333 片各打两次真实 Blender 射线，用命中位置反算 UV。14 次命中正确面却落至邻格，涉及左上原点 (2311,1385)、(2311,1386)、(2312,1386)。同一纹素任一片失配即保留。[TRUTH.json](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/fixture/ORDER_001/TRUTH.json) 含两视射线、逐片重心和有序候选。

[OWNERS_001](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/fixture/OWNERS_001) 单独冷开三个负控。前景卡只盖 (2305,1386) 一角，666 条片中心射线均未先碰到它，但正面连续裁剪证实卡片两个三角各有重叠。此格额外保持。另一网格以同一材质使用全部 197 个变色格，冷开后仍保留原材质与贴图，其投影内缩区正面 26,732 像素、斜侧 22,983 像素均零变化。UV 错层实物只在一面出现角点循环置换。

## 普通稿冷核

每行均在单独的 Blender 中打开原件和一份实际交付物或撤回前的只读核验副本。JOB.json 仅传实际场景、登记源、选框、许可和实稿，独立渲染不读预测或健康照片。复用 100 冷核流程，贴图边长按实物取值，对两视均加拍零反弹和直接底色。核全部像素及透明度、原始底色、编辑层开关、位姿、网格、UV、法线、形态键、灯光、材质使用者和非目标对象。Artec 此例无形态键，固定范围外 299,825 面材质索引不动。关层再开层，像素均精确回到相应状态。

| 目录 | 交件状态 | 实改 / 保持纹素 | 独立冷核及重渲秒 | 独立图像计分秒 |
| --- | --- | ---: | ---: | ---: |
| E_save_001 | 普通保留 | 194 / 3 | 43.733 | 1.244 |
| E_revert_001 | 撤回前副本 | 194 / 3 | 50.352 | 1.451 |
| E_legacy_001 | 旧客户端撤回前副本 | 194 / 3 | 59.621 | 1.636 |
| E_shared_001 | 共享者隔离后保留 | 194 / 3 | 43.516 | 1.217 |
| E_foreground_001 | 前景保护后保留 | 193 / 4 | 45.447 | 1.161 |
| E_lee_001 | Lee 回归撤回前副本 | 195 / 2 | 41.479 | 1.430 |
| APP_001 | 真实 App 零模型保留 | 194 / 3 | 61.457 | 1.825 |

各目录 OUTPUT/NATIVE.json 为原生及渲染凭据，COLD_CHECK.json 绑定真实回包和照片，EVIDENCE.json 再核每个使用面、保留纹素、严格框和 PNG。固定框下 Artec 原光两视各有 220、241 个像素靠近登记参考，仍各有 5 个像素未一致。无先前一致处新偏差或单通道变差。正面框外 29 个像素全部靠近，严格条件须停。关闭反弹与直接底色均为正面框内 179、框外 0、斜侧整图 188 处变化。斜侧不套用正面框。Lee 原光正面框外 363 处全近。普通试前图与题图、试后图与独立重渲图的 RGB 均吻合，PNG 字节分别计。共享与前景按保留额外物体的同场登记底色重渲评分，普通裸脸稿另核独立健康照。

## 正式实物

普通格的 [S01_001](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/fixture/S01_001/COLD_CHECK.json) 在全新 Blender 中重开实际 55,460,445 字节 [可编辑稿](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/consumer/m001/1357e946/delivery/lift-colour-2d87e66e0116d6299e0e055b.blend)，开关与重渲用时 41.986 秒。模型自选正面 [960,530,1040,610) 框内 191、框外 29 个像素全近。交付的修前图与题面 PNG 的 RGB 全等，字节不同。

严格格 [930,500,1050,640) 框外有 24 处改变。复算 (911,608) 的原 RGB 为 (113,62,47)，候选和参照都是 (101,63,47)。尽管更接近，其值已变化，应停手。该格前后现场和底色摘要均逐项相同。终答中的两张原图按字节等于题面。两格都检查了同序候选、每纹素所有者、实际登记源和冷开支持的候选像素。详见 [MODEL_FORECAST_001.json](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/fixture/MODEL_FORECAST_001.json)。

## 复现

在本目录用原隔离 Python 加 -B，Blender 路径见 check102.py。下列标签均为原始记录，脚本拒绝覆盖输出。复现请用隔离副本和新标签，引用路径随标签更新。

    python -B check102.py ORDER_001 texture
    python -B controls102.py OWNERS_001
    python -B oracle102.py engineering/b_save_001/texture E_save_001
    python -B oracle102.py engineering/b_revert_001/texture E_revert_001
    python -B oracle102.py engineering/b_legacy_001/texture E_legacy_001
    python -B oracle102.py engineering/b_shared_001/shared E_shared_001
    python -B oracle102.py engineering/b_foreground_001/foreground E_foreground_001
    python -B oracle102.py engineering/b_lee_001/texture E_lee_001 --lee
    python -B oracle102.py consumer/p001/1357e946 APP_001
    python -B audit102.py E_save_001 E_revert_001 E_legacy_001 E_shared_001 E_foreground_001 E_lee_001 APP_001
    python -B forecast102.py p001 APP_FORECAST_001.json
    python -B oracle102.py consumer/m001/1357e946 S01_001
    python -B audit102.py S01_001
    python -B forecast102.py m001 MODEL_FORECAST_001.json

cleanup102.py draft --receipt DRAFT_001.json 仅查看已停的工程实例。最终计划在所有实例结束后另行生成，只按批准的精确摘要清理。保留被引用原图和每种不可替代的字节变体。最终资源核验、删除明细、重新解码和逐件冷开收据见 [cleanup_102_receipts](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/cleanup_102_receipts)。
