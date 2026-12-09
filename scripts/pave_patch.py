"""Lay rectangular units on one metric polygon from an explicit port baseline."""
import argparse
import json
import math
from pathlib import Path

from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union


def components(shape):
    if shape.geom_type == "Polygon":
        return [shape] if shape.area > 1e-12 else []
    return [poly for part in getattr(shape, "geoms", ()) for poly in components(part)]


def xy_ring(ring):
    return [[round(x, 9), round(y, 9)] for x, y in list(ring.coords)[:-1]]


def lay(data):
    if data["units"] != "design_m":
        raise ValueError("Convert the source to design metres before laying the patch")
    domain = Polygon(data["outline"], data.get("holes", []))
    if not domain.is_valid or domain.area <= 0:
        raise ValueError("Invalid paving footprint")
    (x0, y0), (x1, y1) = data["port"]
    direction = math.hypot(x1 - x0, y1 - y0)
    if not math.isfinite(direction) or direction <= 1e-8:
        raise ValueError("The port needs two distinct points")
    c, s = (x1 - x0) / direction, (y1 - y0) / direction
    to_local = [c, s, -s, c, -c*x0-s*y0, s*x0-c*y0]
    to_world = [c, -s, s, c, x0, y0]
    # Treat the boundary amount as a minimum. When a factory edge also meets
    # the boundary, intersect once; never add its half joint a second time.
    width, depth = [v/1000 for v in data["module_mm"]]
    jx, jy = [v/1000 for v in data["joint_mm"]]
    ox, oy = [v/1000 for v in data["phase_mm"]]
    shift = data.get("row_shift_mm", 0)/1000
    setback = data.get("boundary_setback_mm", 0)/1000
    threshold = data.get("review_below_mm", 0)/1000
    if not all(map(math.isfinite,(width,depth,jx,jy,ox,oy,shift,setback,threshold))):
        raise ValueError("Expected finite dimensions")
    if not (0 <= jx < width and 0 <= jy < depth and setback >= 0 and threshold >= 0):
        raise ValueError("Invalid module, joint, or boundary dimensions")
    local = affinity.affine_transform(domain, to_local)
    paveable = local.buffer(-setback,join_style=2) if setback else local
    if paveable.is_empty:
        raise ValueError("No paving area after boundary offset")
    left, bottom, right, top = paveable.bounds
    tiles = []
    solids = []
    for row in range(math.floor((bottom-oy)/depth), math.ceil((top-oy)/depth)):
        y = oy + row*depth
        phase = ox + (row%2)*shift
        for col in range(math.floor((left-phase)/width), math.ceil((right-phase)/width)):
            x = phase + col*width
            full = box(x+jx/2,y+jy/2,x+width-jx/2,y+depth-jy/2)
            for part_num, poly in enumerate(components(full.intersection(paveable))):
                solids.append(poly)
                is_cut = full.area - poly.area > 1e-10
                envelope = list(poly.minimum_rotated_rectangle.exterior.coords)
                short = min(math.dist(a,b) for a,b in zip(envelope,envelope[1:]))
                world = affinity.affine_transform(poly,to_world)
                tiles.append({"id":f"{row}:{col}:{part_num}","row":row,"column":col,
                              "cut":is_cut,"net_area_m2":poly.area,
                              "min_caliper_mm":round(1000*short,4),
                              "review_narrow":bool(is_cut and short+1e-9 < threshold),
                              "uv_origin_m":[x0+c*x-s*y,y0+s*x+c*y],
                              "polygon":xy_ring(world.exterior),
                              "holes":[xy_ring(ring) for ring in world.interiors]})
    union = unary_union(solids)
    if union.is_empty:
        raise ValueError("The proposed offsets leave no finished tile")
    net_area = sum(p.area for p in solids)
    cuts = [t for t in tiles if t["cut"]]
    return {"schema":"pave-patch/1","units":"design_m","port":data["port"],
            "paving_axis":[c,s],"phase_mm":data["phase_mm"],"module_mm":data["module_mm"],
            "joint_mm":data["joint_mm"],"footprint_area_m2":domain.area,
            "net_solid_m2":net_area,"grout_and_boundary_space_m2":domain.area-union.area,
            "outside_m2":union.difference(local).area,"overlap_m2":max(0,net_area-union.area),
            "full_count":len(tiles)-len(cuts),"cut_count":len(cuts),
            "narrow_count":sum(t["review_narrow"] for t in cuts),
            "min_cut_caliper_mm":min((t["min_caliper_mm"] for t in cuts),default=None),
            "tiles":tiles}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    result = lay(json.loads(args.input.read_text(encoding="utf-8-sig")))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()
