# 062　C++ 重写试点验收

G508 重型最近距离首查的完整回执每次省约 **502 ms**，密集场景双图首查省约 **435 ms**。两个场景在最终构建的八个配对窗口中均为 8/8 更快，超过预先约定的 5% 和 6/8 门槛。G60 与装配全场首扫的配对收益都在 1% 内。保留这两处单线程 C++ 实现作为 Windows x64 私有候选，普通扫描和缓存请求按各自的实测计价。[逐窗结果](062_RESULTS.json) · [061 迁移可行度实验](061_REVIEW.md)

## 完整请求

两边均从同一份封存场景分别启动全新的 Blender 和测量服务，每场景八对，基线先行与候选先行各四对，四个场景轮换。首查从服务就绪后写入请求到完整回执读回，包含 Blender 采集、传输、计算和结果交付。双图回执还包含两份 PNG 的传输。从服务启动计时的列包含入口校验与初始化，Blender 已经打开场景。只接收期间无其他现场计时进程的窗口。两列耗时各取八次中位数，节省量与百分比逐窗计算后取中位数，所以两列中位数相减可能得到不同的数值。[现场程序](../bvh_native_062/field.py) · [计时记录](062_RESULTS.json)

| 场景 | Python 首查 | C++ 首查 | 配对节省 | 配对节省率 | C++ 更快 |
| --- | ---: | ---: | ---: | ---: | ---: |
| G508 重型最近距离 | 2,091.91 ms | 1,591.50 ms | 501.88 ms | 23.95% | 8/8 |
| 密集场景双图 | 1,827.54 ms | 1,391.75 ms | 435.20 ms | 23.92% | 8/8 |
| G60 全场扫描 | 359.38 ms | 359.73 ms | 0.83 ms | 0.23% | 5/8 |
| 装配全场扫描 | 432.19 ms | 432.11 ms | 0.70 ms | 0.16% | 4/8 |

| 场景 | 服务启动至首份回执，Python → C++ | 紧随的缓存回执，Python → C++ | 输入关闭至服务退出，Python → C++ |
| --- | ---: | ---: | ---: |
| G508 | 2,943.63 → 2,438.91 ms | 21.90 → 22.33 ms | 107.89 → 108.87 ms |
| 密集双图 | 2,678.22 → 2,243.29 ms | 54.58 → 55.59 ms | 118.47 → 116.97 ms |
| G60 | 1,200.74 → 1,200.29 ms | 20.38 → 20.34 ms | 106.60 → 107.55 ms |
| 装配 | 1,273.24 → 1,275.90 ms | 42.34 → 42.91 ms | 113.18 → 116.67 ms |

从服务启动计，G508 和密集双图的配对节省率分别为 16.96% 和 16.20%。缓存命中时，三项几何查询的物理内核调用数为零，双图的光栅化次数也为零。候选在 G508、双图、装配的缓存回执分别多用 0.24、1.35、1.86 ms（配对中位数），其中装配为 4.78%。装配第一窗的首查还慢了约 205 ms，八窗中有四窗较慢。这组结果支持缩短两种重请求，生产总收益取决于请求分布和缓存命中率，本轮没有线上流量权重。[逐窗耗时与分段](062_RESULTS.json)

## 两处实现和内存所有权

**精确测距。** 061 发现 G508 的 11 个对象对全部走 032 路径。本次基线重放进入三角形对精算 20,488 次。C++ 一次接收当前一对三角形的六个已有顶点，依序执行至多 33 个点面、点边、边边特征测试。每一项计算前照常回调预算与取消检查。遍历、接触判定、规范见证点构造与发布由现有 Python 代码处理。固定宽度精确运算在距离严格变小时才更新，保留相等时先到的见证点。[精确计算](../../native/exact_features.cpp) · [分派与结果转换](../../human_eye_plugin/_native_kernels.py)

每次调用自有两组三角形数据和当前最优值，三者的合计大小有编译期 4 KiB 上限，另外的局部算术临时量按类型定长。六个顶点以外的网格以及缓存仍归原调用方。绝对坐标小于 2⁶⁰ 时，差值小于 2⁶¹，平方范数小于 2¹²⁴，点面高度的平方小于 2³⁷²。使用带溢出检查的 128、256、512、1024 位整数交叉相乘比较分数，各整数的数字直接存放在对象内。输入最优距离的分子或分母超过 512 位、坐标越界或三角形退化时，由 Python 承接。原生路径在超界回退前尚未记账。网格持有期、异常展开与重入分别做了验证。[定长数据结构与位宽界限](../../native/exact_features.cpp) · [边界和重入对照](../bvh_native_062/controls.py)

**双图光栅化。** 对已经裁剪的三角形，C++ 直接在调用方分配的颜色、深度、对象归属和面片归属数组内写入。像素循环使用标量临时量，先核对预算，再写帧缓冲。数组视图由作用域管理，在成功、回退或异常返回时释放。保留原有深度比较、像素中心约定与同深度先到者规则。投影、裁剪和着色继续使用原实现。实测场景含 14 个对象、6,148 个三角形，两幅图合计的光栅化分段从 606.77 降至 179.47 ms，配对节省 70.55%。[像素循环](../../native/attention_pixels.cpp) · [正常渲染入口](../../human_eye_plugin/attention_raster.py)

| 一次三角形绘制的边界框 | Python 临时分配峰值 | C++ 临时分配峰值 |
| --- | ---: | ---: |
| 64 × 64 | 203,464 B | 128 B |
| 256 × 256 | 958,672 B | 128 B |
| 512 × 512 | 1,907,536 B | 128 B |

临时分配实验每个尺寸各绘制九次，表中为中位数。四块输出先行分配，tracemalloc 统计本次绘制可追踪的 Python/NumPy 堆分配。原生栈、已有输出帧及解释器常驻内存另计。几何链路预热后分两组执行 8,000 次，输入和回调的引用数保持一致，两组结束时可追踪的保留增量均为 0 B。[分配实验](../bvh_native_062/memory_checks.py) · [原始峰值与引用检查](062_RESULTS.json)

| 场景 | 服务进程峰值工作集，Python → C++ | 服务进程峰值私有提交量，Python → C++ |
| --- | ---: | ---: |
| G508 | 91.77 → 91.99 MiB | 451.46 → 451.18 MiB |
| 密集双图 | 92.08 → 92.58 MiB | 475.02 → 475.56 MiB |
| G60 | 91.93 → 91.88 MiB | 447.10 → 446.78 MiB |
| 装配 | 91.81 → 91.84 MiB | 450.57 → 451.29 MiB |

服务进程由请求审计中的 PID 确认，原生库按实际映射路径核验，峰值从进程创建累计到第二份回执。密集双图候选的工作集配对增加 0.50 MiB，峰值私有提交量配对增加 0.68 MiB。节省主要体现在消除每个三角形的临时数组与缩短绘制时间。[进程内存与加载身份](../bvh_native_062/field.py) · [逐窗内存](062_RESULTS.json)

## 正确性与实验偏差

- 最终计时含 64 个独立 Blender 实例、128 份首查或缓存回执。G508 和普通扫描逐项比较距离、见证点、排序、覆盖及公开事实。密集双图比较传给客户端的 PNG、从磁盘重读的 PNG 与 NPZ 哈希，以及归属、深度、工作量和公开图像事实。另对历史普通测距、排序、复合关系、无图选区量测和全场扫描核对 24 份真实回执，两条路径的结论一致。[现场与回执复核](../bvh_native_062/field.py) · [032 契约请求](../bvh_ordered/scan_contracts.py)
- 封存输入覆盖 G60 的 66 对、装配的 133 对、折板的 21 对、接触控制的 10 对与 G508 的 11 对，共 241 对。逐对结果摘要一致，四组扫描的续算摘要也一致。G508 的 1,867,779 个检查点按顺序计算的 SHA-256 均为 `657ecf561a169e1edf3b0fbb9736b2f2e4b7356290a888abb5d76f5459b48975`。[封存重放](../bvh_native_062/controls.py) · [逐组摘要](062_RESULTS.json)
- 两个安装各通过 232/232 项回归，跳过、错误、失败均为零。极值渲染夹具在两边触发相同的 NumPy 溢出提示，相关用例通过。增设的差分检查覆盖 450 组三角形（含 52 组退化）、37 个逐项取消位置、38 个预算边界，以及 180 次随机绘制的四个输出平面逐字节一致。另核对了回调重入、注入的 MemoryError 后再次调用、256 次缓冲区复用、四个平面的首尾保护区，以及库缺失和哈希不符。用 MSVC AddressSanitizer 构建后重复运行几何与像素差分检查，进程正常退出，未报告内存错误。[差分与回归程序](../bvh_native_062/controls.py) · [内存诊断程序](../bvh_native_062/memory_checks.py)
- 较早的试编版由基线先在共享 Blender 中采集。G60 和装配当时分别慢 22.28% 和 24.95%，采集段分别从 26.3 升至 90.7 ms、46.3 升至 130.7 ms。同一试编版改用双方各自全新 Blender 后，两项变化为慢 0.80%、快 0.11%。最终构建沿用独立场景设计，保留两套早期对照并按二进制身份分别列出。初版内存探针读到了虚拟环境启动器，因此进程内存表仅采用已核对工作进程 PID 的独立测量。[早期对照与最终逐窗证据](062_RESULTS.json)

## 候选、回退与复算

私有基线为 `9.7.2+bvh060`，062 的开发起点为 061 提交 `dea64abea8cb54cbde4724924f030a8fb5e90e4a`。候选使用 CPython 3.12.14、Windows x64 和 MSVC。受控启动器核验 148 份 Python 文件。与 060 逐项比较有四份产品 Python 源文件涉及改动。C++ 扩展随平台离线包置于候选的私有 `native` 目录，普通 Python wheel 可以单独运行。加载器在持有拒绝写入和删除的 Windows 文件句柄期间验证哈希并加载。完整二进制在另一输出目录重建，SHA-256 一致。[私有组包](../bvh_native_062/install.py) · [库加载器](../../human_eye_plugin/_native_kernels.py)

| 项 | SHA-256 |
| --- | --- |
| 060 产品源码 | `b83efdb0ba66ad188f5379bc89b3d775c5003a651e6df092df1200f7d0e26f9b` |
| 062 产品源码清单摘要 | `0d4f2184ad4e3d5dcff68e61815d707835391e050f5ed97fc775d360115c1ac4` |
| 062 受控入口 | `dbec83a0d4180c62aa6c48931c6fd163cff8c0c5fb92a62d6572d4c15efaf92a` |
| 062 Python wheel | `a54cbee0e17e8ac3ecab5ff29c72f12d57e52d3d4a950417040dbe14e67f86b1` |
| 062 原生扩展，84,480 字节 | `4474be704a9069dab70802852937f50d25b8b6797c14829bda3d9655e4b0f035` |
| 062 平台离线 ZIP | `12df9f34b40b6e91f521d38f7092eee34199a96e9ade2701d5bf107166f14c76` |
| 两次独立复算的结果 JSON | `7184a0d6e848cc567f313ea4ed112b43e1d147a4ea338bf687358d4047ec2fd5` |

本机验收原件、独立进程审计、场景回执及离线包均在 `D:/HumanEye/runs/M3-NATIVE-HOTPATHS-062/final`。回退时将私有服务指回 `D:/HumanEye/runs/M3-BVH-SCAN-060/install/.human-eye/releases/9.7.2+bvh060`。062 私有安装缺少原生库时也可在新启动的服务中使用 Python 路径。实测范围为本机单线程 CPU 和列出的场景，正式 MCP、Hook 及部署未切换。[安装身份与原始数据索引](062_RESULTS.json)

从本机封存的原件重新生成结果可运行以下命令。

```powershell
$python = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$deps = 'D:/HumanEye/runs/M3-NATIVE-HOTPATHS-062'
& $python -I -B benchmarks/bvh_native_062/report.py "$deps/final" "$env:TEMP/bvh062-recheck.json"
Get-FileHash "$env:TEMP/bvh062-recheck.json" -Algorithm SHA256
```

从源码重跑使用新的私有目录。下例依赖本机封存的 060 安装、061 输入、历史测试夹具，以及 Boost 1.87 的 multiprecision 和 config 头文件。头文件的提交依次为 `7e847d47e8196a5cd727445db027a1d0dd940dee`、`5e98c6ddd4d58311b52e8f0fdde38c80c04f70ae`。原生构建使用 C++17、优化和严格浮点，编译身份与源码内固定值吻合后才可组包。[构建程序](../../native/build.py) · [Boost 定长整数](https://www.boost.org/doc/libs/latest/libs/multiprecision/doc/html/boost_multiprecision/tut/ints/cpp_int.html)

```powershell
$run = Join-Path $env:TEMP ("bvh062-" + [guid]::NewGuid())
$baseline = 'D:/HumanEye/runs/M3-BVH-SCAN-060/install/.human-eye/releases/9.7.2+bvh060'
$previous = 'D:/HumanEye/runs/M3-BVH-NATIVE-FEASIBILITY-061'
$fixture = 'D:/hefe/verification/fixes/20261022_attention_cache/live_01/after_snapshot.json'
$buildArgs = @('--vcvars', 'D:/VSBuildTools/VC/Auxiliary/Build/vcvars64.bat',
               '--include', "$deps/boost-multiprecision/include", '--include', "$deps/boost-config/include")
& $python -I -B native/build.py "$run/binary" @buildArgs
& $python -I -B native/build.py "$run/asan" @buildArgs --asan
& $python -I -B benchmarks/bvh_native_062/install.py $run $baseline
& $python -I -B benchmarks/bvh_native_062/field.py $run --previous $previous --independent
& $python -I -B benchmarks/bvh_native_062/field.py $run --previous $previous --functional
foreach ($arm in 'base','cpp') {
    & $python -I -B benchmarks/bvh_native_062/controls.py $run $arm --previous $previous
    & $python -I -B benchmarks/bvh_native_062/controls.py $run $arm --previous $previous --suite-fixture $fixture
}
& $python -I -B benchmarks/bvh_native_062/memory_checks.py $run
& $python -I -B benchmarks/bvh_native_062/memory_checks.py $run --asan
& $python -I -B benchmarks/bvh_native_062/report.py $run "$run/RESULTS.json"
```
