# M6-PLUGIN-NEAREST-ENTRY-002

[验收报告](REPORT.md)记录私有候选、工程回执、一次真实消费与结果边界。

以下 PowerShell 命令从本目录运行。现有证据使用独占写入。工程复跑的输出目录须全新，原轮包和候选直接使用固定本机安装。构建新安装的入口及依赖位于 [构建说明](candidate/DESIGN.md)。

```powershell
$python = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$run = 'D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002'

# 检查已交付的本地原件与源码，无需启动宿主。
& $python -E -s -B -X utf8 ./seal.py

# 如需复跑双安装的直接 stdio 工程验收，使用新的目录。
& $python -E -s -B -X utf8 ./qualify/engineering.py run --out "$run/qualify/replay_001"
```

`qualify/archive_verify.py` 基于第一次工程验收的原件核对已完成的读取和单次编辑。它使用安装和请求记录确认动态字段的归属，再比较其它字段。原执行程序与首次失败回执均已保留。

`consumer/run.py` 记录直接生产工具目录、许可、真实 Pro 和进程关闭。`audit_consumer.py` 从客户端收发与生产请求审计复算作答依据。`CONSUMER_RUN_GATE.json` 固定本批唯一已用的模型格。 [源文件与证据清单](EVIDENCE.json)
