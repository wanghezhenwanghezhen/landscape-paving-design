"""Make an original two-band quarter-turn tile and four-corner assembly."""
import argparse
import json
from math import hypot
from pathlib import Path
from PIL import Image


def generate(directory):
    directory.mkdir(parents=True,exist_ok=True)
    size=64
    tile=Image.new("RGB",(size,size))
    for y in range(size):
        for x in range(size):
            radius=hypot(size-1-x,size-1-y)
            color=(220,204,171)
            if 23 <= radius <= 27:
                color=(69,110,97)
            elif 31 <= radius <= 34:
                color=(142,83,63)
            tile.putpixel((x,y),color)
    tile.save(directory/"motif-unit.png")
    layout={"max_delta_rgb8":0,"textures":{"quarter":{"path":"motif-unit.png","allowed_ccw":[0,90,180,270]}},
            "tiles":[]}
    board=Image.new("RGB",(2*size,2*size))
    for x,y,turn in [(0,0,0),(1,0,270),(0,1,90),(1,1,180)]:
        layout["tiles"].append({"id":f"corner-{x}-{y}","col_row":[x,y],"texture":"quarter","ccw_deg":turn})
        board.paste(tile.rotate(turn),(x*size,y*size))
    (directory/"motif-layout.json").write_text(json.dumps(layout,indent=2)+"\n","utf8")
    board.resize((256,256),Image.Resampling.NEAREST).save(directory/"motif-preview.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    generate(parser.parse_args().out)
