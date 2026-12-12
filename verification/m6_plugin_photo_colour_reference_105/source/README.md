# 105 制备与私有留验

本介质根目录为 `D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105`。此处脚本只在制备端运行，不进入求解模块或模型环境。

## 正式可用的输入

- 开发使用 `source/PUBLIC_002.json`，两套场景分别位于 `source/development_002/{artec,lee}`。一套内只有当前 `INPUT.blend`、当档 `TEXTURE.png`、本稿和旧照的原生登记及两视照片、图库、灯光和来源凭据。旧照的登记源为 `PAIR.json`。
- 六项控制用 `source/CONTROLS.json`，每项仅开放本目录。前景及共享控制保留原实物，旧照在含相同附加物的副本中重渲。健康同稿两视原像素应相同。只换光控制调低主灯，登记的照明一致性为假。单视控制的旧斜侧等于当前。两视矛盾控制的旧斜侧由偏色加重的实际材质重渲。后两者是刻意制造的分视矛盾，不能假设存在一致的双视颜色目标。
- 只在两套开发输出锁定后生成 `source/HOLDOUT.json`，结构为 `lee.texture` 及既有框。此时才允许执行留验。独立题沿用 Lee 的许可、健康旧照、灯光、相机和尺度。形状及颜色变化由制备端事先登记，沿用同一题，不按试算结果重新选择。
- 仅提供运行所选一套的资产。健康同稿与换光控制的当前材质确为无损底色，严禁作为其它场景的旧图、恢复凭据或拟合资料。产品及模型不得打开 `vault`、`source/PUBLIC.json`、`source/development_001` 或其它场景目录。此处核验的是发布文件能触及的内容，进程实际读取情况另以运行端的日志为据。

原作按 104 归档延续。Face 由 Artec Group inc. / Artec 3D 制作，CC BY 3.0，沿用 076 姿态和 102 接回的 PLY、JPEG。Lee Perry-Smith 由 Infinite-Realities 制作，CC BY 3.0，沿用 075 角色、094 接回的原贴图。两者保留 104 的 Linear 采样、原网格与同相机原光成像。受控偏色、照明和对照物来自工程副本。

## 隔离与证据

1. `vault/RULE.json` 先登记独立形状、方向、幅度、可见性及评分。新颜色使用未与旧色斑重合的内部位置。每个中心需唯一落在原有许可且不在保护的面内，求实际重心后分别做正斜两次 Blender 首层射线。首次复查错误为自检代码直接用 Blender Vector 减 NumPy 数组，见 `probe_001`。改用数组相减后沿用原封存 `SEALED.json` 和原图，不重选题。实际射线在 `probe_002/RAYS.json`。
2. `vault/FREEZE.json` 摘要 `b9c64e490d118b703155070d38bc9a2a1a4eb9078efa9a754d05212f00ef7987` 约束制备材料、分配规则及评分。开发期独立评分只打开 `vault/DEVELOPMENT_SCORE.json`。三套私有 `SCORE.json` 供锁定后的复核者使用，包含每套的当前、无损登记、独立差异位置。具体键名为 `current`、`clean`、`indices`。最后一项的 NPZ 用左上原点 int32 `yx` 坐标。成绩按整图 RGB 绝对误差核算，未处理的区域保留在分母，另核逐通道、正常皮肤和实物保护。
3. 首次开发发布 `development_001` 保留失败。104 原 PNG 的 Blender 文本块 File 包含 .blend 绝对路径，原渲染目录改短后文件字段还有未使用的旧字符串残段。第二次制备先覆盖残段再写入短路径。仅移除每张照片的 File 文本块，其余块逐字比较。原 PNG 文件 SHA 与本批发布件不同，压缩 IDAT 和全部 RGB 相同。详见 `vault/development_002/PNG_AND_PATHS.json` 与各组同名文件。核对用户拿到的原件时以 105 本次发布件的具体字节为准。
4. 发布前已分别打开原生档和新当前稿核实相机、非颜色材质、网格、纹理坐标、法线、灯光、渲染与姿态，单独登记各项一致性。重开后仅有一个随文件打包的颜色图块，字节等于当稿 `TEXTURE.png`，无外链，无隐藏的完好贴图或旧层。历史 NPZ 提供原生七字段和插值标量，历史图库给出同一登记的照片，未包含历史材质或可反查其路径的字段。具体条件可由 `vault/*/*_PROOF.json` 重核。
5. 运行 `python -B audit105.py` 可与 `vault/DEVELOPMENT_CHECKS.json` 进行只读校验。发布留验后增加 `--released`，对照 `vault/AFTER_LOCK.json`。审核核对每个案例的所有登记引用、独立副本、唯一 PNG 打包、逐块签名、两视原 RGB、相机与当前身份、照明差异和物理目录内文件全集。

## 重放约束

先在独立的新根目录准备私有规则，保留 104 原件的只读身份。使用 NumPy、Pillow 和本机 Blender 5.2。命令均在本目录执行。各批次原件不覆盖。新运行的进程号、时间、Blender 文件摘要和登记摘要会随实例改变。

```
python -B private105.py
python -B release105.py development_002
python -B scenarios105.py controls_001 controls
```

核验首次失败时另需原封的 `development_001`。两套开发输出封存并获得放行凭据后，复核者才可执行下列步骤。

```
python -B scenarios105.py final_001 held
python -B audit105.py --released --issue
python -B audit105.py --released
```

每个 Blender 子进程均由制备脚本独立发起并等待关闭，记录在 `vault/<本次目录>/{SPAWN.json,CONSOLE.log,EXIT.json}`。时间从进程启动到退出，外部索引整理和只读汇总额外计算。本段无模型、真实服务或端口调用。

## 补充窄前景

104 原有前景与本轮估计区不重合。为单独核对保护，`extra105.py` 从锁定的普通 Artec 输出中按 x、y 排序，取首个允许放片的提议。完整前景投影需落在原三角内部、最近邻格以外，仍在该纹素的 Linear 扩展内。选择过程只读本次公开 Artec 输入、`B_LOCK.json` 及普通预测。选定记录见 `vault/EXTRA_PLAN.json`。实际证据为 (2299,1383) 纹素的 u 正向 0.71 格处，原生面 73271，权重 0.29。正面先中离皮肤约 3 毫米的窄片。斜侧及两视的中心射线仍先中 73271。制备侧在点位冻结后才使用同源历史材质，保持同一挡片与相机实拍两组成像。

首发缺少制备端剔除的 lineage 字段，见 `vault/extra_001`。修复调用适配后沿用原选点，以 `python -B extra105.py extra_002` 签发 `source/CONTROL_EXTRA.json`，只开放 `source/extra_002/session`。真实原生首层、双视与当前及历史原图的 RGB 对照、登记文件核验见 `vault/extra_002/{RAYS,COMPARE,COLD_CHECK}.json`。亚像素前景没有改变四张照片任何像素。实际普通预测按独立收件判定。
