# M6 如何判断两个选择会产生什么差别

在一张合成曲面上，两份历史稿的五站读数完全相同。重新比较连续表面后，能指出两种试算有可复量差异的位置，也能证明这个差异在一块多大的范围内一直成立。这个原型只给出数值事实，保留用户选择、现场复核与执行授权。

* [研究报告](REPORT.md) 从一个可复查的例子看结论、失败和使用限制。
* [原理和相关研究](METHOD.md) 说明条件、几何证明、决策代价与浮点影响。
* [每个阶段的研究问题](RESEARCH.md) 记录产品分工、反例和采纳要求。
* [完整复算](REPRODUCE.md) 包括原生 Blender 和只读宿主的复验步骤。
* [原始结果摘要](RESULTS.json) 和[只读说明样例](EFFECT.json) 分别保留整组结果与后续局部验证。

在仓库根目录用 Python 3.12 执行以下命令即可复核主要数字。均仅用标准库，不触碰现场。

```powershell
python -ISB verification/m6_surface_ambiguity/verify.py
python -ISB verification/m6_surface_ambiguity/pins.py
python -ISB verification/m6_surface_ambiguity/replay.py
```

## 原型的边界

仅供研究目录内的可信宿主调用。安装研究依赖后可按 [effect_check.py](effect_check.py) 的方式使用。

```python
from effect_note import explain
note, private_witness = explain(left, right)
```

左右输入都是宿主刚核过的同一当前件、同一范围、不同指定目标的内存记录，缺失时传 None。只有 note 适合进一步整理给助手。private_witness 用于宿主内部复查，不能拿来落笔。所示正例为单个合成例的两种排列。两个局部动作同效可省去针对该动作的追问，但不会给出目标身份或选择许可。

研究目录没有注册新工具，也没有改动既有修形服务。请勿把外部参数或模型返回的 JSON 当作已核记录。
