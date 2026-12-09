# 图像证据

保留原图哈希、原始像素和图号。板上的多幅视图各自登记视口，镜头透视下的裂缝、阴影和贴图边只作为待核线索。从图像提出可复测的判断，回到相同 ID 的模型、网格、UV、单元边或正射尺寸核验。

如果工作环境装有 Ultralytics、PyTorch 和本地 YOLOE prompt-free 权重，可运行本地检测。输出记录权重哈希、阈值、像素尺寸、每个框及相应的轮廓；零个目标也是一种运行结果。用户应检查错检和漏检。

```sh
python scripts/detect_image.py examples/court-overview.png --weights model.pt --out build/detections.json
```

需要独立的短句观察时，可用示例 CSV 分批喂给本地 SmolVLM。CSV 路径以运行命令的目录为准。复核过的运行器固定为 HuggingFaceTB/SmolVLM-500M-Instruct 的 `753c1752602b5e739af7a7fa6947a635051897a3` 版本，校验权重 SHA-256，并按图像哈希续跑。结果中的 `visual_hypothesis` 记录模型原话；应与几何回读、独立观察和实测分别归档。[模型版本](https://huggingface.co/HuggingFaceTB/SmolVLM-500M-Instruct/tree/753c1752602b5e739af7a7fa6947a635051897a3)

```sh
python scripts/observe_batch.py --model path/to/SmolVLM-model --images examples/figures.csv --out build/observations.jsonl
```

这两个入口使用单独安装的模型环境。发布示例实测使用 Ultralytics 8.3.232、Transformers 4.57.6、PyTorch 2.13.0、TorchVision 0.28.0 和 Pillow 12.1.0。YOLOE 使用 `yoloe-11s-seg-pf.pt`，SHA-256 见示例回执。若缺权重、设备或模型运行权限，保留待测图号，仍可逐幅人工核读并运行平面和模型的米制核查。仅在确有检测回执或生成回执时登记模型运行。
