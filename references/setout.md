# 端口、单元与净轮廓

直线区域可从单件开始；跨材质换面、侧墙收边和架空木板从接边剖面开始；松散石子、地被和泥土从分布区域、密度、止边和种子开始。混合节点把各侧单元放到同一完成面和接线，再检查边缘承托、实际净距与通行。

| 记录 | 用途 |
|---|---|
| 起铺端口 | 两点、正向、完成面标高、连接对象、净宽和场地变换。 |
| 单元卡 | 名义节距、实体净长宽、每边缝份、厚度、局部轴、UV 原点与物理周期。图案砖另附边缘交点、切向、端口类别及允许旋转。 |
| 实际净轮廓 | 行列号、单元 ID、世界顶点、孔洞、边件、转向、能否使用目录半砖；窄裁片说明支承与原因。 |
| 接边剖面 | 两侧基层、顶面、侧壁、倒角、最小和最大净距、转角/末端及材质槽。沿共边法向测量，保存局部位置。 |

在仓库根目录运行下例。第二条命令逐片按净轮廓检查矩形与轴向，第三种等级为须核查的异形片。

```sh
python scripts/pave_patch.py examples/patch.json build/net.json
python scripts/paver_cuts.py --net-layout build/net.json --half-axis long
python scripts/check_exclusions.py build/net.json examples/exclusions.json --write-contract build/clearance.json
python scripts/design_delivery.py paving-clearance build/clearance.json
```

先创建输出文件的上级目录。这里直板节距为 600 × 300 mm，纵横各预留 4 mm。整板净面 596 × 296 mm，沿长轴半模为 296 × 296 mm。3.6 × 1.2 m 的独立面积扣去两边退缝后，试排为 22 整、4 半、0 异形。三角形面积即使恰为一半，也需要单列；矩形轮廓检查通过后仍要核对纹样方向、UV 与边缘端口。

第三条命令将净砖转换成主技能的正式 `paving-clearance` 输入。将完成面和植池真边界变换到同一层、同一米制坐标，以带孔净轮廓逐一求交。输出含砖号、禁铺区域、相交面积、最小距离和实际冲突项。几何侵入超过 10⁻¹² m²，或者最近距离小于设计净距并超出毫米比对容差时，返回退出码 1。示例回放在两块砖上插入跨缝植池，实际净砖侵入 0.01232 m²；从铺地轮廓扣除同一实孔后重新排砖，重叠面积回零。另一个反例没有重叠，但只有 2 mm 缝，仍达不到设定的 3 mm。第四条用正式入口重算同一合同。

当单元目录指定沿短轴分模，例如 P03 的短向名义半模为 150 mm 时，两侧扣缝后是 **596 × 146 mm**。给上述方向的版式传 `--half-axis y`；若单元局部坐标相反则相应选择 x。596 × 148 mm 需要单列异形裁片。必要的斜切、微修边须保留实际尺寸、接边原因和模具身份。

需要拟合平面 2∶1 人字拼时，在场景中建立 `pattern=herringbone` 的材料并赋给实际分区，再运行 `python scripts/paver_cuts.py site.json MATERIAL_ID --subdivisions 4`。输出按异形数、小裁片数及总裁片数比较有限个相位；净缝、锯耗、花纹和余料复用要另算。弧形、扇形或曲岸区域应采用其真实径向排版或专门边件。

成组花砖先在未透视的同尺度端面上以同相位比较相邻边。对每个旋转实例将 UV 边还原到场地共边坐标，核对纹线交点、切向、底色及缝距。先拼场心、四边、四角，再检查与石材交界处。最后用同一机位的同光对照确认是否有孤立强调、整片过亮或远景闪纹。[公开铺地 PBR 与 5×5 拼样](https://github.com/wanghezhenwanghezhen/lowpoly-material-library/tree/5a5139685760243859a0bb0daa42a35130327f14/assets/paving)

随包提供一张原创的双带四分之一圆角砖。执行 `python scripts/motif_edges.py examples/motif-layout.json` 会按各实例旋转读取四条共边，报告每条边最大的 RGB8 通道差。示例要求完全相等；把右上角转错一次，至少一个接口会失败。近边切向、整片图案和实体灰缝须分别复查。[查看四角拼样](../examples/motif-preview.png)
