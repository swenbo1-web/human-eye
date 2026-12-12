# 104 输入与单纹素实测

本批的源档位于 `D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/source`。重核入口为 `python -B audit104.py`，它对照保存的 `CHECKS.json` 复算输入、相机、贴图、控制、完整 EXR 摘要、分母及四个进程回执。该命令只读取文件。首次签发记录的 SHA-256 为 `2a8499079bf2e5b33741731b7c2580b5d5b09ac5da5c80c4acf5eab86bdc81ce`。

## 资产与实验改动

- Face 由 Artec Group inc. / Artec 3D 制作，CC BY 3.0。沿用 076 对齐姿态及 102 接回的原 PLY、JPEG 与原 UV。
- Lee Perry-Smith 由 Infinite-Realities 制作，CC BY 3.0。沿用 075 角色与 094 接回的原 UV 和 r169 `Map-COL.jpg`。
- 两处受控底色变化均为既有私有验证夹具的人工处理，来自 103 的 `engineering/inputs/PUBLIC.json`。原资产身份、许可及摘要见本批 `PUBLIC.json` 的 `lineage` 和 `colour_source.reference.provenance`。按对应健康贴图逐通道复核，两组各有 197 个纹素不同。

从 103 的四份独立文件重新打开，主场仅把颜色节点的 Closest 改为 Linear。维持原 UV、FLAT、CLIP、sRGB、直接连接、形态、材质、印入文件的纹理字节、姿态、灯光和机位。保存新副本后由 Blender 重开逐项核对。七项原生数组与归档完全相同。新的 `NATIVE.npz` 增加一个 Unicode 标量 `texel_interpolation`，现场和同源参照均为 Linear。普通登记所需的参照文件摘要取本次 `colour_source.reference.blend.sha256`。原始登记文件及实际照片均独立于旧件。

|来源|底图|原许可面 / 保护面|正面核验框，左上含、右下不含|
|---|---:|---:|---|
|Artec|4096²|175 / 126|[930, 500, 1080, 660)|
|Lee|1024²|32 / 96|[965, 570, 1065, 645)|

`PUBLIC.json` 下的 `cases`、`lee` 分别引用 `primary_001/{artec,lee}/{texture,healthy}`。各档有 `INPUT.blend`、`NATIVE.npz`、`STUDIO.json`、`TEXTURE.png`、`GALLERY.json`、`READBACK.json` 和两张 1440² 无标记原图。原图用原 Cycles、3 采样、2 次反弹、种子 1425 重新出图，两视与旧版的实际 RGB 均有差异。

`CONTROLS.json` 使用本批 Artec 健康参照。两份 `controls_001/{foreground,shared}/OWNER_CHECK.json` 记录真射线与附加物。

- 前景为宽 0.006 毫米的片，正面四角投影都在 73246 面内，左上原点纹理纵坐标均在 1393.00390625 与 1393.5 之间。正面实际挡到重心坐标 (0.35, 0.64, 0.01) 处，斜侧该点可见。两视中原格中心和扩展三角重心仍可见，故只验这两个中心会漏挡。
- 另加同材质的独立物件，使它实际使用同一批 UV。两机位对该物件中心的首层射线均先中此物件。

## 作用半径

`samples_001_inputs/*_PLAN.json` 从变化纹素求出横纵两轴的正负端点，并加上 Artec 73246 见证和邻域。以原方向在原面近拍，只在诊断进程内改成颜色接自发光和零反弹。Cycles BOX、8 采样、65²、32 位浮点 EXR。两档密度分别取每像素四分之一预留量和 0.018 格的测向梯度模长。图和相机、原生面、首层、坐标变换、字节摘要见 `samples_001/{cases,lee}/{texture,healthy}/FRAMES.json`。独立进程复开 80 张 EXR，逐张核 RGB32 摘要。点数按图中像素计，同一纹素有多次观测。

正斜两视实际落在约 (2300.21643, 1393.20311)。四个双线性输入中只有 (2300, 1392) 改色，理论权重约 0.212704。Closest 两视差值均为零，Linear 的前后差折为 sRGB 255 级约 (+10.211, −7.658, 0) 和 (+10.213, −7.660, 0)。这两张近照用来核单个纹素的贡献。原光成图的效果须另核。

扫边界时，沿轴到纹素中心的名义半径为一格，另保留 2⁻²⁰ UV。对每个采样像素，按实际相机和本面 UV 仿射映射求完整像素半宽。只计整像素在面内、已脱离原最近邻格、横向位置距中心小于 0.45 格、没有第二个变化纹素的影响且中心首层命中预定表面的点。首层误差上限实测 0.000065 毫米。边界带包括距边界落在预留量内和像素跨界的项。

|角色|有效像素|新增半格内有差 / 总数|预留量外有差 / 总数|边界带有差 / 总数|未纳入|
|---|---:|---:|---:|---:|---:|
|Artec|64,881|26,591 / 26,591|0 / 29,699|4,736 / 8,591|19,619|
|Lee|55,437|25,084 / 25,084|0 / 25,027|3,000 / 5,326|12,163|

Lee 正面细档 `front_yminus_fine.exr` 左下原点像素 (58, 36) 的中心距为 1.0001414097 格，G 通道仍有约 −0.0001904 级微差。扣除该像素半宽后还超过名义一格约 0.004614 倍预留量。宽档仅按像素中心看，最远有差处超过名义一格 9.5834 倍预留量，实际像素面积仍跨回边界。完整像素足迹在一格加余量之外的 54,726 次测量均为零差。保留 UV 余量和像素覆盖范围。以上只支持本轮指定路径和实测方向，不扩展为其它滤镜、斜率或任意材质的无条件界。完整反例与测权误差见 `sample_check_001/{cases_RESULTS,lee_RESULTS,RESULTS}.json`。

## 重放与成本

首次生成的顺序如下。重放须在独立工作副本中把 `source104.py` 的 `RAW` 改指新空目录并保留同级 103 归档关系。命令用装有 NumPy、Pillow 的 Python，调用本机 Blender 5.2 及仓库中的 094 原生导出函数。文件按独占创建，已封存目录只运行最后一条只读检查。

```
python -B source104.py primary_001
python -B controls104.py controls_001
python -B witness104.py samples_001
python -B read104.py sample_check_001
python -B audit104.py --issue
python -B audit104.py
```

四个私有 Blender 进程分别用时 14.556、10.550、20.702、5.981 秒，合计 51.789 秒，退出码均为 0。每组保留 `SPAWN.json`、`CONSOLE.log` 和 `EXIT.json`。上述时间按启动到退出计算，外部制表与汇总检查分开。制备与诊断未占用模型调用、普通服务或用户端口。
