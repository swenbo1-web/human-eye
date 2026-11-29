# 008 私有 Pro 运行器

普通生产 Human Eye 006 stdio 直接连接本批独占的 Blender 副本。沿用 006 成功会话的 Codex 二进制、ChatGPT Pro 路由、中等推理、默认服务档位、只读沙箱和六项真实工具及许可。每格新起 GUI、app-server 和空白临时会话，完成入账再进行下一格。

运行器区分零模型预检和正式序列。预检读取账户、模型和工具，按每个合格模型建立一次没有题目的临时会话。正式序列需要批准的 RUN_GATE.json，固定输入、预检与源码绑定。正式每格 turn/start 最多一次。写入提交意向后即视为消耗该格，哪怕发送结果不明。前置故障只有一次恢复机会，已消耗格、合理慢答和错误答复不再运行。

每格保留 app_protocol 双向原始帧、RX 和 stderr 的单调时间与字节范围、回合提交和确认、全部工具尝试及结果、生产审计、流式正文和清理收据。CLOCK_BRIDGE.json 将本地 UTC 夹在两次单调读数之间，用于跨进程大致校对；实际生产接收和返回的精确绝对单调时间没有可用的直接入口。独立评分使用真实 app 交付时刻，不使用换算值替代。

本批成功预飞的复现命令从实施树根运行。已有证据路径排他创建；重复执行不会覆盖已有目录。

```powershell
$python = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$runner = 'verification/m6_plugin_first_call_models_008/runtime/run.py'
& $python -I -B -X utf8 $runner preflight
& $python -I -B -X utf8 $runner formal
```

原件位于 `D:/HumanEye/runs/M6-PLUGIN-FIRST-CALL-MODELS-008/runtime/`，正式 sNN.json 在每格清理后生成，正式 RESULT.json 记录全部计划位置、实际分母及停止原因。
