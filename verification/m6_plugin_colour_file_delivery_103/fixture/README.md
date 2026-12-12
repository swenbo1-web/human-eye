# 103 独立交件核验

本目录从已封存的 102 Artec 1357e946 与 101 Lee 3b853ceb 实物核 103 工程、App 预飞、正式两题。每份当前稿重开均使用新 Blender 进程，独立渲染从已打开的材质和两张原相机取证，未把旧登记照片硬链接当作工作件。原件在 [本轮 fixture](D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/fixture)。

## 读回依据

- origin103.py 核实旧 Blender 文件及交付来源摘要。依据旧稿的逐纹素实测记录、全部登记输入和参照 RGB，在内存中重建应有的恢复图。保留全部 197 行的原值、参照与实际取舍。最初数组只读，重放原失败见 ORIGIN_001_FAILURE.json，修改为在内存副本构建后通过，未写任何旧文件。
- cold103.py 复用 102 读回、100 同光与 099 全纹素核验代码。检查现场副本中两条材质输入的完整 RGB、打包内容和透明度，逐面核原许可与保护，检查网格、UV、形态键、法线、材质使用者、其他通道、灯光和相机。比对开关和复开，另重渲零反弹和直接底色。工作进程只收登记源、许可、选框和实际试稿，健康照片仅在独立评分时读取。
- oracle103.py 将读回、同稿四图、三态预测和实际来源绑定。COLD_CHECK.json 给出每视图像指标与普通原始回包，OUTPUT/NATIVE.json 保存原生数据及图像文件索引，EVIDENCE.json 保留前版与现稿的每一格和整图复算。
- links103.py 逐条核对普通保留、验证、同操作重读的五条真实路径，另外核对修前重渲。用保存凭据、操作、当前稿、角色、登记身份、逐文件物理标识与字节验证，逐项比对实际 Blender 成品独立重渲。LINKS.json 对正式终答的原文字面另列五个角色；实际传入模型和原题附件由客户端验收记录。
- spawn103.py 的 PROCESS.json 记录独立读回者的进程生命周期、CPU 和 Windows 工作集高水位。OUTPUT/STAGES.json 单列每次双视渲染及其余时间。下表均为独立验收成本，未计入自然题用时。

| 目录 | 实物 | 冷开及重渲秒 | 峰值工作集 MiB |
| --- | --- | ---: | ---: |
| E_save_001 | Artec 工程实存 | 55.291 | 1476.53 |
| E_lee_001 | Lee 工程实存 | 38.417 | 467.55 |
| E_revert_001 | Artec 撤回前核验副本 | 45.897 | 1473.77 |
| APP_artec_001 | Artec 零模型预飞 | 45.329 | 1475.88 |
| APP_lee_001 | Lee 零模型预飞 | 37.787 | 467.14 |
| S01_001 | 正式 Artec | 44.072 | 1463.84 |
| S02_001 | 正式 Lee | 35.395 | 458.89 |

## 真实差异

[Artec 稿](D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/7a724b82/delivery/lift-colour-a25eb4897f76c0c2f7242ad6.blend) 的自选框为 [930,500,1080,660)。[Lee 稿](D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001/d7238815/delivery/lift-colour-097dc0039584d888ae0bfe29.blend) 为 [965,570,1065,645)。选择框相对上次均有变化，实际 194、195 处修复及 3、2 处保留逐格相同。原生材料分配、最终打包底色和两视重渲像素与各自上一稿相同。Artec 正面框外 22 像素变化，Lee 框外 363，均接近原登记参照。两视仍分别有 5、5 和 41、44 个像素与参照不一致。

两件交付的五个角色均按终答字面路径绑定。四张修前重渲都与登记原件同 RGB、不同 PNG 字节，五件中的两张修前图实际取自登记原件。交付后各自物理独立。两次正式稿各有一份保留回执，工程各验证三份同操作回执，零模型预飞各两份。撤回前核验副本不计作用户可编辑交件。

## 复核入口

在本目录使用原隔离 Python 加 -B。脚本以独占创建保留原结果，复现应在独立副本使用新标签，并随标签更新引用。运行原生检查时各组顺次执行。

    python -B origin103.py
    python -B oracle103.py artec engineering/b_save_001/texture E_save_001
    python -B oracle103.py lee engineering/b_lee_001/texture E_lee_001
    python -B oracle103.py artec engineering/b_revert_001/texture E_revert_001
    python -B oracle103.py artec consumer/p001/7a724b82 APP_artec_001
    python -B oracle103.py lee consumer/p001/d7238815 APP_lee_001
    python -B oracle103.py artec consumer/m001/7a724b82 S01_001
    python -B oracle103.py lee consumer/m001/d7238815 S02_001
    python -B links103.py E_save_001 E_lee_001 APP_artec_001 APP_lee_001 S01_001 S02_001

清理脚本只针对本批追溯到来源的缓存和可重建件。按确认过的计划摘要执行，保留全部用户图像、发布凭据、移走及改写测试的备份、正式与预飞原件。完整计划、删除收据、逐图解码与交付件复开记录见 [清理收据目录](D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103/cleanup_103_receipts)。
