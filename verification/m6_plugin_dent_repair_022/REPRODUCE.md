# 022 复现

产品源码已在 `875485e5e18f7acb5e070df63ef08e195da14fed` 的 `human_eye_plugin/` 中跟踪。它的父提交 `c44e4f8571dc4ddd4246e70ee82c6cad7c317931` 把 021-R1 受测产品运行源码引入本实施分支。研究分支起点为 `7f3bbea09a65bd38e5934def51d50e09e0706664`。实验使用从固定产品提交导出的独立目录。源码、Face 私有评分和两个角色资产各有单独的摘要。

产品取件与原件校验可在本机原工作树运行。以下输出路径须为新的空目录。

```powershell
$src = 'D:/HumanEye/runs/M6-PLUGIN-DENT-REPAIR-022-rebuilt'
$commit = '875485e5e18f7acb5e070df63ef08e195da14fed'
$archive = "$src/product.tar"
New-Item -ItemType Directory $src
git archive --format=tar --output=$archive $commit human_eye_plugin human_eye_module1_operators pyproject.toml README.md human_eye_foveated_renderer.py human_eye_hook.py native_3d_spatial_scratchpad.py module_2_low_token_mcp_scene_bridge.py module_3_1_mcp_protocol_ipc_engine.py module_3_2_vlm_grounding_closed_loop_agent.py module_3_3_closed_loop_control_engine.py
tar -xf $archive -C $src
python -B verification/m6_plugin_dent_repair_022/seal022.py
```

既有只读观察先签发当前原生区域。可编辑会话绑定 `goal=repair_dent`，传当前 `region_ref`，同条证据身份，`layer=shape_key` 与已登记的保护名。预览仅需要 `scope_ref`、`edit=repair_dent` 和 `strength`。状态 `no_repair` 携带具体几何理由。形成草稿时沿同一工具的 `review`、`view_preview`、`commit` 和 `verify_delivery` 核验，不传程式、坐标位移或理想网格。

`run_022.py` 是本机隔离工程驱动。以冻结 `WIND_PLAN.json`、`FACE_PLAN.json` 及新的世代名运行普通产品入口，案件键为 `wind_repair`、`face_lift`、`face_repair`、`face_normal`。真实收发、评分所读的对象及版本指纹在 `HANDOFF.json`。Face 的独立评分单独读取封存正常参考和实存成品，运行路径与产品会话分开。
