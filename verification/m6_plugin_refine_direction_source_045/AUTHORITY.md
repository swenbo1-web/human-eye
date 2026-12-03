# 045 已有授权入口与精修范围的只读核对

固定源码 cd05c01ebf05628861e4f1c78097bf121c51d232。普通风持精修收到模型发出的结构化工具请求。可编辑配置证明副本、区域和档位边界。现有源码和实际回包都没有在第一次修改前取得用户的方向选择。

## 044 实际普通链

私有原件根为 D:/HumanEye/runs/M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044/runtime/formal_001。只读两格相关首问、实际业务、配置和原生回读，未读取私人聊天数据库。

| 证据 | s02 | s05 |
| --- | --- | --- |
| 首问相关摘录 | 向外提拉，先试轻微档 | 先试轻微档 |
| 第一笔实际非零提交 | s02/service_wire/3036/IN.jsonl，ID 10 | s05/service_wire/29744/IN.jsonl，ID 13 |
| 原始请求行 SHA-256（不含换行） | ce079c33bf5e1979845bfe3951509dfe5656cf258f286454abca30e02b34eb01 | a686563cd1e8fa5253d0c0ab7249971a31749c97fc44885eb12cb20eadfc0175 |
| LIVE_PROFILE_039.json 的 SHA-256 | 80e6e39a344f0a0466b738dc65dc49fd73991a8b190a96c0998b277e9d33bf71 | ac4f4723a5c7427ce9bee7cda9c2f9d0d68b62ce4814ad4a02965bcbbb226020 |

两条业务请求的参数键集合相同，除动态 scope_ref、visible_lift_plan_ref 外，均为 op=preview、session_id=local-refine-044、edit=lift_dent、strength=subtle、direction=surface_outward。对应 OUT.jsonl 中，活动稿几何均为 c386d9843616b9d4e438895640221937398e68571a68007869beb1a24fedd083。两个 NATIVE_FIRST_TERMINAL.npz 的整文件 SHA-256 相同，均为 3f23486c280b23f1819334a5b44cbca0efd167183e657cf0114a4ab9327ca3d5。

App 工具调用元数据只有 callId、itemId、progressToken、threadId 与 x-codex-turn-metadata。ordinary 服务分派只将 params.arguments 送给精修入口。两份配置的 local_refine 只有 workspace、input_blend、output_root 三个私有路径不同。登记皮肤、相机、输入摘要、固定会话、三次试笔额度及 subtle/light 两档一致。view_direction_outward 是已登记皮肤的几何向量。实验脚本从共同登记资料构造配置，配置没有本轮用户事件、用户选择或交互审批字段。

固定源可用 `git show cd05c01eb:<路径>` 直接核对。

- `human_eye_plugin/live_spatial_mcp.py` 的 _dispatch_tool 及 `live_service.py` 的 local_refine 验证请求、已加载配置及运行身份。`local_refine.py` 的 LocalRefinement.__init__、_request、execute 从可信配置读取副本、区域和额度，从调用参数读取当前引用、动作、方向和档位。
- `human_eye_plugin/local_refine_native.py` 的 registered_surface、start_scope、verify_unchanged_context 验证真实皮肤、来源、活动稿和姿态。`local_refine_visible_trial.py` 的 plan/claim 绑定当前活动稿、几何和档位。两条普通提拉分支最终都在 preview 的 mutation_update(..., write) 创建形态键或设置坐标，严格提拉没有方案引用也能到同一写入点。这里已能检查请求、现稿及几何，尚不能知道谁选择了方向。

## 已有授权来源与适用域

| 入口 | 提供者、身份和作用范围 | 实际证据 |
| --- | --- | --- |
| `owned_task_mcp.py` 的 OwnedTaskMCP._approve、`task_episode.py` 的 approval_decision | 独立 stdio 客户端协商 form，按服务随机请求 ID 回答。只接受匹配 ID、accept 和严格布尔 approve:true。待授权的任务是刚体对象对、世界 Z 方向、支撑三角和原额度。显示表单及确认真实用户由宿主提供。 | rc2 的 26 个脚本客户端 / 实际 stdio 工件验证了协议机制。数字 1、错 ID、到期、拒绝和取消均不执行。历史真实 Codex 请求已到达旧刚体工具，实际回包为 Trusted task authorization denied，0 setter、授权和父子账本均为 0。该回合策略为 never 且无原始表单应答，真人接受与拒绝均未证。 |
| `task_authority.py` 的 ClearanceTaskSpec、TrustedTaskAuthority.issue/verify、claim_grant，及 `task_entry.py` 的 register | 同进程可信回调提供类型化 TaskApproval，随后签发本进程密封的 TaskGrant，绑定事件、原期限、刚体任务摘要、配置、进程、文档、对象实例、初始捕获及原生几何。旧账本记录只用于历史查询或对账。 | 授权类型只接受刚体 clearance 任务，字段没有精修的当前 scope_ref、选稿引用或形态键。普通精修入口没有调用这套签发器。 |
| `owned_clearance_task.py` 的 OperatorClearanceTask 和 --authorize-task | 另一个受信本机启动器，使用外部操作者事先批准的固定刚体任务。JSON 固定资产、工具二进制、源码、方向和目标，实际启动时再核源。 | 历史实际 Codex 固定入口产生 4 次刚体 setter。原 APPROVAL.json 标记 explicit_operator_launch_not_MCP_form 与 human_form_verified:false。独立本机刚体入口的真实通过没有传播到精修。 |
| 当前桌面入口 | D:/hefe/.codex/config.toml 的 human_eye_live 指向已部署的 9.7.2+k049ne002mm006。单独配置的 human_eye_owned 指向 9.7.2+20261102.codex.owned.rc2 的间距夹具。 | 本轮工具发现声明 live 六项和 owned 三项（状态、观察、刚体 clearance goal），没有普通精修工具。另一个 reference 候选历史真实调用同样在派发前拒绝，用户报告未见表单。本轮只读配置和工具目录，没有新启桌面或交互批准。 |

历史原件根为 D:/hefe/verification/fixes。

- 20261102_m3_codex_admission_rc2/owned/RESULT.json，SHA-256 2411d5a91657de0a4c0fc37bb21aa54c2b31fca4b897dc36156405fbbb9d9694。标记 scripted_client_only:true 和 actual_Codex_UI_approval:false。该目录下 he-entry-5qry5ww7/WIRE.json 是匹配 ID、数值 1 被拒的原始协议记录。
- 20261102_m3_actual_host/RESULT.json、ACTUAL_GOAL_REPLY.json、TURN_POLICY.json。ACTUAL_GOAL_REPLY.json SHA-256 e667ea4fde2bcb60969783c08be2cfb3f2e7d88d5ff120adc02e4c42d9cc41f9。
- 20261102_m3_clearance_operator_task/actual_codex_local/task/APPROVAL.json 和上层任务目录的 FINAL_VERDICT.json。参考候选的真人表单缺口见 20261102_m3_interactive_activation/actual-codex-first/VERDICT.json。

下一步只读设计见同批交接报告。本分项仅复核现有权限路径，未取得实际普通精修宿主的用户方向选择。
