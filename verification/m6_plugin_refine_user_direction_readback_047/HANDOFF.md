# 047 风持眼下的只读方向选择

合同由 `0aab78f0b80d1e3d9a49bd8e2308c1aff95520a9` 固定。实际普通对照 A 从 `cd05c01ebf05628861e4f1c78097bf121c51d232` 启动，B 从 `ddad16a285f65f2af081fd311d04ee3e56d3ffa4` 源码启动。B 的 167 源文件运行摘要为 `6ea28585d051db8ceab69ba4761f98caa919344df81be87bf833ae9ae9ef5e9d`，使用真实 Blender 5.2.1 LTS、原生 add-on 及独占回环端口。普通客户端从插件 `tools/list` 发现 `human_eye_local_refine`，通过正常 `tools/call` 绑定和读回。[候选差异及运行版本](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/intake/CANDIDATE_BUILD.json)

## 工程验证

| 路径 | 实际观察 | 开始至关闭 |
|---|---|---:|
| 原入口 A | 普通观察和量测可用。目录没有用户方向选择可供读回。 | 13.392 秒 |
| 候选 B，无选择 | 默认、轻微档、轻档等五次普通读回均未定。两份 044 原请求仅重绑动态引用，均在原生试笔前拒绝。填入方向、附带客户端声明均未生成选择。 | 18.009 秒 |
| 候选 B，协议控制 | 真实普通服务里用明确标记的合成选择核对两档复用。换会话、区域、旧稿引用和越权档拒绝复用。实改私有场景帧后旧选择失效，帧还原后依旧失效。重新登记不继承选择。模拟只观察及撤回返回无造型方向，程序默认执行按钮被取消。 | 23.386 秒 |

使用同一个私有风持 V21 眼下主皮肤和原生面 50570，许可档位为轻微档及轻档。捕获对象实例、会话、区域、姿态、基础和当前几何签名均参与判定。本轮用真实历史稿引用验证了错稿拒绝，未创建活动试稿。变帧控制验证了读回实际观察到的外改以及观察后复原，未验证两次检查之间发生又复原的瞬时变化。无选择和协议控制的原生快照逐值核对 28,318 个顶点、51,048 张三角面、形态键及姿态，试笔和交付数量均为零。模拟事件不计入真人分母。[普通预飞](./ORDINARY_PREFLIGHT.md) · [复算和来源边界](./PROVENANCE_AND_CONTROLS.md) · [协议原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/protocol_001/RESULT.json)

## 真人交互

第一份呈现准备的主窗口辨认条件把同进程的 OpenGL 辅助窗也算作主窗口，未展示。第二份准备找到正确窗口并短暂显示，但后续两张收据名称相同，工具中止并关闭。两次耗时分别 14.462、12.866 秒，保留原失败及清理记录，未请用户选。[首次准备](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_001/RESULT.json) · [第二次准备](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_002/RESULT.json)

唯一通知用户操作的私有窗口为「Human Eye 047 — 风持眼下（只读演示）」，右侧实际绘制 Human Eye 047，说明修前基准和已有许可档位，选项包括「表面向外提拉」「只观察／方向未定」。呈现后普通插件读回方向未定。唯一的就绪通知发至原规划对话，由该对话联系本人。选择数据仅在此隔离进程中使用，普通读回无写入权限。[实际呈现与初始读回](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_003/READY_FOR_USER.json)

**工程通路通过，真人分支未测。** 七分钟窗口内的 192 次实际普通读回均为方向未定。宿主没有录得按钮输入，规划对话未收到本人选择。真人首次读回、两档沿用、以及两种真人选项均保留未测。前置工程中的合成复用独立计账。真人准备到私有端口释放实耗 437.109 秒，其中实际普通工具窗口 428.530 秒，包含到期等待。Blender 和普通服务均正常退出，端口没有残留监听。实际窗口阶段的原生数组、姿态、层、试笔和文件数量保持原状。[到期与关闭](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_003/RESULT.json) · [独立复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/INDEPENDENT_HUMAN_003_AUDIT.json)

保留这条只读候选和一次协同恢复入口。本人可操作时，从相同候选和注册资料用新隔离会话恢复，仅使用一次新呈现。真人读回和合法沿用通过后，才有证据讨论用于写入前的方向判断。

## 复现及边界

`build047.py` 从固定 A 的 Git 对象生成可另行检出的候选源码及四文件补丁，`native_direction047.py` 保留实际受测的新模块字节。按原件的隔离配置启动 B。用 `run047.py stock-preflight`、`run047.py candidate-preflight`、`panel047.py protocol` 各指定一份新 generation 复验前置工程。固定的 B 命令还需传入上文候选提交。真人窗口只在规划对话协调到本人后另行启动。保留初次失败、固定结果和资源释放记录。模型调用、付费接口、试笔、形态键写入和另存均为零。
