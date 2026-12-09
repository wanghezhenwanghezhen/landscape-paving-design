"""Intersect every final net paver with planted or otherwise excluded site areas."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from shapely.geometry import mapping, shape
from shapely.ops import unary_union
from paving_clearance import audit


def clearance_input(layout, contract):
    if layout.get("schema")!="pave-patch/1" or contract.get("schema")!="paving-exclusions/1":
        raise ValueError("Expected pave-patch/1 and paving-exclusions/1")
    if any(data.get("units")!="design_m" for data in (layout,contract)):
        raise ValueError("Both inputs must use the same XY frame in design metres")
    regions=contract["exclusions"]
    if not regions:
        raise ValueError("Supply at least one exclusion polygon")
    # Use the same checker as the full drawing entry. Add one union region
    # for a deduplicated total when adjacent exclusion boundaries overlap.
    aggregate="__all_exclusions__"
    if any(r["id"]==aggregate for r in regions):
        raise ValueError("Reserved aggregate ID in exclusion list")
    union=unary_union([shape(r["geometry"]) for r in regions])
    pieces=[{"id":tile["id"],"geometry":{"type":"Polygon","coordinates":[tile["polygon"],*tile.get("holes",[])]}}
            for tile in layout["tiles"]]
    return {"unit":"m","pieces":pieces,"comparison_tolerance_mm":contract.get("comparison_tolerance_mm",.001),
            "exclusions":[*regions,{"id":aggregate,"required_gap_mm":0,"geometry":mapping(union)}]}


def overlap_report(layout, contract):
    spec=clearance_input(layout,contract)
    result=audit(spec)
    total=result["exclusions"].pop()["net_occupied_union_m2"]
    return {"status":"blocked" if result["conflict_ids"] else "clear","unique_overlap_m2":total,
            "affected_tiles":result["conflict_ids"],"tile_count":result["checked_pieces"],
            "by_exclusion":result["exclusions"],"comparison_tolerance_mm":spec["comparison_tolerance_mm"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("net_layout",type=Path)
    p.add_argument("exclusions",type=Path)
    p.add_argument("--write-contract",type=Path,help="Save the exact input consumed by the main paving-clearance command")
    a=p.parse_args()
    try:
        net=a.net_layout.read_bytes()
        exclusions=a.exclusions.read_bytes()
        layout=json.loads(net.decode("utf-8-sig"))
        contract=json.loads(exclusions.decode("utf-8-sig"))
        result=overlap_report(layout,contract)
        if a.write_contract:
            a.write_contract.write_text(json.dumps(clearance_input(layout,contract),ensure_ascii=False,indent=2)+"\n","utf8")
        result.update(net_sha256=hashlib.sha256(net).hexdigest(),exclusions_sha256=hashlib.sha256(exclusions).hexdigest())
    except (KeyError,ValueError,OSError) as e:
        p.exit(2,f"Invalid inputs: {e}\n")
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(result["status"]=="blocked")


if __name__=="__main__":
    sys.exit(main())
