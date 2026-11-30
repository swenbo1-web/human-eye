# 隔离桌面安装和演练原件的读法

候选 wheel 只安装在本批的 `install/.human-eye/releases/9.7.2+m4activeobservationdesktopintegration001/site-packages`。实际打包、单次离线 pip 安装和导入验证的命令、工作目录、退出码以及输出摘要均在 本机批次的 install/INSTALL_CUSTODY.json。仓库候选与当前用户登记可以在不启动宿主的情况下各自执行固定启动器的 `identity`，且两者共用已登记的依赖解释器。

```powershell
$batch = 'D:/HumanEye/runs/M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001'
$python = 'D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe'
$baselineEntry = 'D:/hefe/.human-eye/releases/9.7.2+k049ne002mm006/admin/target_runtime_entry.py'
$candidateEntry = Join-Path $batch 'install/.human-eye/releases/9.7.2+m4activeobservationdesktopintegration001/admin/target_runtime_entry.py'
& $python -I -B $baselineEntry identity
& $python -I -B $candidateEntry identity
```

登记演练只面向 `preflight/desktop` 下本批私有项目。终态收据位于本机 preflight/desktop/final/registration/RESULT.json，可复核 A、B、回退 A 三次实际注册和状态调用。每次实际 `plan --apply` 的输入计划、审核散列、输出和项目文件绑定都在相应 `registration` 记录。Hook 观察需分别检查声明、实际客户端执行或注入层次，以实测收据认定。

普通自然请求使用标准 `human_eye_scene_observe`。`query` 中只设 `mode` 时，受支持的任务可以让产品自行解析目标和参照。

```json
{
  "query": {"mode": "active_observation"},
  "task_instruction": "观察世界轴外包为104.055×60.551×15.967毫米的板件，检查它与负Z一侧最近的104.055×60.551×15.967毫米构件的表面间隙。尺寸容差为0.001毫米。"
}
```

需明确指定当前对象时，可以传有序对象名或当轮登记 ID，或用现有 `focus.task_region.reference` 指定参照。定位图存在时，`focus_locator` 指出原图和辅助图的块索引、本机路径和源帧绑定。原图与定位图因同一次响应得到证据；从 `IMAGE_REOPEN.json` 可查闭槽复读。请同时核 `RESULT.json`、两个 MCP 子进程的 `CLOSED.json` 和 `HOST_EXIT.json`。

[PRODUCT_SNAPSHOT.json](PRODUCT_SNAPSHOT.json) 只保留个人登记文件和运行身份的摘要。实际共享配置内容与原宿主资产均不进入公开摘要。此处的验证命令不改变桌面登记。
