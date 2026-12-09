"""Check installed net paving footprints against fixed planting and finished rim outlines."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import unary_union


def polygon(row):
    geom = shape(row["geometry"])
    if geom.geom_type not in ("Polygon", "MultiPolygon") or geom.is_empty or not geom.is_valid:
        raise ValueError("Invalid finished footprint: " + row["id"])
    return geom


def keyed(rows):
    ids = [r["id"] for r in rows]
    if len(set(ids)) != len(ids) or not all(isinstance(k,str) and k for k in ids):
        raise ValueError("Duplicate or empty ID")
    return dict(zip(ids,rows))


def audit(spec):
    if spec["unit"] != "m" or not spec["exclusions"] or not spec["pieces"]:
        raise ValueError("Provide finished footprints, fixed exclusion outlines and metre coordinates")
    pieces = {k:polygon(v) for k,v in keyed(spec["pieces"]).items()}
    exclusions = keyed(spec["exclusions"])
    tol = spec.get("comparison_tolerance_mm", 0.001)
    if not math.isfinite(tol) or not 0 <= tol < 1:
        raise ValueError("Comparison tolerance must be finite and below one millimetre")
    report, bad = [], set()
    for key,row in exclusions.items():
        region = polygon(row)
        gap = row["required_gap_mm"]
        if not math.isfinite(gap) or gap < 0:
            raise ValueError("Invalid separation: " + key)
        touches, overlaps = [], []
        for name, piece in pieces.items():
            dist = piece.distance(region)*1000
            if dist > gap + tol:
                continue
            area = piece.intersection(region)
            occupied = area.area > 1e-12
            is_bad = occupied or dist + tol < gap
            if is_bad:
                bad.add(name)
            if occupied:
                overlaps.append(area)
            touches.append({"piece":name,"overlap_m2":area.area,"nearest_mm":dist,"conflict":is_bad})
        report.append({"id":key,"required_gap_mm":gap,"pairs":touches,
                       "net_occupied_union_m2":unary_union(overlaps).area})
    return {"unit":"m","checked_pieces":len(pieces),"conflict_ids":sorted(bad),
            "exclusions":report, "status":"needs_revision" if bad else "clear",
            "scope":"Supplied net footprints, minimum distance to fixed finished edges, no vertical or access proof."}


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout",type=Path)
    args = parser.parse_args(argv)
    try:
        raw = args.layout.read_bytes()
        result = audit(json.loads(raw.decode("utf-8-sig")))
        result["input_sha256"] = hashlib.sha256(raw).hexdigest()
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.exit(2, str(exc) + "\n")
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(bool(result["conflict_ids"]))
