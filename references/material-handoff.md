# 从铺装构件到材质槽

铺地调用材质技能 `lowpoly-material-expression` 的发布合同 **paving-material-review/3.0.0**。本库内嵌公开版本的合同及 7 个配套文件，源码和示例均可离线运行。合同 SHA-256 为 `6df371bf05e55259496b4a77edf394325e8c0bdf33136dad92d17eeca052699f`。[本地规范](../contracts/paving/references/paving-material-review.md) · [固定版本原件](https://github.com/wanghezhenwanghezhen/lowpoly-material-library/tree/a3c4de6a68860e6a38a98f94e3225c0f0be87d12/contracts/paving)

```sh
python scripts/verify_material.py
python scripts/design_delivery.py paving-material verify-contract
python contracts/paving/examples/paving_material_demo.py
python contracts/paving/scripts/check_tile_seams.py contracts/paving/examples/tile-seams.json
python scripts/design_delivery.py paving-material measure scene-record.json --require-three-views
```

前四条随库运行。最后一条传入项目自己的采集记录。将每个机位的 A/B 帧和哈希、几何/相机/色彩链读回、唯一变化的变量，以及穿过指定材质槽的已命名像素剖面写入记录。检查邻地、行人和全图三种视角。如果机位或量线不足，工具会报告缺项。示例合成线仅用于校验测量公式。

用 `python -m unittest discover -s tests` 可以在临时副本中改变检查器的字节，验证固定版检查会在调用检查器之前拒绝该副本。

交接对象以场地版本、实体 ID 和实际材质槽为准。记录模型 SHA-256、世界单位、完成面和可见侧面、局部 UV 轴、物理重复周期、允许转向、混用的实例及拼接边。候选材质记录 R03 编号、独立试色的槽名、适用机制和退回方案。例：错缝板列的路面可试 M-009；纵向木面可试 M-012，切断的板端另试 M-013。选择的理由应落到板缝、纹理走向或近景表面。

1. 固定同一个模型、布局、相机、灯光、环境、曝光、色彩转换、阴影及后处理。先读回顶点与索引、面法线与几何法线点积、绕序、UV 方向、逐面的材质索引和实例最终绑定。场心、直边、角件、砂床和侧壁分别登记。若某半板实际绑定 `stone_edge`，核读其各通道后作定点处理。同编号家族或相邻面上的 `stone` 配置不能证明该实例的顶面、侧面或所有通道已经覆盖。
2. 对近景样方读取基色、法线、粗糙度、金属度、AO 和高度的实际输入。基色使用 sRGB，法线与 ORM、深度使用数据色彩空间。给高度原单位、零点和解码；减弱重复微法线前先核实模型或几何已有的真实起伏。
3. 同机位出原材质、写实和低多边形候选。在接边处额外比较顶视示意、人视掠角及最终地图分辨率，记录属于该材质 ID 的像素差。按单变量关闭法线、粗糙度、投影、轮廓或实例，再判断原因。粗框可定位损坏区域，净缝宽要回到米制几何。
4. 回写真实使用的输入哈希、槽位、目标尺度、控制项、差异和仍需判断的有限区域。技术验证和美术批准分别标注。

在独立材质库可查 12 套按物理周期发布的 PBR、程序化试件及 R03 候选。缺该库时，随包的程序材质仍可完成路网、排砖、镜头和材质示意图；在交接表登记实际缺少的输入。[PBR 资源](https://github.com/wanghezhenwanghezhen/lowpoly-material-library/tree/5a5139685760243859a0bb0daa42a35130327f14/assets/paving)

成套花砖、导向与提示盲道和嵌铺卵石的选择可从硬质铺地目录查取。固定版本共 175 项，包含 140 套新增 PBR 以及 35 项沿用资源。将材质 ID 关联至场地实例，并按原材数据复核米制周期、北向和通道。[硬质铺地目录和米制交接](water-grass-hardscape.md)
