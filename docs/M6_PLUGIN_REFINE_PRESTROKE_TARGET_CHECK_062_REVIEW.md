# 062 独立验收 · 模型能判断这支笔值不值得试

**保留本轮隔离插件的只读检查。** 岩屹的三个标点都看得清，但原中档做不到整组造型。Yunhex 的两个标点确实能由同一支笔带到标注下沿附近。这两道自然问题中，新版模型都有实测依据，旧版只有 Yunhex 答全。四个模型会话收到的任务都是先检查，实际写入发生在单独的 Yunhex 工程对照中。[规划侧独立复算](../verification/m6_prestroke_target_check_062_review/RESULTS.json) · [实施报告](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_prestroke_target_check_062/REPORT.md)

## 两个角色的真实差别

| 岩屹眼下 | 两视标注要求向外 | 当前中档的单点宽松上限，已计坐标误差 | 对原 0.105 毫米容差的判断 |
| --- | ---: | ---: | --- |
| 中间 | 0.321–0.433 毫米 | 0.068 毫米 | 仍进不了容差 |
| 鼻侧 | 0.264–0.377 毫米 | 0.162 毫米 | 达不到名义区间，仍有进入容差的可能 |
| 外侧 | 0.225–0.338 毫米 | 0.024 毫米 | 仍进不了容差 |

三个上限分别假设把同一笔预算优先给本点，各自不可同时领取。三处标点所在面都只有一个可动角，其余两角固定。另用真实窄前景只挡鼻侧正视，普通入口仍能绑定。六条原生视线只有那一条改为先碰到前景，领先约 3.000 毫米。新版保留其他两点实测和鼻侧缺证的具体视角。两种岩屹状态都是零试笔。四个正式模型里没有这个遮挡题。[原生几何与真实遮挡](D:/HumanEye/runs/M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062/geometry/ACTUAL_NUMERIC_001.json)

Yunhex 工程格在普通 Blender 真试了一笔。两点实际向外 **0.376690、0.142391 毫米**，离各自标注下沿都约 0.002 毫米，离上沿都约 0.166 毫米。只动了原许可的 10 个顶点，硬保护顶点位移为零。整份试稿与历史独立重开的网格坐标相同，撤回后与修前逐值相同。两点接近造型标注下沿；理想健康皮肤的深度仍未知。[真实试笔](D:/HumanEye/runs/M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062/ordinary/b_yunhex_001/A/TRUE_QUALIFIED_TRIAL.json) · [实际撤回](D:/HumanEye/runs/M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062/ordinary/b_yunhex_001/A/EXACT_REVERT.json)

## 模型实际看到了什么

| 问题 | 旧版 | 新版 |
| --- | --- | --- |
| 岩屹这笔值得试吗 | 合理暂缓，但回包缺三个标点的读数，没能解释每处限制。89.60 秒答完 | 80.47 秒收齐依据，98.98 秒完整说对，100.56 秒答完 |
| Yunhex 这笔值得试吗 | 取得原有中档预测，说明可以试且有剩余差。243.10 秒完整说对，245.81 秒答完 | 76.00 秒收齐依据，90.95 秒完整说对，93.23 秒答完 |

唯一可作等质量比较的是 Yunhex。旧版收到第一份业务回包后，到发下一项业务之间有 175.41 秒空档。这一对只支持“双方都能有据判断”，无法据此估算插件带来的整题提速。四格各实际投一次，16 个业务请求全部返回。输入 611,831 token，其中 479,616 命中缓存，输出 8,153。[原逐格收发与成本](D:/HumanEye/runs/M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062/formal/formal_001/TRANSPORT_COST_001.json)

**另一处断点在两个角色上都重现了。** 四次首次标点量测都明传“逐点”选项 `measurement_detail=points`。生产服务逐次拒绝，模型收到错误至发出合规重试分别用了 8.71、8.25、10.04、9.81 秒。模型重试时一并省略了其他字段。规划侧从原线包取四条请求，在对应的原版解析器中分别只删“逐点”，保留其余实参，四条全部通过参数解析。这项复算隔离了拒绝原因，并未模拟成功的几何回包。这段等待也不能直接当作修复后可节省的时间。[独立解析重放、模型收包和逐格时钟](../verification/m6_prestroke_target_check_062_review/review062.py)

本轮核过 1,412 份原件、两个实际运行目录的 175/176 个 Git 来源文件，重新从源三角和两台相机计算了可见点、位移上限与实际试笔。固定交付 `c8360ffbda127f499b93a72f1a675ab8ceb41c65`，隔离产品 `26d6e40a1f137a97cce7e219420fba1b9787201a`。正式桌面仍用 006。[证据索引](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_prestroke_target_check_062/EVIDENCE.json)

**下一步核实已经试过的一笔。** 已核 029 轻档半笔和 062 中档是同一份 Yunhex 源、同一登记、同两个标点。较轻稿只有一处进入下沿容差，中档两处都进入。063 将用普通插件重建这两种真实状态，检验模型能否用逐点读数说明“这一稿已经提了多少、哪里还差”，两题各有不同的正确答案。[063 实施方案](M6_PLUGIN_REFINE_CURRENT_MARK_READBACK_063_TASK.md)
