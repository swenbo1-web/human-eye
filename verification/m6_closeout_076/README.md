# M6 第 076 轮收尾与历轮实验归档

研究暂停在第 076 轮。[下载历轮实验结果包](./experiment-results.zip?raw=1)。ZIP 大小为 39,557,431 字节，包含 5,483 项报告、评分、数表和清单。包内的 `CONTENTS.tsv` 记录每项的归档路径、来源、大小和 SHA-256。ZIP 的 SHA-256 为 `3ac709c4c76bb784d1ec032d6b3518214c0fab052d3e2bcd2531b9556f7293f9`。[结果包核验记录](./RESULT-PACK.json)

## 如何追溯一轮实验

在提交索引中按轮次查找 `id` 和 `fixed_commit`，即可在本仓库打开当时的交付。索引涵盖 81 个固定提交，包括补测和恢复。第 076 轮的实施交付为 `5077af01`。[历轮提交索引](./commits.json) · [076 实施和完整报告](https://github.com/swenbo1-web/human-eye/tree/5077af01d9360225939382ea73b10bb6cc8302f0/verification/m6_plugin_same_side_surface_transfer_076)

85 份主清单对应 167,690 项原始文件，共 58,585,395,027 字节。原始 Blender 场景、全尺寸图片、现场日志保存在实验机。仓库提供逐项校验表，解压后的每行包含实验目录、相对路径、字节数、SHA-256 和核验结果。047 恢复批的 1,884 项和 006 启用批的 38 项另行核实。[逐文件校验表](./original-files.tsv.gz?raw=1) · [各清单汇总](./ORIGINALS.json)

## 第 076 轮结果

Artec 有同侧损前参照。独立 Blender 重开工程稿后，形态键关闭和恢复均与存档坐标逐点吻合。64 个许可内的点移动，许可外移动点为零。524 个未标注面的面积加权均方根误差从 0.30515 降至 0.27684 毫米，仍有 59.47 平方毫米超过容差。模型看稿后撤回了那次试修，工程另存件已留档。[独立重开与复算](./076-cold-readback.json) · [交付物校验记录](./DELIVERIES.json)

风持的历史与当前纵向只有 15/57 点能在同一皮肤层比较，本轮保留现稿。Face Cap 的跨表情试验也保留现稿。[三组实验报告](https://github.com/swenbo1-web/human-eye/blob/5077af01d9360225939382ea73b10bb6cc8302f0/verification/m6_plugin_same_side_surface_transfer_076/REPORT.md)

## 本地清理

已清理旧测试解包副本、临时文件和缓存共 153,456 个，合计 4,770,580,963 字节。清理前后均核对了全部 85 份主清单，随后从三份旧 TAR 及一份恢复 ZIP 各还原一份文件。下列回执记录的是推送之前的本地收尾状态，其中的磁盘路径供实验机复核使用。[本地收尾回执](./RESULT.json) · [删除后复核](./POST-CLEANUP.json)
