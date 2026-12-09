"""Measure named pavement cross-sections in controlled sRGB A/B renders."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys


CONTRACT = Path(__file__).resolve().parents[1] / "references/paving-material-contract.json"
REQUIRED_VIEWS = ("neighbors", "pedestrian", "map")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def verify_contract():
    contract = read(CONTRACT)
    root = CONTRACT.parents[1]
    for rel, expected in contract["files_sha256"].items():
        target = (root / rel).resolve()
        if not target.is_relative_to(root.resolve()) or sha(target) != expected:
            raise ValueError(f"contract SHA mismatch: {rel}")
    return {"version": contract["version"], "contract_sha256": sha(CONTRACT),
            "verified_files": list(contract["files_sha256"])}


def point(value):
    x, y = value
    if not all(isinstance(p, (int, float)) and not isinstance(p, bool) and math.isfinite(p) for p in (x, y)):
        raise ValueError("coordinates must contain two finite numbers")
    return x, y


def luminance(pixel):
    r, g, b, alpha = pixel
    if alpha != 255:
        raise ValueError("probe crosses nonopaque pixels; use an opaque capture or move the probe")
    def linear(byte):
        value = byte / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    return .2126 * linear(r) + .7152 * linear(g) + .0722 * linear(b)


def sample_image(image, x, y):
    if not (0 <= x <= image.width-1 and 0 <= y <= image.height-1):
        raise ValueError("probe outside capture")
    x0, y0 = int(x), int(y)
    x1, y1 = min(x0+1, image.width-1), min(y0+1,image.height-1)
    result = 0.
    for col, wx in [(x0, 1-(x-x0)), (x1, x-x0)]:
        for row, wy in [(y0, 1-(y-y0)), (y1, y-y0)]:
            if wx*wy > 0:
                result += wx*wy*luminance(image.getpixel((col,row)))
    return result


def crossing(profile, center, step, threshold):
    inner = center
    while 0 <= inner+step < len(profile):
        outer = inner+step
        if profile[outer] >= threshold:
            return inner + step * (threshold-profile[inner]) / (profile[outer]-profile[inner])
        inner = outer
    return None


def measure_profile(image, endpoints):
    a, b = map(point, endpoints)
    length = math.dist(a,b)
    if length < 6 or length > math.hypot(*image.size):
        raise ValueError("probe must span at least six pixels and fit the capture")
    n = 2 * math.ceil(length / 2)
    values = [sample_image(image, a[0]+i/n*(b[0]-a[0]), a[1]+i/n*(b[1]-a[1])) for i in range(n+1)]
    flank = max(1, int((n+1)*.18))
    left, right = statistics.median(values[:flank]), statistics.median(values[-flank:])
    center = values[n//2]
    depth = min(left,right) - center
    result = {"center_Y":center, "left_Y":left,"right_Y":right, "dark_contrast_Y":depth,
              "half_depth_width_px":None}
    if depth <= 0:
        return {**result, "status":"center_not_darker_than_both_flanks"}
    threshold = center + .5*depth
    lo = crossing(values,n//2,-1,threshold)
    hi = crossing(values,n//2,1,threshold)
    if lo is None or hi is None:
        return {**result,"status":"half_depth_crossing_outside_probe"}
    return {**result,"status":"measured","half_depth_width_px":(hi-lo)*length/n}


def capture(info, base):
    from PIL import Image
    path = base / info["file"]
    digest = sha(path)
    if digest != info["sha256"]:
        raise ValueError(f"capture SHA mismatch: {path.name}")
    with Image.open(path) as source:
        return source.convert("RGBA"), digest


def measure_view(view, base):
    a, b = view["a"], view["b"]
    for field in ("geometry","camera","render_controls"):
        if not a["state"][field] or a["state"][field] != b["state"][field]:
            raise ValueError(f"{view['id']}: uncontrolled A/B {field}")
    first, sha_a = capture(a,base)
    second, sha_b = capture(b,base)
    if first.size != second.size:
        raise ValueError(f"{view['id']}: capture size mismatch")
    result = {"id":view["id"],"role":view["role"],"frame_sha256":[sha_a,sha_b],"size":first.size,
              "state":a["state"],"changed_variable":view["changed_variable"],"probes":[]}
    if view["role"] not in (*REQUIRED_VIEWS,"detail") or not view["changed_variable"]:
        raise ValueError("supply a recognized view role and the changed variable")
    role = view["role"]
    if role == "neighbors":
        context = view["context"]
        if not context["site_id"] or not context["neighbor_ids"] or context["site_id"] in context["neighbor_ids"]:
            raise ValueError("neighbors requires the site ID and other registered parcels in frame")
    elif role == "pedestrian":
        height = view["context"]["eye_height_m"]
        if not isinstance(height,(int,float)) or not math.isfinite(height) or height<=0:
            raise ValueError("pedestrian requires eye height above the local finished surface")
    elif role == "map" and not view["context"]["registration"]:
        raise ValueError("map requires actual map registration or projection reference")
    if role != "detail":
        result["context"] = view["context"]
    anchor = view.get("scale_anchor")
    if anchor:
        p, q = map(point,anchor["pixels"])
        span = anchor["metres"]
        if not anchor["source"] or not math.isfinite(span) or span <= 0 or math.dist(p,q) == 0:
            raise ValueError("scale anchor needs a positive projected span, real metres and source")
        if any(not (0<=x<first.width and 0<=y<first.height) for x,y in (p,q)):
            raise ValueError("scale anchor outside capture")
        result["anchor_px_per_m"] = math.dist(p,q)/span
        result["anchor_source"] = anchor["source"]
    for probe in view["probes"]:
        if not probe["role"] or not probe["part"]:
            raise ValueError("probe must name its material role and target part")
        ma, mb = [measure_profile(img,probe["pixels"]) for img in (first,second)]
        result["probes"].append({"part":probe["part"],"role":probe["role"],"pixels":probe["pixels"],
                                 "a":ma,"b":mb,"delta_dark_contrast_Y":mb["dark_contrast_Y"]-ma["dark_contrast_Y"]})
    if not result["probes"]:
        if not view.get("unresolved"):
            raise ValueError("record why this capture has no measurable part or cross-section")
        result["unresolved"] = view["unresolved"]
    return result


def audit(path):
    data = read(path)
    if data["schema"] != "paving-material-review-input/1" or data["encoding"] != "sRGB":
        raise ValueError("input must specify paving-material-review-input/1 and sRGB rendered frames")
    rows = [measure_view(view,path.parent) for view in data["views"]]
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("supply one or more views with unique IDs")
    present = {r["role"] for r in rows}
    missing = {role:data.get("missing",{}).get(role,"no capture supplied") for role in REQUIRED_VIEWS if role not in present}
    unmeasured = [role for role in REQUIRED_VIEWS if role in present and
                  not any(r["probes"] for r in rows if r["role"]==role)]
    return {"input_sha256":sha(path), "views":rows,"missing":missing,
            "captured_without_probe":unmeasured,"art_approval":"unassessed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(required=True,dest="mode")
    cmd.add_parser("verify-contract")
    measure = cmd.add_parser("measure")
    measure.add_argument("input",type=Path)
    measure.add_argument("--require-three-views",action="store_true",help="Exit 1 when a requested context lacks a capture.")
    args = parser.parse_args()
    try:
        result = verify_contract()
        if args.mode == "measure":
            result.update(audit(args.input))
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
        incomplete = result.get("missing") or result.get("captured_without_probe")
        return int(bool(incomplete) and args.require_three_views)
    except (OSError, KeyError, ValueError, TypeError, ImportError) as exc:
        parser.exit(2, f"Review input or local dependency error: {exc}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
