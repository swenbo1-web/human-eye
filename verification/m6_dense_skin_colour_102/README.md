# 102　整脸扫描与 4K 底色预验

[101 独立复核](../m6_colour_protection_choice_101_review/README.md)的两份可编辑交件来自 Lee 同一处色斑。这里改用完整 Artec 扫描，检查能否在原来的两视可见性预算下核实小片皮肤。预验只读，未向普通服务发出业务，未试笔，也未为其他源签发写入许可。

## 源与配准

[Face by Artec Group inc. / Artec 3D](https://www.artec3d.com/3d-models/face)，[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)，[原附说明](/D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/independent_001/artec_source_license.txt)。复用已归档的原始 PLY 与 JPEG。按 076 的 HISTORICAL.blend 姿态和场景尺度对齐，在独立进程内补回 UV 并生成两张直接显示底色的诊断图。保留完整扫描、原面序和原贴图。未改写源文件。

[正面诊断](/D:/HumanEye/runs/M6-PLANNING-DENSE-COLOUR-102/front-7a8eef3ee243d7.png) · [斜侧诊断](/D:/HumanEye/runs/M6-PLANNING-DENSE-COLOUR-102/oblique-fd8cbca342283d.png) · [输入摘要、许可面、两视核验与失败射线](QUALIFICATION.json)

- 150,002 点，300,000 张三角与 076 逐面同序，源到当前姿态的仿射拟合最大差约 0.00000553 场景毫米。贴图索引表有 299,999 行与原面序错开。按 tn 原面编号分派，核实 153,144 个 UV 索引与 900,000 个面角的顶点身份。面 73260 取行 87684。
- 分离的同点接缝样本 3,142 对。按原图左上为原点的平均通道差 1.801，反向为 23.672。使用 Blender UV (u, 1−v)。接缝统计辅助检查方向，实际色值取 Blender 解码的 4096² 字节。无损 RGBA PNG 占 23,535,664 字节。720² 诊断照只用于检查映射，试验采用原机位 1440²。
- 101 版 144c8cc57 在 Blender 内实测三个模块分别拒绝整网格、原图和选区。还需核实 16 MiB 文件门和 175 张隔离许可面中 15 个大于等于 100,000 的原面号。完整普通入口表现由实施另验。

## 可行范围

原正脸框 [970,538,1032,601) 内，检查左上坐标 (2305,1386) 半径 8 的 197 个纹素。先按整张 UV 图包围盒扫 300,000 面，再对 24 张候选面逐纹素检查。304,728 次包围盒比较与逐纹素遍历 59,100,000 次的候选对完全相同，共 605 对。两数是离线工作量，没有用来推算产品提速。

原精确裁剪得到 333 片，涉及 17 个原面。正斜各用 5,100,000 行场景包围盒检查、822 和 778 对精查，完整投影均过可见性检查。另以原生射线复查片内点 666 次，有 14 次命中正确面却落在邻接纹素。两视均通过的纹素 194/197。其余 (2311,1385)、(2311,1386)、(2312,1386) 必须保留。此数衡量可复认范围，修复后果须另行实测。

## 复算

从规划仓库运行下列命令。需本机原件、NumPy、Pillow、Blender 5.2.1 和 101 产品 Git 对象。在副本上复算以保留首次诊断照索引，重渲文件元数据可能不同。

```powershell
& "$env:USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe" -B verification/m6_dense_skin_colour_102/preflight.py
```

[source.py](source.py) 核源文件和面序。[preflight.py](preflight.py) 运行粗筛与独立枚举。[scene.py](scene.py) 在新进程内加载冻结的 Blender 模块，复查遮挡和采样地址。准备阶段曾重复转换纹理纵坐标，首次导入桌面入口缺 Pillow，另有场景对象键不合适。分别按一次纵向转换、仅导入 Blender 端模块和原生对象键修复。没有调整产品阈值。临时目录已回收，两张内容相同的重复诊断照经像素复核后删除。
