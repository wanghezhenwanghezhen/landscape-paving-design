"""Check a pinned material catalogue or measured planar ground layers (metres)."""
import argparse
import hashlib
import json
import math
from collections import Counter
from itertools import combinations
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def catalogue(index, ids):
    pin = read(Path(__file__).resolve().parents[1] / "references/hardscape-provider.json")
    baseline = index.with_name("baseline.json")
    problems = []
    for file in (index, baseline):
        if hashlib.sha256(file.read_bytes()).hexdigest() != pin["sha256"].get(file.name):
            problems.append("digest:" + file.name)
    entries = read(index)["materials"]
    by_id = {m["id"]: m for m in entries}
    old = read(baseline)
    existing = [i for group in ("recipe_ids", "pbr_ids", "variant_ids") for i in old[group]]
    counts = Counter(m["group"] for m in entries)
    total = len(set(by_id) | set(existing))
    if counts != pin["groups"] or len(by_id) != len(entries) or total != pin["total"]:
        problems.append("catalogue-coverage")
    for item in ids:
        if item not in by_id and item not in existing:
            problems.append("unknown-id:" + item)
    return {"ok": not problems, "errors": problems, "commit": pin["commit"], "added": len(entries),
            "existing": len(existing), "unique_total": total, "groups": counts,
            "selected": [by_id.get(i, {"id": i, "baseline": True}) for i in ids if i in by_id or i in existing]}


def plan(data):
    from shapely.geometry import shape

    def face(raw):
        g = shape(raw)
        if g.geom_type not in ("Polygon", "MultiPolygon") or not g.is_valid or g.is_empty or g.area <= 0:
            raise ValueError("expected nonempty valid polygonal footprint")
        return g

    tol = 1e-8  # square metres; ignore floating point dust at matching edges
    errors, measures, occupied = [], {}, []
    if data.get("units") != "m" or not (data.get("water") or data.get("grass")):
        raise ValueError("metre-based water or grass layout required")
    clear = [(c["id"], face(c["geometry"])) for c in data.get("clear", [])]
    registered = [x["id"] for group in ("water", "grass", "clear") for x in data.get(group, [])]
    if len(set(registered)) != len(registered):
        errors.append("duplicate-id")
    for w in data.get("water", []):
        key = w["id"]
        bed, surface, bank = [face(w[k]) for k in ("bed", "surface", "bank")]
        lo, hi = w["bed_z_range_m"]
        level, top = w["surface_z_m"], w["bank_z_m"]
        if not all(math.isfinite(z) for z in (lo, hi, level, top)) or not lo <= hi < level <= top:
            errors.append(key + ":depth")
        wet_slopes = [face(raw) for raw in w.get("submerged_slopes", [])]
        submerged = bed
        for slope in wet_slopes:
            if submerged.intersection(slope).area > tol:
                errors.append(key + ":submerged-layers-overlap")
            submerged = submerged.union(slope)
        delta = submerged.symmetric_difference(surface).area
        intrude = bank.intersection(surface).area
        # Every exposed OUTER water edge meets a bank. Inner holes can have a separate island.
        parts = list(surface.geoms) if surface.geom_type == "MultiPolygon" else [surface]
        uncovered = sum(p.exterior.difference(bank.boundary.buffer(1e-6)).length for p in parts)
        if delta > tol:
            errors.append(key + ":bed-surface-footprint")
        if intrude > tol or uncovered > 1e-5:
            errors.append(key + ":bank-interface")
        measures[key] = {"surface_m2": surface.area, "bed_difference_m2": delta, "bank_intrusion_m2": intrude,
                         "unbanked_m": uncovered, "bed_min_depth_m": level-hi, "bed_max_depth_m": level-lo,
                         "submerged_slopes": len(wet_slopes)}
        occupied.append((key, bank.union(surface)))
    for g in data.get("grass", []):
        key = g["id"]
        area = face(g["geometry"])
        clumps = [face(x) for x in g["clump_footprints"]]
        outside = sum(c.difference(area).area for c in clumps)
        if outside > tol:
            errors.append(key + ":clump-outside")
        measures[key] = {"area_m2": area.area, "clumps": len(clumps), "escaped_m2": outside}
        occupied.append((key, area))
    for (a, x), (b, y) in combinations(occupied, 2):
        if x.intersection(y).area > tol:
            errors.append(a + ":overlaps:" + b)
    for key, x in occupied:
        for path, y in clear:
            if x.intersection(y).area > tol:
                errors.append(key + ":enters:" + path)
    return {"ok": not errors, "errors": errors, "measures": measures, "exclusions": [i for i, _ in clear]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    catalog = modes.add_parser("catalog")
    catalog.add_argument("file", type=Path)
    catalog.add_argument("ids", nargs="*")
    layout = modes.add_parser("plan")
    layout.add_argument("file", type=Path)
    args = cli.parse_args()
    try:
        result = catalogue(args.file, args.ids) if args.mode == "catalog" else plan(read(args.file))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        result = {"ok": False, "errors": [str(exc)]}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
