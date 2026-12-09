"""Compare registered RGB motif ports on a rectangular grid of quarter-turned unit textures."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageChops


def compare(data, base):
    limit = data["max_delta_rgb8"]
    if type(limit) is not int or not 0 <= limit < 255:
        raise ValueError("Declare a project tolerance in [0,254]")
    textures, hashes, poses, ids = {}, {}, {}, set()
    for key, item in data["textures"].items():
        path = base / item["path"]
        hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        with Image.open(path) as src:
            textures[key] = src.convert("RGB")
    for tile in data["tiles"]:
        cell = tuple(tile["col_row"])
        k, turns, label = tile["texture"], tile["ccw_deg"], tile["id"]
        if len(cell) != 2 or any(type(n) is not int for n in cell) or cell in poses or label in ids:
            raise ValueError("A tile needs a unique ID and integer grid position")
        ids.add(label)
        if turns not in (0, 90, 180, 270) or turns not in data["textures"][k].get("allowed_ccw", [0,90,180,270]):
            raise ValueError("Unsupported motif rotation for " + label)
        poses[cell] = (label, textures[k].rotate(turns, expand=True))
    seams = []
    for (x, y), (a, im) in poses.items():
        for direction, cell in (("E", (x+1,y)), ("S", (x,y+1))):
            if cell not in poses:
                continue
            b, other = poses[cell]
            if direction == "E":
                left = im.crop((im.width-1, 0, im.width, im.height))
                right = other.crop((0, 0, 1, other.height))
            else:
                left = im.crop((0, im.height-1, im.width, im.height))
                right = other.crop((0, 0, other.width, 1))
            if left.size != right.size:
                raise ValueError("Unregistered texture resolution at " + a + "/" + b)
            delta = max(hi for _, hi in ImageChops.difference(left, right).getextrema())
            seams.append({"a":a, "b":b, "direction":direction, "max_delta_rgb8":delta, "within_limit":delta<=limit})
    if not seams:
        raise ValueError("Supply at least one pair of adjacent tiles")
    return {"seams":seams, "failed":sum(not s["within_limit"] for s in seams),
            "max_delta_rgb8":max(s["max_delta_rgb8"] for s in seams), "texture_sha256":hashes,
            "scope":"Aligned edge texels only. Verify near-edge tangent, field motif and world-space grout separately."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    result = compare(json.loads(args.input.read_text(encoding="utf-8-sig")), args.input.resolve().parent)
    print(json.dumps(result,ensure_ascii=False,indent=2))
