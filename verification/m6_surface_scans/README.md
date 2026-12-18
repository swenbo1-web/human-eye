# 局部曲面的决定与复查

[结论](REPORT.md) · [为什么这样算](METHOD.md) · [分配量测](FIELD.md) · [换光](ILLUMINATION.md) · [改变网格](DENSITY_NOTE.md) · [复算说明](REPRODUCE.md) · [清单](EVIDENCE.json)

这里是离线研究。在同一个问题上，程序可以给出一笔同时满足多个目标的构造、说明某条硬要求为何做不到，或指出证据还差哪一步。所有回答都是本档案内的条件结论，没有实时场景、用户授权或模型动作。

## 从三个问题看结果

在本目录用 Python 3.12、NumPy 和 Pillow 运行。默认只返回简要结论，加 `--detail` 可见相应数值、出处与限制。

```powershell
python -IB -X utf8 explain.py G13-split
python -IB -X utf8 explain.py G21-cross --detail
python -IB -X utf8 explain.py X382v-base --topic one_list --detail
python -IB -X utf8 explain.py P180v-smooth --topic lighting --detail
```

- **两个目标能否共用一笔？** G13 与 G21 是不同的局部。G21 两种解释各有单独的动作，但相同一笔无法同时过线。先明确造型取舍。
- **继续量这批点有价值吗？** X382 的一张名单即使读到最有利数值也不够。换名单得到的 W 稿与照明实验中替换第 850 点的稿不同，两个条件不能交叉引用。
- **几何已经通过，换光能否外推？** P180 在重分配后能保护指定的两盏灯，但七灯另有反例。几何、辐照度、输出图片与主观偏好分别评判。

[EXAMPLES.json](EXAMPLES.json) 收录三个问题的适用编号及预期分类。格式错误、错用案例或清单发生变化时保持未知。该接口只复核已列试件。新来源必须建立自己的身份、量测、许可和几何约束。

## 本机原件

在证据目录 `M6-SURFACE-COMPARISON-SCANS-001` 下直接打开 `PLATES.html` 可交互查看实拍、局部误差和对照。保留相邻文件夹结构即可离线浏览。独立的 `DELIVERABLES.json` 列出 14 份有代表性的 Blender 副本与关键核对文件。打开副本后，选中研究网格，用形态键在 0 与 1 间比较。不要覆盖封存文件。图片与工程件只在本地，数值验证所需的数据已在本目录。
