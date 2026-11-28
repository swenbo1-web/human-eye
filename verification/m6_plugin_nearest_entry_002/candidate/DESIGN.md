# 049 普通最近查询入口候选

唯一产品变更在 live_spatial_mcp.py。普通真实工具目录加入已存在的 human_eye_surface_nearest 定义，并允许该名称经过两种入口共用的分派门。普通入口仍保留原五项和原定义，专用入口仍仅有原来的两项。human_eye_spatial_relations 仍属专用入口。所有目标校验、查询映射、服务调用和只读回执继续走既有实现。

短入口保留既有服务默认会话。普通场景观察传入的显式会话保持原语义，映射期间也没有统一覆盖会话。仍由原服务处理期限、预算、缓存、状态和原 Blender 现场。项目中的试验中继、错误改写及结果改写均不进入本候选。

build.py 从冻结的 049 轮包取出并逐个和已验收安装比对 145 个源文件。它验证本目录的最小差异，单次调用原 049 使用的打包器，并把私有候选安装在独立发行目录。唯一改变的产品源是该差异。新版本和摘要仅用于绑定私有轮包、launcher 和安装回读。基线 049 直接复用原轮包和原安装。此构建阶段不启动 Blender 或模型。

从本目录调用原依赖 Python 执行程序。固定输出目录须全新，以免覆盖任一证据。

```powershell
& 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe' -I -B -X utf8 build.py
```

普通现场规约和模型消费分别由另外两阶段执行。构建收据里的 arm.command_prefix 是实际 launcher 调用前缀。 [私有安装证据](D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json)
