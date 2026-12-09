"""Run a separately installed local YOLOE model on one original figure."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageOps


def checksum(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source,"sha256").hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    p.add_argument("--weights",type=Path,required=True,help="Local YOLOE prompt-free .pt model")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--conf",type=float,default=.18)
    p.add_argument("--iou",type=float,default=.55)
    p.add_argument("--size",type=int,default=800)
    p.add_argument("--device",default="cpu")
    a=p.parse_args()
    if not a.weights.is_file():
        p.error("Provide an existing weight file")
    from ultralytics import YOLOE, __version__
    model=YOLOE(str(a.weights.resolve()))
    with Image.open(a.image) as raw:
        frame=ImageOps.exif_transpose(raw).convert("RGB")
    settings=dict(conf=a.conf,iou=a.iou,imgsz=a.size,device=a.device,max_det=160)
    output=model.predict(frame,verbose=False,**settings)[0]
    masks=output.masks.xy if output.masks is not None else []
    rows=[]
    for i,b in enumerate(output.boxes):
        cls=int(b.cls.item())
        rows.append(dict(label=output.names[cls],class_id=cls,confidence=float(b.conf.item()),
                         xyxy=b.xyxy[0].tolist(),mask_xy=masks[i].tolist() if i<len(masks) else []))
    result=dict(image_sha256=checksum(a.image),weights_sha256=checksum(a.weights),engine_version=__version__,
                coordinate_system="Decoded, EXIF-oriented source image pixels; top-left origin",
                width=frame.width,height=frame.height,settings=settings,objects=rows)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n","utf8")
    print(f"{len(rows)} detected objects, {frame.width} x {frame.height} px")


if __name__=="__main__":
    main()
