# 105 普通工程复算

本目录仅负责隔离 Blender GUI、生产 stdio 和实机证据。工程操作者按 104 的固定框判断，无自然模型调用。基线为 `709826eadde712f6d6e927b5d9ac8aee2675c096`。照片开发首版为 `adde384e6b47374d2abc8607d14dae06bacc00ad`。

## 运行隔离

- stage105 从当次登记读取相机、姿态和许可。它不需要旧的人脸定位登记。开发输入锁定 [PUBLIC_002.json](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105/source/PUBLIC_002.json)，SHA-256 为 `8df4099e6899f49816ce91317bce30e75c5978196109dc9fa88a42f9987d0a0c`。
- 最初三格 `a_*_001` 仅作为准备记录。当时的 PNG 元数据含路径，制备端更换档案后复核了基线三格 `a_*_002`。首版 B 的后缀 001 是调用编号，使用的是 002 开发输入。
- 每格独立复制输入。ARMED.json 把可信工作区限在本格，registered 文件与原件逐一对应见 INDEPENDENT_INPUTS.json。两份真实可引用的旧照之外，照片流程带一份来源记录及原生同层几何凭据，未登记健康贴图或历史文件。当前角色副本只含当前画面所需的材质。完整贴图回归使用单独的 full_reference 目录、输入副本和进程。
- GUI_OPEN.jsonl 自 Blender 已打开当前副本后记录该 GUI 进程内 Python 的 open 事件，限 D:/HumanEye/runs。此记录不会捕获 C 库直接 I/O、生产 stdio 和另一个进程的打开事件。另核原生渲染请求的快照、输入和进程回收。未据此推断操作系统权限。
- 生产请求仍是 110 秒，宿主绝对截止不超过 105 秒。各请求的发送、接收与耗时在 production/TX.jsonl、RX.jsonl 和编号 CLOCK 文件。各阶段原生文件增量见 FILE_EVENTS.json。宿主与 stdio 进程组每 100 ms 采样一次工作集，计时从工具可用后开始，采样可能漏掉瞬时峰值。

## 原件重算

从本目录用现有 Python 执行以下命令。输出文件名须尚未使用。若复核在清理后执行，先用归档清单中的保留路径和摘要还原重复副本。

```powershell
python -B audit105.py --output D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105/engineering/RECHECK_001.json
python -B audit105.py --extra --output D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105/engineering/RECHECK_EXTRA_001.json
```

audit105 从实际生产收件反解照片、文本和执行编号，复查同一选择的每个像素及三个颜色通道。regressions 仅指相对旧照绝对误差增加的像素，保留左上原点的坐标与三个状态的 RGB。此项衡量重渲预判。实际试笔、重开文件和贴图真值须另有原件才能判定。

## 独立重放实机

普通驱动每个编号只允许新建一次。请用全新编号，勿覆盖封存记录。用 `ordinary105.py 编号 artec none` 检查图库、无源和显式选框，换成 `lee none` 切换角色。用 `artec photo` 在同一产品请求照片登记，生产配置检查失败应保留非零退出码、空业务和角色未改动的收据。B 使用 `candidate105.py 编号 来源 动作 --commit 固定提交 --product 已固定导出目录名`。来源取 artec、lee 或独立控制项，动作与额外参数以分格 RESULT.json 的 setup 为准。带 `--variant complete` 只用于单独的 104 回归。不要将同一格的只读预测图当成已试修结果。
