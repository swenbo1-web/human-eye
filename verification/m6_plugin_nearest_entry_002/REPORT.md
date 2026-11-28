# M6-PLUGIN-NEAREST-ENTRY-002

**隔离接入工程通过。** 一次自然 Pro 会话通过候选的普通观察工具读到当前场景并答对，短入口自然采用为 **0/1**。完整目录下的首调收益仍待验证。

## 候选

私有候选 `9.7.2+k049ne002` 基于已验收的原轮包 `9.7.2+k049final`。对照直接使用原安装。候选的 145 个产品源文件中只有 `live_spatial_mcp.py` 改动。普通目录复用原专用目录的 `human_eye_surface_nearest` 定义，两种模式均走同一原校验、`surface_nearest` 映射和生产读取。候选走自己的受控 launcher 和真实生产 stdio，客户端直接接收该服务的回执。普通显式会话由调用者给出，短入口由服务分配默认会话。 [产品差异](candidate/NEAREST_ENTRY.patch) · [候选安装与源摘要](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json)

## 工程验收

| 真实客户端检查 | 结果 |
|---|---|
| 普通生产目录 | 049 五项，候选六项。五项原定义逐项相同，新增定义等于原专用入口定义 |
| 原专用生产目录 | 两版均为两项，`human_eye_spatial_relations` 可实际读取，普通模式仍拒绝该项 |
| 原调用、错误及连通 | 原只读成功、拒绝与后续 ping 一致。候选短入口核过对象名、实际对象 ID、混用选择器、缺参、额外参数和目标不存在 |
| 真并列及部分未决 | X3 给出 Sima_173 和 Tera_536，38.086 毫米。C2 给出已知最佳 Avo_392，176.777 毫米，并保留 Miku_686 的工作量未决 |
| 同一生产进程内的会话 | 原普通调用保留显式 `engineering-explicit-session`。短入口在每个服务进程内稳定沿用自己的默认 `mcp-…` 会话 |
| 一次真实私有编辑 | 沿世界 Z 将 Sima_173 移动 1/64 米。原并列变为 Sima_173 单独最近，22.461 毫米。编辑前重复已命中缓存，编辑后第一次短查询未命中且实际精算，普通显式查询读到同一新结果 |

工程共 6 条直接 stdio 链，62 次工具请求，2 个隔离 Blender。首次聚合检查误把目录生成 ID、状态请求标识与读取产生的驻留记录视为产品差异。对原有收发和读回离线复算时，先核对动态标识对应的实际请求、安装身份和宿主生成记录，再比较事实字段。部分未决场景前后原生几何一致。全批仅有一次真实私有编辑。6 个 stdio 服务和 2 个 Blender 均已回收。 [首次聚合原件](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/qualify/attempt_001/RESULT.json) · [同源离线复算](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/qualify/recovery_root_001/RESULT.json)

## 单次真实消费

正式题在既有 B02 装配上选择此前没有在首答试验中提问的目标 Obj_024。独立原生有理数复算覆盖 23 个其它对象，真值为 Obj_001，3.000 毫米，无并列。隔离 Pro 客户端实际看到完整的六项生产目录。四项纯读有逐工具许可，`human_eye_transform` 和 `human_eye_clearance_segment` 保留询问权限，自有客户端采用只读沙箱，实际没有写操作。原生补充工具在本格没有注册。 [题面与资产](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/CONSUMER_PLAN.json) · [真实目录](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/consumer/live_001/VISIBLE_CATALOG.json)

| 次序 | 实际模型路径 | 提交至客户端收到回执 |
|---:|---|---:|
| 1 | 普通观察，将 `focal_id` 放入 `query`，参数被拒 | 20.569 秒 |
| 2 | 普通观察，将对象名当作顶层 `focal_id`，原服务返回 `acquisition_object_coverage` | 28.990 秒 |
| 3 | 普通观察，读取对象目录 | 36.634 秒 |
| 4 | 普通观察，用 `query.objects` 按名称测量，正确回执覆盖 23/23 | 44.595 秒 |

最终答复于 51.265 秒关闭，正确报告 Obj_001、3.000 毫米和无并列。四条业务请求都由候选生产服务完成处理。短入口有实测工程回执，本格模型没有自然调用它。 [原始会话、用量和清理](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/consumer/live_001/RESULT.json) · [端到端来源与答案复核](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/CONSUMER_SCORE.json)

本格启动至提交 10.407 秒，用户等待 51.265 秒，答复结束到实际清理完成 1.067 秒，完整墙钟 62.739 秒。用户等待中四段客户端工具往返合计 0.161 秒。供应方记录输入 64,792 token（缓存读取 56,064），输出 833（推理 189），合计 65,625，金额未披露。独立目录预检、安装和工程检查共消耗零个模型回合。 [无模型的真实客户端预检](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/consumer/qualification_001/RESULT.json)

## 运行边界

工程操作只涉及私有副本。写工具按原定义列在目录内，实际用户任务只读。本批只测生产入口及一次自然模型消费。上一批的二十格速度试验沿用封存结果。 [固定输入与用量边界](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/SCOPE.json) · [原件索引](EVIDENCE.json)

建议提交该候选供接入复核。正常工具清单下真实模型的一次取证需要四次调用，这条实测限制随候选一起交付。
