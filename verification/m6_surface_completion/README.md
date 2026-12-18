# 可独立复算的局部恢复研究

先看 [结论](REPORT.md)。所有命令在本目录执行，不要求用户工程、Blender、网络或运行中的插件。验证程序以归档数值为输入。运行环境为 Python 3.12.16、NumPy 2.3.5。仅重新搜索需要 SciPy 1.16.3 和 Clarabel 0.11.1。

```text
python -IB sharp.py
python -IB check.py --quick
python -IB check.py
python -IB check.py --solve
python -IB rim.py
```

- [sharp.py](sharp.py) 单独核实两边的证据。使用尚不存在的新输出路径作为位置参数可重建 [threshold.json](threshold.json)。核实只需要 NumPy。
- [check.py](check.py) 检查 [trials.zip](trials.zip) 原始字节、二次评分程序、先验方案、注册来源和两套表。快速模式只校验摘要、简单计数和临界试件。默认独立重建每一笔所声称的约束、整片收益与真实越界。带 `--solve` 重新搜索全部 25,812 组，检查是否提出、固定面数量、剩余可动点数与具体量化动作是否全等。可用 `--study head` 或 `--study dev` 分组复核。依赖装在独立目录时可传 `--lib` 指向受信依赖。原环境全量复算耗时 231.34 秒，不同线性代数库可能影响浮点搜索。固定结果的独立核验不依赖优化器。
- [rim.py](rim.py) 从已核实的高度重建第二项压力测试，每一笔在污染边界的原假设下重新核验，同时检查可否用圈外错误解释。用 [leak.py](leak.py) 加受信依赖目录、新归档路径两个位置参数可重新搜索。它们是事后开发对照。
- [原件索引](EVIDENCE.json) 列出每份文件字节和摘要。归档内 `head` 与 `dev` 含原始状态、高度格与面号、重心、当前观测、选题键、提议和复核结果。两份登记资料见 [图像位置](heads.json)、[扫描位置](study_sites.json)。证据限于离散高度，材料地址和可见性没有接入编辑权限。
- 真实来源在 [HEADS.md](HEADS.md)、[开发计划](DEVELOPMENT.md)、[来源清单](../m6_surface_scans/sources.json)。头模只用头部网格。图像坐标均在校准后转成研究用场景毫米。这些数据只用于核验条件结论。
