# 034　实际落笔后才遮挡的整笔恢复

隔离验收六格及四项定向回归全部通过。Face 和雷彻的目标点都在中档可见，真实试写后才被固定前景挡住。033 能拒绝并完整恢复中档，但普通回包仍把撤回试稿的读数和可写清单留在当前结果。034 把这些证据绑到明确标记的已拒绝试稿。保留的中档返回原几何与形态键身份，可写点为空。[验收数据](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/scoring/final/RESULT.json)

## 六格真实 Blender 和普通客户端

| 对象 | 固定前景在试稿视线上 | 无前景 | 同一前景错开两条视线 |
| --- | --- | --- | --- |
| Face 7310 | 实际试写 68 点，目标暂移 0.253357 mm，前景比目标近约 4 mm，整笔恢复 | 68 点，中心 1.761101 → 0.880551 mm，保存并独立重开 | 68 点，全部原生坐标、逐点见证与中心读数一致，复核后撤回 |
| 雷彻 19021 | 实际试写 3 点，目标暂移 0.390005 mm，前景比目标近约 4 mm，整笔恢复 | 3 点，中心 0.576179 → 0.288089 mm，保存并独立重开 | 3 点，全部原生坐标、逐点见证与中心读数一致，复核后撤回 |

六格从原形重新按普通插件取得本场引用，登记斜向观察和源面，沿用原外提方向和许可。两个被挡测试的登记中心在试写前后及复原后均可见。私有只读观察器在产品写入与恢复时分别捕获真实求值网格、原生坐标及独立 Blender 射线，前景始终固定。恢复后全网格、基底、所有键坐标和权重、拓扑、变换逐位回到中档；保护区、正常邻区及圈外没有本笔新增位移。[冻结几何与前景](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/fixtures_001/FROZEN.json) · [原版六格](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/stock_002/RESULT.json) · [修正版六格](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/candidate_001/RESULT.json)

两例拒稿的复核、取图、提交均拒绝，按拒稿操作身份取保存结果也未获得回执。两个拒绝场景均零交付。同一会话可用原引用量测、复核保留的中档，确认仍为 1.761101/0.576179 mm，之后明确撤回回到原形。真试写将本作用域的尝试数从 1 增至 2，已消耗额度未返还，新查询返回达到试笔上限。

两份可编辑交付都由独立 Blender 进程重开，原形 0/0、中档 1/0、试稿 1/1 及恢复 1/1 均对应预期几何。普通入口先拒绝缺同稿图的提交，其后实际取图、复核并显式选稿。两份成品和同稿取图有真实几何回执。[Face 成品](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/candidate_001/face_open/delivery/lift-face-open-034.blend) · [雷彻成品](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/candidate_001/richie_open/delivery/lift-richie-open-034.blend)

## 回包修正

旧版外层正确返回拒绝和恢复，内层仍称试笔已提出，列出刚刚失败的可写点，并显示临时中心读数。新版将当前状态表为原稿保留，可写点为零。试写前提案、临时读数和写后遮挡放进同一个带有已拒绝稿引用的历史块，绑定这份已撤回的实际试稿。遮挡点保留未知。唯一产品修改限于这一个写后可见性拒绝分支。[旧 Face 回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/stock_002/face_fixed_on_trial_ray/ACTUAL_TRANSITION_PREVIEW.json) · [新 Face 回包](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/candidate_001/face_fixed_on_trial_ray/ACTUAL_TRANSITION_PREVIEW.json)

## 成本、回归和限制

各格实际秒数，含只读观察。完整窗口包括启动、普通请求、验证和退出。

| 场景 | 原版预览往返 | 修正版预览往返 | 修正版回复字节 | 修正版完整窗口 |
| --- | ---: | ---: | ---: | ---: |
| Face 固定遮挡 | 4.738 | 4.849 | 11,210 | 24.321 |
| 雷彻 固定遮挡 | 4.665 | 4.836 | 9,639 | 22.943 |
| Face 无遮挡 | 6.159 | 6.255 | 30,487 | 34.187 |
| 雷彻 无遮挡 | 5.128 | 5.128 | 23,139 | 38.587 |
| Face 前景错开 | 6.306 | 6.252 | 30,487 | 26.691 |
| 雷彻 前景错开 | 6.105 | 5.183 | 23,139 | 22.438 |

修正版实际预览中，观察器回调开销最高 63.8 ms，未从用户等待扣除。

首版核验驱动发生同名日志冲突和无前景时的对象查询错误。六次均在 034 周边试笔前停止，真实回包和关停证据完整保留。修正核验驱动后从相同冻结输入完成原版六格。两处旧静态遮挡回归均保留未知且零目标位移，Face 仍能调整剩余 67 点；圈外真实外改和错误层均拒绝，没有额外交付。 现场耗时包含普通回环连接和只读观察器，原件分别记录请求、回复字节、实际写入、恢复、保存、独立重开和退出。模型、训练、额外付费和部署均为零。结论限于隔离候选及冻结的两个位置。

- 实施起点 **ab1beadb**，产品起点 **d0264ece**，唯一产品修正 **777585174c472f96b1c3aa6bce36dd1b7433e851**。
- [保留的驱动失败](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/stock_001/RESULT.json) · [定向回归](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/regressions_001/RESULT.json) · [原件清单](D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/RAW_INVENTORY.json)
