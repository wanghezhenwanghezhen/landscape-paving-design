# 来源和许可

署名使用 **landscape-paving-design contributors**，附本仓库、相应许可和修改说明。公开技能名为 `landscape-paving-design`。项目主技能使用 `landscape-layout-learning` 名称，多范式构件接口来自 `multi-paradigm-modular-modeling`。[仓库地址](https://github.com/wanghezhenwanghezhen/landscape-paving-design)

| 内容 | 来源 | 许可 |
|---|---|---|
| `scripts/` 与 `tests/` 中的原创 Python、`requirements.txt`、版本控制配置、原创尺度模型 `examples/scale-fixture.obj` | 项目景观出图、步行测量、端口放样、图像识别调用和公版验证代码，以及本库构造的量具模型 | [Apache-2.0](LICENSE) |
| `SKILL.md`、README、`references/` 文档、原创示例 JSON/GeoJSON/CSV/JSONL 与 PNG、来源指纹表 | 项目编写的工作方法、独立合成的树庭及其图纸、原创渲染与测量记录；模型观察保留原始结果并注明来源和局限 | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) |

后续收入的原创演示视频同样使用 CC BY 4.0。本版发布五张原创图像。再分发时请列出作者、仓库链接、许可链接，并标明所作修改。

公开实现保留从单一设计生成平立剖、材质选型和 Blender 场景的主体代码，并提供实际的环路/树庭、相邻铺面/人尺及整半砖检查。公版出图使用独立 `delivery.json`，字体可由用户指定。参考项目的照片、数据库、训练权重、原会话及现场图纸不参与分发。示例采用独立坐标和参数，可以离线运行。

本版使用 2026-12-09 核过的安装源。主技能的 `paving-clearance` 和 `paving-material` 子命令在公开入口沿用同一输入格式；后者默认连接本库的离线材质合同。源版次、公开脚本的 SHA-256 与移植差异均可查询。[冻结文件清单](references/source-lock.json)

**材质合同的署名为 lowpoly-material-library contributors。** `contracts/paving/` 的 8 个文件从发布版本 `paving-material-review/3.0.0` 逐字节收录。该目录的 Python 文件使用 Apache-2.0，Markdown 和 JSON 使用 CC BY 4.0。两份许可原文均随本库提供。[固定源码目录](https://github.com/wanghezhenwanghezhen/lowpoly-material-library/tree/a3c4de6a68860e6a38a98f94e3225c0f0be87d12/contracts/paving) · [原库分类署名](https://github.com/wanghezhenwanghezhen/lowpoly-material-library/blob/a3c4de6a68860e6a38a98f94e3225c0f0be87d12/ATTRIBUTION.md)

Pillow、Shapely、Blender 和可选的视觉模型环境由使用者单独安装；它们的许可及组件依各自发布版本。随附的 Apache 与 CC 许可为官方文本。[Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0.txt) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode.txt)

阅览庭米制示例及其说明由 landscape-paving-design contributors 原创，使用 CC BY 4.0。米制几何检查代码使用 Apache-2.0。硬质铺地目录的 175 项信息及索引指纹来源署名为 lowpoly-material-library contributors，目录数据适用 CC BY 4.0；由使用者从固定版本取得贴图并按原库许可署名。[目录出处及许可](https://github.com/wanghezhenwanghezhen/lowpoly-material-library/tree/188ad63af4386dfc8ae150fef930ee13ef229b23/assets/hardscape)
