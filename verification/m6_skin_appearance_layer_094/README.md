# 094 的独立来源与误伤对照

原色图和原扫描来自 Lee Perry-Smith / Infinite-Realities，CC BY 3.0。用 Blender 5.2.1 独立导入 GLB，核对原生面序、全部 53,052 个 UV 面角以及 075 健康网格的对应。把发布者外置色图的纵向采样约定复原后，登记正脸和斜视都先命中面 6873，两幅诊断小图中心的 RGB 均为 (242, 213, 209)，与原图对应纹素一致。此项用无光照着色单独验证采样；日常光照下能否判断色斑由正式工程另验。[来源实测](SOURCE.json) · [核查脚本](qualify_source.py) · [发布者的模型和贴图](https://github.com/mrdoob/three.js/tree/r169/examples/models/gltf/LeePerrySmith)

另在同一个测试网格上构造两块分离的面，共用一个材质和同一小块 UV。将解码后图像中的一个纹素从 (242, 213, 209) 改为 (160, 75, 65)，两块面各自首先命中，独立相机实拍的中心都随之改变。恢复初始图后两处均回到起始颜色。这复现了受保护皮肤会怎样被一次看似局部的颜色修改波及。它给 094 提供了一个可判定的反例。插件在实际普通入口是否能保住圈外面，要看该入口自己的回执和保存件。[双面、三态的原生渲染结果](SHARED_TEXEL.json) · [复现脚本](shared_texel_control.py)

两个测试均在独占后台 Blender 中运行。输入文件和摘要见来源实测，实验使用的临时图像随进程收尾清理。可分别运行下列命令重新取得实测结果。

```powershell
& 'D:/Tools/blender5.2/blender.exe' -b --factory-startup --disable-autoexec -t 4 --python-exit-code 13 -P verification/m6_skin_appearance_layer_094/qualify_source.py
& 'D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe' -B verification/m6_skin_appearance_layer_094/shared_texel_control.py
```
