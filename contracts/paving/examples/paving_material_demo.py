"""Generate a temporary, synthetic dark-joint pair and run the installed audit."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw


def main():
    script = Path(__file__).resolve().parents[1] / "scripts/paving_material_review.py"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch-root", type=Path, help="Existing writable parent for temporary images.")
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.scratch_root) as scratch:
        base = Path(scratch)
        frames = {}
        for variant, ink in [("a", 64),("b", 138)]:
            pic = Image.new("RGB",(81,81),(180,180,180))
            draw = ImageDraw.Draw(pic)
            draw.line((40,0,40,80), fill=(ink,ink,ink),width=3)
            draw.line((0,40,80,40), fill=(ink,ink,ink),width=3)
            path = base / f"{variant}.png"
            pic.save(path)
            frames[variant] = {"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                               "state":{"geometry":"fixture-plane","camera":"fixture-ortho","render_controls":"fixture-unlit"}}
        chart = {"id":"fixture-only","role":"detail","changed_variable":"only line pigment 64 to 138, neutral sRGB",
                 **frames,"probes":[{"part":"x-axis-band","role":"ordinary joint",
                                     "pixels":[[22,15],[58,15]]}],
                 "scale_anchor":{"pixels":[[10,8],[70,8]],"metres":1,"source":"synthetic orthographic scale"}}
        record = {"schema":"paving-material-review-input/1","encoding":"sRGB","views":[chart],
                  "missing":{key:"synthetic detail only" for key in ("neighbors","pedestrian","map")}}
        path = base / "fixture.json"
        path.write_text(json.dumps(record),encoding="utf-8")
        process = subprocess.run([sys.executable,str(script),"measure",str(path)],capture_output=True)
        if process.returncode:
            sys.stderr.buffer.write(process.stderr)
            return process.returncode
        result = json.loads(process.stdout)
        p = result["views"][0]["probes"][0]
        assert p["delta_dark_contrast_Y"] < 0 and abs(p["b"]["half_depth_width_px"]-3)<.00001
        sys.stdout.buffer.write(process.stdout)
        return 0


if __name__ == "__main__":
    sys.exit(main())
