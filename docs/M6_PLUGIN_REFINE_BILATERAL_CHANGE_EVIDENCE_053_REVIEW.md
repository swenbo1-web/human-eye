# 053 独立复核 · 风持眼下哪些变化能确认

**通过已存稿的只读工程验收。** 从修前到 052 联合稿，风持眼下中心与另一只眼对应位置的截面高度差从 0.765 毫米降到 0.307 毫米。这 0.458 毫米的改善在全部 281 种预先规定的对齐位置上都成立。再往外、往下看，有一处恰好说明了只按一种对齐报数的风险。模型尚未在自然任务中使用过这个入口。[052 可编辑稿](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/delivery/lift-bounded-visibility-052.blend) · [053 原始请求与答复](D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053/ordinary/candidate_001/balanced/CHANGE_EVIDENCE.json)

## 同一只眼，不同位置的判断

用双眼眼角定位，比较两边皮肤各自相对同一行两端连线的高度。下表的正数表示修后更接近对侧，负数表示更远。对侧是这张脸自身的参照，两眼本来可以不完全对称。

| 真实存稿对比 | 登记中心 | 最值得复看的位置 | 可确认的范围 |
| --- | ---: | --- | --- |
| 修前 → 联合稿 | +0.458 毫米 | 从中心向太阳穴 0.75、向下 1.25 毫米。按初始对齐为 −0.199 毫米。两种都能追溯到同层皮肤的对应分别显示更远、更近 | 中心可靠，该处方向随对齐改变 |
| 轻微档 → 轻档 | +0.252 毫米 | 选中另一处，从中心向鼻侧 1.25、向下 0.75 毫米。按初始对齐为 −0.115 毫米，合理对齐也能给出反向结果 | 两稿基准和复看位置都随输入改变 |
| 联合稿 → 同一联合稿 | 0 | 251 个可比点变化全为零 | 没有超过分辨能力的退步位置 |

在主要对比中，偏外下方的位置在 281 个登记位置下变化为 −0.205 至 +0.205 毫米。再计入前后差的 0.016 毫米数值误差，范围为 −0.221 至 +0.221 毫米。中心计入同样误差仍为 +0.442 至 +0.474 毫米。上述范围只覆盖实际检查的对齐方式。[原生重算与方向相反的见证](../verification/m6_bilateral_change_evidence_053_review/RESULTS.json)

双眼各取 7 × 3 毫米。377 个位置里，251 个有共同依据，91 个缺同层或可见性依据，35 个缺用来算高度的同行端点。覆盖率 66.6%，低于事先固定的 80%。按初始对齐，这 251 点中有 181 个更接近、41 个更远、29 个在 0.008 毫米的分辨界内。这些数字能帮助定位复看处；不足以判整片修好、统计损伤数量或决定外观取舍。[逐点记录](D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053/audit/independent_nominal_001/RESULT.json) · [052 同机位高清局部](D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001/closeup_comparison.png)

## 怎样核实，哪里还缺证据

- 对照实际工具收发记录、原始存稿和独立 Blender 重开的三角面，重算三组合格稿件的共同可比点、两处位置的全部登记变化，并按原生三角形和面内权重重新定位，在正面和斜侧检验视线。主例中有相反结果的是原登记第 2 和 256 号。复算还核了全部 916 件原件和产品归档的 178 个文件与 Git 内容。全部检查可从同一程序重复。[复核程序](../verification/m6_bilateral_change_evidence_053_review/review053.py) · [原件清单](D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053/RAW_INVENTORY.json)
- 真实新增前景后，普通入口发现打开的现场与登记存稿不一致，提前停止了双稿比较。错皮肤层、把另一稿的原生记录当成基准、缺失或过期引用也分别得到未知。前景案例证明了拒用失配来源，不能当作这次双稿计算已量到遮挡处。六个候选场景的只读前后几何及形态键状态一致，工具没有另存文件。[实际六个场景](D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053/ordinary/candidate_001/RESULT.json)
- 主要按需请求耗时 1.286 秒、返回 13,843 字节，包含一次当前场景采集和约 0.607 秒几何分析。其他两份有效比较为 1.291 和 1.358 秒。旧轻档默认查询的截线、覆盖和计算工作逐项一致。工程程序直接发了正确参数；普通目录实有七个工具，存稿审阅的说明开头引导先看图，最后才介绍双稿变化。只读入口的会话和参照值在真实工具说明中可以取得。这里缺的证据是模型能否自己找到它、理解它，并把结果准确说给用户。[实际目录与协议](D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053/ordinary/candidate_001/balanced/production/RX.jsonl) · [054 自然只读复核](M6_PLUGIN_REFINE_READONLY_MODEL_REVIEW_054_TASK.md)

受测产品为 `31328f50b13f30ff464726351d26d045155843db`，实施交付为 `c85c8e46cfb50740780104ed5df165683d26822f`。结论适用于风持已登记、可独立重开的存稿。正式桌面仍使用 006。
