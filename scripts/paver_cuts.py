"""Compare set-out phases and grade rectangular whole/half units in their own axes."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep


def polygons(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry] if geometry.area > 0 else []
    return [poly for part in getattr(geometry, "geoms", ()) for poly in polygons(part)]


def classify_rect(piece, pitch, joint, tol, half_axis):
    """Dimensions in the same unit. A standard half retains the whole transverse pitch."""
    if piece.is_empty or piece.geom_type != "Polygon" or not piece.is_valid or piece.interiors:
        return "exception"
    x0, y0, x1, y1 = piece.bounds
    dims = (x1 - x0, y1 - y0)
    envelope = box(x0, y0, x1, y1)
    # A triangle, notched corner or chamfer is not a catalogued rectangular half.
    if piece.boundary.hausdorff_distance(envelope.boundary) > tol or not piece.buffer(tol).covers(envelope):
        return "exception"
    net = tuple(p - j for p, j in zip(pitch, joint))
    def matches(target):
        return all(abs(a - b) <= tol for a, b in zip(dims, target))
    if matches(net):
        return "full"
    if half_axis == "long":
        axes = (0, 1) if abs(pitch[0] - pitch[1]) <= tol else (int(pitch[1] > pitch[0]),)
    else:
        axes = {"x": (0,), "y": (1,), "either": (0, 1)}[half_axis]
    for axis in axes:
        half = list(net)
        half[axis] = pitch[axis] / 2 - joint[axis]
        if half[axis] > 0 and matches(half):
            return "half"
    return "exception"


def measure(field, width, dx, dy, threshold):
    translated = affinity.translate(field, xoff=-dx, yoff=-dy)
    prepared = prep(translated)
    x0, y0, x1, y1 = translated.bounds
    pieces, full, halves = [], 0, 0
    nominal = 2 * width * width
    for j in range(math.floor(y0 / width) - 2, math.ceil(y1 / width) + 1):
        for i in range(math.floor(x0 / width) - 2, math.ceil(x1 / width) + 1):
            phase = (i + j) % 4
            if phase not in (0, 2):
                continue
            l, h = (2, 1) if phase == 0 else (1, 2)
            tile = box(i * width, j * width, (i + l) * width, (j + h) * width)
            if not prepared.intersects(tile):
                continue
            if prepared.covers(tile):
                full += 1
                continue
            for fragment in polygons(translated.intersection(tile)):
                fraction = fragment.area / nominal
                if fraction <= 1e-7:
                    continue
                kind = classify_rect(fragment, (l * width, h * width), (0, 0), width * 1e-7, "long")
                if kind == "full":
                    full += 1
                else:
                    pieces.append(fraction)
                    halves += int(kind == "half")
    represented = (full + sum(pieces)) * nominal
    if abs(represented - field.area) > max(field.area * 1e-6, 1e-7):
        raise ValueError("Tile partition does not cover this field")
    return {"full_tiles": full, "cut_pieces": len(pieces), "standard_half": halves,
            "other_cuts": len(pieces) - halves, "small_cut_pieces": sum(v < threshold for v in pieces),
            "field_area": round(field.area, 6), "small_piece_area_fraction": threshold}


def compare(s, finish, threshold=.18, subdivisions=2):
    m = s["finishes"][finish]
    l, w = m["module"]
    ox, oy = m.get("origin", [0, 0])
    a = m.get("angle", 0)
    if m["pattern"] != "herringbone" or w <= 0 or not math.isclose(l, 2 * w):
        raise ValueError("Expected a two-to-one herringbone module")
    if not 0 < threshold < 1 or not 1 <= subdivisions <= 8:
        raise ValueError("Choose a fraction in (0,1) and a grid density in [1,8]")
    parts = [Polygon(z["polygon"], z.get("holes", [])) for z in s["zones"] if z["finish"] == finish]
    if not parts:
        raise ValueError("No assigned field for " + finish)
    field = affinity.rotate(affinity.translate(unary_union(parts), xoff=-ox, yoff=-oy), -a, origin=(0, 0))
    trials = []
    cs, sn = math.cos(math.radians(a)), math.sin(math.radians(a))
    for ix in range(subdivisions):
        for iy in range(4 * subdivisions):
            dx, dy = w * ix / subdivisions, w * iy / subdivisions
            result = measure(field, w, dx, dy, threshold)
            result["origin"] = [round(ox + dx * cs - dy * sn, 9), round(oy + dx * sn + dy * cs, 9)]
            trials.append(result)
    best = min(trials, key=lambda r: (r["other_cuts"], r["small_cut_pieces"], r["cut_pieces"]))
    return {"finish": finish, "initial": trials[0], "recommended": best, "evaluated": len(trials),
            "limitations": "nominal herringbone geometry; excludes joints, kerf, motif and offcut reuse"}


def audit_net(data, tolerance_mm, half_axis):
    if data.get("schema") != "pave-patch/1" or data.get("units") != "design_m":
        raise ValueError("Expected a pave-patch/1 net layout in design metres")
    pitch, joint = data["module_mm"], data["joint_mm"]
    if (len(pitch) != 2 or len(joint) != 2 or not all(map(math.isfinite, (*pitch, *joint)))
            or any(not 0 <= j < p for p, j in zip(pitch, joint))
            or not 0 < tolerance_mm < min(p - j for p, j in zip(pitch, joint)) / 4):
        raise ValueError("Invalid module, joint or dimensional comparison tolerance")
    c, s = data["paving_axis"]
    if not math.isclose(math.hypot(c, s), 1, abs_tol=1e-7):
        raise ValueError("Paving axis must be a unit vector")
    counts = {"full": 0, "half": 0, "exception": 0}
    tiles = {}
    for tile in data["tiles"]:
        key = tile["id"]
        if key in tiles:
            raise ValueError("Duplicate tile ID: " + key)
        piece = Polygon(tile["polygon"], tile.get("holes", []))
        local = affinity.affine_transform(piece, [1000*c, 1000*s, -1000*s, 1000*c, 0, 0])
        kind = classify_rect(local, pitch, joint, tolerance_mm, half_axis)
        tiles[key] = kind
        counts[kind] += 1
    if not tiles:
        raise ValueError("Empty net layout")
    return {"module_mm": pitch, "joint_mm": joint, "half_axis": half_axis,
            "dimension_tolerance_mm": tolerance_mm, "counts": counts, "tiles": tiles,
            "scope": "Net outline only. Verify motif, orientation and boundary ownership separately."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, nargs="?")
    parser.add_argument("finish", nargs="?")
    parser.add_argument("--net-layout", type=Path)
    parser.add_argument("--tolerance-mm", type=float, default=0.1)
    parser.add_argument("--half-axis", choices=("long", "x", "y", "either"), default="long")
    parser.add_argument("--small-fraction", type=float, default=.18)
    parser.add_argument("--subdivisions", type=int, default=2)
    args = parser.parse_args()
    if args.net_layout and args.site is None and args.finish is None:
        raw = args.net_layout.read_bytes()
        result = audit_net(json.loads(raw.decode("utf-8-sig")), args.tolerance_mm, args.half_axis)
        result["input_sha256"] = hashlib.sha256(raw).hexdigest()
    elif args.site and args.finish and not args.net_layout:
        result = compare(json.loads(args.site.read_text(encoding="utf-8-sig")), args.finish,
                         args.small_fraction, args.subdivisions)
    else:
        parser.error("Provide SITE FINISH or --net-layout PATH")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
