# 水边草地与硬铺的米制交接

在同一坐标系登记必须保留的通行面、树池和坐席。平面用米制 GeoJSON Polygon，外圈与孔洞闭合。所有标高共用场地基准。对既有项目，保留场地版本、坐标换算、门轴和机位，记录受改造影响的砖件与仍有通行证据的区段。

## 水底、岸边和草域

斜岸的中心床底可小于液面。用 `submerged_slopes` 提供水下边坡的独立多边形，与中心床底合计覆盖液面并保留岛孔。深度范围描述中心床底，边坡一路升至水线。原创阅览庭以直壁另作练习。

水面登记独立标高。水底按同一平面轮廓记录最低与最高标高，分别量出最深处与最浅处。岸边登记带孔多边形与岸顶标高，复核岸内边与水面边界的实接，以及自由水面至岸顶的高差。每块草底写清其场地依据，草簇按完整占地检验是否越出草域、侵入岸边或现有净路。渲染端用相同几何 ID 装配水体及底材、草底及草簇，另交实际机位和可见性证据。

独立练习是一处阅览庭。南侧浅渠靠长边布置，全宽 1.40 m 的东西通行面在北侧。渠西为晨光草地，渠东为座前背风草地。两块草域与 0.20 m 宽的渠岸各留 0.10 m 间隔。示例的水深范围为 0.08 至 0.15 m，水面低于岸顶 0.04 m。上列尺寸仅对应这个练习。[米制示例](../examples/reading-garden-layers.json)

## 查找并绑定硬质铺地

资源口径为原有 35 项配方、PBR 与变体加上 140 套新增 PBR。花砖按场心、直边和阳角成套选型，再回到实际构件查北向、旋转、峰谷和四处接缝。盲道按行进、转向及提示节点评估端口与可见净面。树池环须标出嵌铺或散铺、颗粒边界、内外收口和既有排除域。模型绑定记录资源 ID、物理周期、UV、顶面及侧壁、实例 ID 和对应铺地版本。

- 公开材质来源固定在 `188ad63af4386dfc8ae150fef930ee13ef229b23`。新增 PBR 的索引 SHA-256 为 `75db2802a7339b10627557da9351dc41435519a0890529ad8300e3bcafe1c1da`。[新增资源索引](https://github.com/wanghezhenwanghezhen/lowpoly-material-library/blob/188ad63af4386dfc8ae150fef930ee13ef229b23/assets/hardscape/index.json)
- 35 项基线的清单 SHA-256 为 `c533b69e9c0e31c0fb426dc3cf1f61b499e41dd2c3c186426300bb964d539dc8`。[旧资源清单](https://github.com/wanghezhenwanghezhen/lowpoly-material-library/blob/188ad63af4386dfc8ae150fef930ee13ef229b23/assets/hardscape/baseline.json)

## 运行

```sh
python scripts/ground_layers.py plan examples/reading-garden-layers.json
git clone https://github.com/wanghezhenwanghezhen/lowpoly-material-library.git materials
git -C materials checkout 188ad63af4386dfc8ae150fef930ee13ef229b23
python scripts/ground_layers.py catalog materials/assets/hardscape/index.json HS-FL-01 HS-FL-03 HS-FL-04
```

第一条命令仅需 Python 和 Shapely。后面三条将公开材质仓放入本地 materials 目录，以固定版本校验索引和候选 ID。校验器分别输出水深、岸边覆盖、草簇越界与通路侵入。公开示例的输出适合核对平面尺寸，实际草簇投影、岸边遮挡、液面折射及选材观感仍由目标机位检查。


### 草底的实边与剖切

逐段核对草床、挡边与岸石的顶底标高，再按机位记录接线可见性。把正常实边、诊断切面和草模块的唯一实例集合交到同一份[草底构造与诊断剖切](grass-edge-section.md)记录。
