# 102 完整来源、独立场景和容量边界

本目录只负责实物制备、档案核对与模块边界。业务帧、预测、独立可见性、实稿冷开和自然任务由同批其他目录核算。原件根目录为 [source](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/source)。

## 来源与原图

使用 Artec Group inc. / Artec 3D 的 [Face](https://www.artec3d.com/3d-models/face)，许可为 [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)。本机保留[来源许可原文](D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/independent_001/artec_source_license.txt)。本次派生处理包括对齐 076 的 HISTORICAL 姿态，接回扫描 UV 与底色图，制备受控色斑、照相和独立控制。所有操作在隔离副本执行。

- `origin/REGISTRATION.json` 固定 PLY、ZIP、原 JPEG、姿态、相机、光照脚本、实际许可和写入范围。共 150,002 点、300,000 面、900,000 面角。沿用冻结的 `source.py` 逐面按 tn 对应，299,999 条纹理记录的行序与面号不同，检查 153,144 个 UV 索引。3,142 对接缝样本按左上原点与反向的平均 RGB 绝对差分别为 1.801 与 23.672。写入 Blender 时使用 (u, 1−v)。
- `primary_001/ATLAS.json` 是 Blender 5.2.1 LTS 解码后按左上行起 RGB8 校准的 4096² 原图及损伤图，两份均无损 PNG。健康图的 RGB8 SHA-256 为 `20f30c0c8123dfee940e13af5e73fc15b98cecefef1e1cbdcfbc396263ea7025`。受控变色依合同独立核到 197 处，红绿通道按指定阈值移动，蓝通道保持。评分位置表仅留在 `primary_001/private`。
- [正式输入正面](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/source/primary_001/texture/front.png) 和 [斜侧](D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/source/primary_001/texture/oblique.png) 是无标 1440² PNG，采用 076 两台正交相机与 101 摄影棚。材质为 Closest、CLIP、FLAT，Cycles CPU，固定 3 采样、种子 1425、2 次反弹、8 线程，关闭降噪及自适应采样。每个副本分别登记后重开再渲染。两张输入图的压缩字节和完整 RGB 各自列于 `SOURCE_AUDIT.json`。
- `primary_001/PUBLIC.json` 供普通登记使用，含 texture 和 healthy。工程框只用于工程请求。限定同样 175 张原面，另记 126 张紧邻保护面，其余 299,825 面全部无权改。健康照片和校验标签不作模型题面。各场景的 `NATIVE.npz` 存有依赖图更新后的照明矩阵。建灯时生成的 `STUDIO.json` 同 101 字节相同，初始化时的矩阵字段尚未求值。另用 `CHECKS.json` 核对本批五个现场的 45 项照明数据和 101 的真实原生矩阵，逐项相同。

## 独立控制

`controls_001/PUBLIC.json` 含三组完整副本，许可集合和登记主体坐标均保持不变。遮挡片和共享使用者均为附加场景对象，所用图为同场景真实重渲。各自的 `OWNER_CHECK.json` 记录写入前受控样本的 Blender 第一层命中。

| 场景 | 控制与独立观测 |
|---|---|
| foreground | 纹素 (2305,1386) 的中心仍命中原生 73260 面，正面同纹素偏心位置的第一层是前方约 3.000009 mm 的小片，斜侧仍命中 73260。 |
| shared | 两视在附加片中心都先命中许可外的 Independent UV user。它与主体共用同一材质，UV 覆盖整处受控色斑。 |
| wrong_uv | 仅原生 73260 面的三面角 UV 循环错置，其余原生字段和许可集合保持。 |

## 两个实际产品的容量边界

`capacity_001` 为两份固定归档各起一个单独后台 Blender，逐文件核过产品 identity 列出的 244 个源文件。读取工程 `a_002` 和 `b_save_001` 的实际登记及完整 texture INPUT。其余面数、索引、许可和 PNG 测试只在独立模块内构造。没有放宽真实场景的权限或执行业务。原始逐项结果见 A、B 的 `MODULE.jsonl`、`BOUNDARIES.json` 与 `EXIT.json`，计入预期的安全拒绝分别为 29/29 与 30/30。

| 单项 | A 144c8cc57 | B d7d28cba9 |
|---|---|---|
| 实机 175 面登记 | 原始面号超限，拒绝 | 通过 |
| 许可数量与最大索引 | 256 通过、257 拒，99,999 通过、100,000 拒 | 256 通过、257 拒，299,999 通过、300,000 拒 |
| 有原生 UV 的独立面数控制 | 60,000 通过，60,001 拒 | 60,001 通过，300,001 拒 |
| 实物 300,000 面 | 拒绝 | 与已登记的原生数据一致 |
| PNG 与实际读像素 | 2048² 通过，4096² 拒 | 2048²、4096² 通过，4097×16 两种读取途径均拒 |
| 真实底色来源 PNG | 22,441,889 B 已超 16 MiB，拒绝 | 逐 RGB 核对通过 |
| 同 RGB 两张合成图 | 旧档案入口均拒，packed_sha 可正常求哈希 | 32 MiB 档案和打包哈希通过，多 1 B 时两处均拒 |

`packed_sha` 只核打包身份与适用的字节上限。宽 4097 的小图可单独取哈希，尺寸由 `pixels` 与 `archived_pixels` 拒绝。32 MiB 对照用 4096×2730 无压缩 RGB 数据，仅改变 PNG 文本块长度，解码 RGB 一致。复现脚本和每份 SHA-256 保留，原地清理这两份可重建图共 67,108,865 B，见 `capacity_001/FINAL.json`，不要在其他清理阶段重复计数。

实例制备含前后进程耗时分别为主来源 12.210 秒、控制 12.215 秒。容量进程 A 和 B 分别为 11.174 秒与 15.268 秒。四进程均退出 0。容量进程的峰值内存调用未返回数值。各项耗时只作工序记录。

## 复核入口

用本批既有 Python 环境，从本目录读已封存原件即可。两条命令都不会重写实物。

```powershell
python -B audit102.py
python -B verify102.py
```

新建隔离件时先在独占空根目录按下列顺序制备。脚本的 RAW 指向本机归档位置，已有目录不可原地复写。前两项依赖冻结规划对象 a2fcc65b8 和 094 的原始摄影棚函数。最后两项需已有实际工程 ARMED 与产品归档。容量测试重建时要求使用新的 capacity_ 名称。

```powershell
python -B prepare102.py issue
python -B prepare102.py primary_001 primary
python -B controls102.py controls_001 primary_001 shared foreground wrong_uv
python -B audit102.py --issue
python -B capacity102.py capacity_001
python -B verify102.py --issue
```
