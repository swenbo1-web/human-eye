# 045 宿主提交事件与精修方向

**现有普通精修入口拿不到可验证的用户方向。** 044 的两次成功提拉由同版、同名普通服务的两个隔离进程执行，两格普通客户端都明确关闭 Hook。已安装桌面的历史收据证明手工命令可以收到文字并执行空间只读观察。它们没有自动派发普通精修及本笔方向的实证。本次只读核对了封存文件与源码，未触发 Hook、Blender 或模型。

## 生产路径读到了什么

- [提交解析](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_hook.py:48)只读当前事件的 `prompt`。Codex 的完整结构化问答按严格格式取回答字符串。问题、选项 ID 和历史内容不成为输入。记录的是长度和 SHA-256，内容仍是未授权的文字输入。合规形状的事件字符串本身无法证明由真人或自动派发产生。[`--probe` 与标准入口](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_plugin/live_hooks.py:236)给出来源标记；手工注入照样可以走该命令并返回真实观察。
- [轻量入口](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_hook.py:187)用 `task_intent` 的 `kind` 决定本次是否读场景。实际重放同一封存代码，044 s02 明确向外与 s05 仅点轻微档均是 `unknown`。带“不要向外提拉。查看当前三维场景”的合成控制是 `spatial_3d`，因为后句是合法只读任务。明确禁止、引用、提问、诊断和改主意均单列在原件中。分类没有编辑方向字段，`spatial_3d` 也不能表示许可。[分类条件](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_plugin/task_intent.py:67) · [本轮离线复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-DIRECTION-SOURCE-045/HOST_SOURCES_001.json)
- [Hook 的空间分派](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_plugin/live_hooks.py:109)用宿主名和提交事件里的 session 标识组成观察会话，也可记 turn 或 tool-use 标识。提交路由只调用 `observe`。既有 PreToolUse 支持结构变换和间距分段，精修不在匹配集合；两种实际相关服务名下的精修工具均被原注册事件解析器拒绝。PostToolUse 的既有快速路径只保留已到的工具结果。当前没有把该会话标识转成普通精修登记、活动稿或方向许可的路径。[事件白名单和校验](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_hook.py:23) · [预操作入口](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_hook.py:286)
- 044 普通 App 服务名实际为 `human_eye`，可见的工具是普通观察与精修。在生产 stdio 中，真实 JSON-RPC 请求 ID 只作追踪，`params._meta` 的会话信息不成为宿主授权。普通精修分派只将工具参数与服务默认会话传给 `local_refine`。固定的场景和可写范围、工具可用性、试稿引用、签名方案及坐标安全检查仍有实际作用。它们没有来自这条用户指令的方向文字或选择。模型自己写的 `surface_outward` 经过原保护后，确实能做到 044 s05 的非零提拉。[普通追踪与分派](D:/CodexStorage/worktrees/m6-model-selection/hefe/human_eye_plugin/live_spatial_mcp.py:2739) · [两个普通 App 启动及清单证据](D:/HumanEye/runs/M6-PLUGIN-REFINE-DIRECTION-SOURCE-045/HOST_SOURCES_001.json)

## 既有宿主证据的边界

| 证据 | 实际做过 | 至 045 仍缺 |
| --- | --- | --- |
| 041 内核与 Hook | 隔离进程真实手动执行已装 Hook，普通提示、变换和间距完成事件的轻路径 84/84。另有真实只读空间组合流程。 | 桌面实际自动派发、信任、上下文消费和宿主取消未验。[041 报告](D:/HumanEye/runs/M6-041-KERNEL-HOOK/delivery/REPORT.md) |
| 042 常规入口 | 桌面包内 App server 与独立 App server 可发现对应定义。最终三份工作区项目配置尚未受信任，用户级镜像找到了未信任的定义。G60 真实直连与手工提示、PostToolUse 的只读核查保留。 | 应由项目的正常宿主走真实注册和派发；没有实际提示自动触发或客户端消费记录，也没有精修绑定。[042 最终准备](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_entry_warm_region_042/entry_final/REPORT.md) |
| 049 正式切换 | 已切换的真实命令手动注入 `UserPromptSubmit` 后得到所用临时场景的只读概览。正式入口读取成功。 | 五条桌面定义须本人审阅，自动派发无实证。四条前后工具匹配只覆盖变换或间距。[049 手工收据](D:/HumanEye/runs/M6-049-PRODUCTION-ACTIVATION/HOOK_MANUAL_REQUALIFIED.json) · [049 原生发现](D:/HumanEye/runs/M6-049-PRODUCTION-ACTIVATION/INDEPENDENT_PROJECT_HOOK_DISCOVERY.json) |
| 006 正式桌面 | 当时打开的桌面成功做两项普通只读量测，正式 `UserPromptSubmit` 手动注入收到真实观察，五条可发现定义均显示 `modified`。 | 手动验证与 Hook 自动派发分列，五条实际匹配仍没有 `human_eye_local_refine`。045 未重读当前用户配置或审阅状态。[006 切换报告](D:/HumanEye/runs/M6-PLUGIN-006-DESKTOP-ACTIVATION/REPORT.md) · [006 宿主发现](D:/HumanEye/runs/M6-PLUGIN-006-DESKTOP-ACTIVATION/runtime/hooks_001/HOOK_TRUST_REQUALIFIED.json) |

关于结构化用户选择与只读验证，见同批交接报告。宿主提交中可提取的文本只供验证来源和分类边界。

复算用 044 候选 `cd05c01ebf05628861e4f1c78097bf121c51d232`，两份导入源码均与 Git 对象及实际加载清单摘要相等。一次本地离线过程内部计时 138.31 ms，包含读档与两次 Git 对象读取；真实宿主桥接成本和额外交互未运行。[复算程序](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_direction_source_045/host_sources045.py) · [原件与校验摘要](D:/HumanEye/runs/M6-PLUGIN-REFINE-DIRECTION-SOURCE-045/HOST_SOURCES_001.json)
