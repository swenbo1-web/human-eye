# 主线审阅差分

集成提交为 `258dbad995f5d64b9e055c26918262be39829b8b`，直接承接已验收的 `6627a3921083bc7c8dacbda2d71ae5632fe29264`。本次集成只修改 `human_eye_plugin/live_spatial_mcp.py`。它移入实际桌面已部署的最近物公开入口和有名双对象毫米显示补丁。两补丁的字节复现和三方合并凭据保存在本批预飞。

相对桌面主线 `d2c054c533ea513ad2e2a03f846d43f7a3d4a73c`，以下八件运行源构成审核范围。每件的两侧 SHA-256 与目的见 [PRODUCT_SCOPE.json](PRODUCT_SCOPE.json)。

| 运行源 | 审阅重点 |
| --- | --- |
| `attention_raster.py` | 现有稀疏首深度、像素拥有者和原源面采样 |
| `blender_host.py` | 现有目标相机和显示对象采集 |
| `live_service.py` | 当前捕获、选择作用域和自然任务的生产请求衔接 |
| `live_spatial_mcp.py` | 标准与专用目录、同回包原图和辅助定位、已部署最近物及毫米显示 |
| `observation_focus.py` | 有界换视、同帧证据与对比不足时的源面定位 |
| `query_policy.py` | 现有显式定焦及受支持任务输入验证 |
| `source_region.py` | 选区实际图帧、源面像素和作用域绑定 |
| `task_focus.py` | 由当前几何解析受支持的自然任务角色 |

现有 032 几何和距离源码逐字节对应主线。候选使用原正式仓库打包入口，版本为 `9.7.2+m4activeobservationdesktopintegration001`。wheel、Git 和实际安装逐项核验 147 件运行源。此次集成的产品提交没有带入测试、打包或共享项目配置改动。

完整差分可在 GitHub 按两个提交复核。实际运行身份和已登记文件摘要见 [PRODUCT_SNAPSHOT.json](PRODUCT_SNAPSHOT.json)。

[主线到候选的 Git 差分](https://github.com/swenbo1-web/human-eye/compare/d2c054c533ea513ad2e2a03f846d43f7a3d4a73c...258dbad995f5d64b9e055c26918262be39829b8b)
