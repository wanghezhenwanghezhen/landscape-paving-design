# 景观铺地设计

把地块的步行环路、树庭座前、门槛和起铺线放进同一张米制图，再从同一组实体生成线稿、排砖图、材质清单和人视。此仓库可独立安装为 Codex 技能，也可直接用 Python 处理自己的场地。

![原创双门树庭与绕树步行环路的实际渲染](examples/court-overview.png)

## 安装

将本仓库克隆或解压到 Codex 用户技能目录的 `landscape-paving-design` 子目录，确保 `landscape-paving-design/SKILL.md` 直接可见。开始新对话后输入 `$landscape-paving-design`，附上场地平面、坐标单位、入口、须保留的路径和可改范围。默认目录为用户主目录下的 `.codex/skills`，自定义安装可用自己的 `CODEX_HOME/skills`。

```sh
git clone https://github.com/wanghezhenwanghezhen/landscape-paving-design.git
cd landscape-paving-design
python -m pip install -r requirements.txt
python scripts/verify_examples.py
python scripts/verify_material.py
```

上述命令适用于直接运行工具。Python 需 3.11 或更高版本。几何依赖 Shapely 2，制图依赖 Pillow 10 或更高版本，完整三维场景另需可在命令行运行的 Blender。中文排版可以通过 `LANDSCAPE_FONT` 指定已安装的中文字体文件。

## 运行一次完整示例

```sh
python scripts/design_delivery.py examples/court.json --out build --through selection
python scripts/pave_patch.py examples/patch.json build/net.json
python scripts/paver_cuts.py --net-layout build/net.json --half-axis long
python scripts/design_delivery.py examples/court.json --out build --through scene
```

第一条命令生成平面、立剖、排版图、编号选材板和清单。最后一条调用 Blender 生成可编辑场景，以及总览、人视和对应的对象 ID 色图。Blender 未进入 PATH 时可传 `--blender <可执行文件>`。只需线稿时使用 `--through lines`。图纸输出位置和阶段指纹可在 `build/delivery.json` 中查到。没有几何计算环境时，可以先审阅[现成案例及其局限](examples/README.md)，稍后按合同重算。

| 任务 | 入口 |
|---|---|
| 保留闭环与双入口、量座前落脚和树池实接边 | [步行合同与示例命令](references/walking.md) |
| 从实际端口排整砖、计算标准半砖、列出异形片 | [单元、收边与对花](references/setout.md) |
| 复核相邻底面、长线功能、人尺与门净高 | [场地检查数据](examples/court.json)的 `paving_context`，结果见 `delivery.json`。 |
| 取得 PBR 贴图、记录低多边形材质选择与模型槽位 | [材质交接](references/material-handoff.md) |
| 查公版与主技能关系、逐类许可 | [来源与署名](ATTRIBUTION.md) |

代码使用 Apache-2.0，项目原创图像、文档和示例数据使用 CC BY 4.0。[Apache-2.0](LICENSE) · [CC BY 4.0](LICENSES/CC-BY-4.0.txt)

## 水边草地与硬铺

随包的阅览庭练习用同一套米制轮廓校验水深、岸线、两块草地、草簇投影与通行净面。同一入口还能核对固定版本的 175 项硬质铺地目录与所选材质编号。[运行米制练习](references/water-grass-hardscape.md)

在水岸复测时，分别拾取步道、湿草和阴影；结合实体侧壁、草心连通和同机位实帧检查修复。[水岸、围砖与草缘复测](references/shore-edge-review.md)
