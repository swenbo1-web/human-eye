# 039冻结调用清单与归并来源

本模块只制作和核对离线授权清单，不运行候选、Worker、距离内核或Blender。038产品级顺序准入结论保持；本清单不代表产品路径能提前派发。

入口为 `D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/freeze/INPUTS.json`。D48清单有47个原请求实际精算调用；Assembly清单有10个，只在D48首次筛查通过后作为短负对照。每项任务的调用身份包含同一038查询、原序号和有序对象ID，task_id为`D48_0001`等。没有将命中、排除或未决变成任务。

`freeze_tasks.load_bundle('D48')`或`load_bundle('Assembly')`核对冻结文件及来源后返回JSON。每个task包含原生顺序的`left/right.vertices/faces`、逐对binary64/int64几何摘要、原`options={'retain_exact_rank': True}`、原完整结果摘要、精确平方键、公布距离及全部原工作计数。没有追加`retain_witness_triangles`、共享准备或新求解选项。

原完整结果使用`ensure_ascii=False, sort_keys=True`的紧凑UTF8 JSON编码。038原A缓存payload摘要和同一对S1实际返回摘要在47/47和10/10调用中逐一相等，因而原点对、方向、精确键、状态、拓扑与work均有完整内容承诺；归档不曾公开的字段不会被编造成原公开值。D48唯一最近Peer_000的规范原生行`[14,36]`和Assembly全部10对有独立源证明。其余D48规范行未在038原结果公开，数值仍标未声明；如需观察，只能在性能路径之外旁观原算法，不加选项或额外求解到性能窗内。

`S2.workers`、`S2.task_to_worker`和`merge_order`均已固定。分配按038原A冷首`compute_wall_ns`降序向预计负载较轻的Worker分配，task_id和Worker编号定并列，各Worker恢复原调用序。D48为24/23项，预计核负载2.030659/1.9959212秒；Assembly为5/5项，预计0.1181666/0.122253秒。这些是历史估计，不是039双核结果。任何S2后不得重分配。

共同结果验证使用`freeze_tasks.validate_result(task, result)`。真实归并使用`freeze_merge.merge_results(bundle, rows)`，其中rows是`{task_id: 原result}`或`[{task_id,result}]`。它要求完整且唯一的调用集合，按原调用顺序验证后，从实际返回的精确平方重新分组排序，投影实际最近对象、点对、方向和覆盖；不是把原答案替代本轮计算。`freeze_tasks.merge_results`仅是严格比对后返回参考模板的辅助验证器，不作为性能路径的归并实现。

仅取前两个D48任务的故障控制可以另注明QA临时“一Worker一项”分配。它不修改47项冻结映射，不发布全局查询结果，也不计性能分数。

`SECOND_ASSET.json`在任何039 S2前登记`no_eligible_second_asset`。`SECOND_ASSET_AUDIT.json`另对038已查的五个现存完整来源做一次字节重核，并给出权威原记录成本。Assembly是有效独立族，但在本合同中固定为短负对照；其原A完整255.834毫秒，而原S1实测就绪417.727毫秒，现有证据不支持把它升格成达到完整窗20%空间的第二重载。这是已有成本证据，不是所有未来实现的硬下界。D192同族、单对/区域题不同语义、原生非三角或缺少成功原串行轨迹的档案均未替换进入。

`MERGE_PROVENANCE.json`保留完整原目录、实际47/10调用顺序、覆盖与排除、读代、原公开回执和映射。`FREEZE_REVIEW.json`核对最终来源。首次仅在索引阶段误用了038机器结果的外部路径，未执行任何内核；首版代码、部分清单和失败原因原样保存在`attempt_001/`，正确来源路径后完成冻结。该修正没有看S2结果、改几何或改映射。
