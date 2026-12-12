# 100 独立评分与真实重开

[工程总表](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/ACTUAL_COLD_INDEX_001.json) 有每次普通回包、物件、原生坐标和照片的摘要。独立渲染脚本只读原件，使用 Blender 5.2.1 后台新进程和独占临时配置。试稿的 QA 活动状态副本只能核该笔能否落地。普通试笔撤回后，仍保留副本供重放。

## 分辨三种变化

普通拍照使用原灯、原相机、原曝光、原滤波器和完整材质。评估时在独立进程复制主体原材质，只有该主体的底色图换为登记的同源纹理。其余使用者保持原图。冷开时，在真正的试稿或另存文件上核对编辑层开启、关闭、重复关闭和再次开启。随后在这个诊断副本上单独关闭间接光或仅渲染底色。它们提供画面变化的解释，不改变严格逐像素保持所依据的原光结论。

评分分别检查每个实际变更纹素的原生面归属、每个发生变化的画面像素与登记色之间的 RGB 三通道绝对误差增减、所有像素的剩余差异。相对参照的误差有一项增大且另一项减小时单列混合。保持原误差的通道不抵消其他通道的变化。框只在圈选的照片上有定义。

| 实际普通试稿 | 版本与动作 | 改色纹素 | 正脸框外成图改变 | 正脸与斜视全图剩余差异 |
| --- | --- | ---: | ---: | ---: |
| [默认旧实参](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/native_A_readback_001/COLD_CHECK.json) | A，撤回 | 195 | 363 | 41 / 44 |
| [原选框](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/native_B_full_005/COLD_CHECK.json) | B5，撤回 | 195 | 363 | 41 / 44 |
| [右半框](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/native_B_half_003/COLD_CHECK.json) | B3，撤回 | 72 | 114 | 2011 / 2216 |
| [另处色斑](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/native_B_holdout_005/COLD_CHECK.json) | B5，另存 | 54 | 265 | 0 / 0 |
| [共用 UV](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/native_B_shared_003/COLD_CHECK.json) | B3，另存 | 195 | 354 | 41 / 44 |

所有原光正脸框外变化都更近，且零反弹与仅底色两项诊断均为零个框外像素。右半框斜视的 (972,610) RGB 绝对误差增量分别为 +1、−11、−9。共用 UV 控制的另一位实际纹理使用者在两视可核的 26,732 和 22,983 个像素都保持原色。B3 的半框及共用 UV 两项没有冒算为 B5 的实机运行。实际冷开合计 8 件，包含 B3、B4 的原框与 B3 的另处色斑。共计 112 张物理渲染，366.047 秒，额外评分耗时逐件记录。

[有符号的正反对照](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/B_ARITHMETIC_REPLAY_005.json) 直接运行固定产品源码中的 compare_arrays。原框反向仍改变 363 个框外像素，这次全部更远。错灯导致 44 近、128 远、191 混合，故不能在错灯条件下据此判好坏。五个普通版本的该函数字节相同，逆向仅作独立评分控制。

## 正式模型的两份只读记录

[第一格](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/FORMAL_READ_ONLY_s01_005.json) 和 [第二格](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/fixture/FORMAL_READ_ONLY_s02_005.json) 都没有试笔或保存。逐次核对真实请求的选框、已登记底色及 195 个纹素与归属后，从同一许可改动的独立重渲图片按各自原框重新评分。两次均有 361 个框外像素改变，逐个更近。第一份答复的斜视原图路径多写了两个字符，按字面打不开。其余四项及第二格四项均可打开。四个当前照片链接共三个有效。实际两张斜侧原图仍按原路径保留。没有将工程层的交件计入模型。

## 复算入口

1. freeze100.py 固定原普通输入、工程动作、健康对照及反向受控色值。run100.py、render100.py 从原生场景独立重渲。score100.py 在其进程结束后才使用私有健康图评分。causal100.py 和 ray_witness100.py 检查独立控制与首层命中。compare100.py 用指定 Git 提交复算通道分类。
2. readback100.py 按普通槽绑定预览、实稿或 QA 活稿副本，以 cold100.py 重开并评分。可用新输出目录复算 `readback100.py b_f_005/texture new_readback_name`。原生 UV 精确裁剪和公共材质复用前批已核验的 optics099.py。strict100.py 检验严格选框回包。summary100.py 汇总实际版本。actual_model100.py 读取正式只读会话，formal100.py 解析普通回包，保存件分支在这两格没有样本。
3. cleanup100.py 复用之前的限定范围核查，按本批 SHA-256 精确清单执行，非本批目录与未在清单内的文件保持。关键首次异常保存原始日志及实物。每个保留 PNG 和 Blender 文件须在清理后重新打开。