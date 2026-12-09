# 步行与树庭

一条闭环需要说明它环绕哪些实物、保留哪些节点以及两端从何处进入。在平面中心线上标注节点顺序，将整条线连同折角按目标净宽展开。给不同使用时段各一份有效的承托面与排队、坐下、开门、护栏等实际占用包络，同一个物体的冠幅和树干占地分别处理。把占用对象、窄口米制坐标、差集面积、测量机位及剩余证据列入交付。

```sh
python scripts/route_profile.py examples/route.json --out build/walk
```

- `surfaces` 是带洞 Polygon 或 MultiPolygon，含 ID、`walkable`、`z` 或 `height_plane`。同平面投影有上下两层时，用 `level` 指定路径所在层。`routes` 给轴线 `points` 和通行全宽 `width`；数据不全的区域会落入待核面积。
- `obstacles` 给实际平面、底顶标高与 `blocks_walk`。`required_loops` 声明闭合路径、必须围合的对象 ID、接驳路径 ID 和每条接驳另一端实际应落到的门槛点。保留路线上的其他特定节点或峰值候队时，把它们作为任务条件单独回放。
- `space_plan` 给场地完整红线对应的 `domain_ids`、必须预留的 `route_ids` 和既有/候队占用的 `exclude_ids`。以设计域扣除实际全宽步带及占用，再考虑布置。输出 GeoJSON 里的剩余面代表几何余量，具体支承、种植或施工条件需另查。[示例净分区](../examples/space-plan.geojson)
- `tree_courts` 列出有实高和可走性的 `surface_ids`、真实池缘 `rim_ids`、坐具与脚面、侧向接入面的 `use_areas`，以及本次要求的共边长度 `min_shared_edge`。座面、起身面和接入面需要落在同一块连续面；池土、内缘、侧壁和压顶分别检查。根区内不铺板。
- `views` 可记录沿线里程、眼点、目标 XYZ 及其 ID。计算给出视线和已登记包络的交点。枝叶孔隙、材质透明度及最终阅读距离另用同点实帧复查。

示例环路轴长 27.6 m、设计全宽 1.2 m，连接东西两处入口及北侧平台，平台与根区的边界共 8 m。两把座椅和各自前方的脚面都落在同一块木面上。将环末段取消、把接驳端点移离门槛或把脚面移出平台，会得到不同的失败项。`python scripts/verify_examples.py` 回放这些变化。
