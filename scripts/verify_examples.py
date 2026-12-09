"""Replay the public geometry example and mutate one input at a time."""
from copy import deepcopy
import json
from pathlib import Path
from shapely.geometry import Polygon, shape
from check_exclusions import overlap_report

from pave_patch import lay
from paver_cuts import audit_net, classify_rect
from paving_context import review
from motif_edges import compare as compare_motifs
from route_profile import evaluate

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def read(name):
    return json.loads((EXAMPLES / name).read_text("utf8"))


def check(label, condition):
    if not condition:
        raise ValueError(label)
    print(f"ok  {label}")


def main():
    scene = read("court.json")
    route = read("route.json")
    surfaces = {row["id"]:shape(row["geometry"]) for row in route["surfaces"]}
    check("walk contract and drawings use the same zone footprints",
          set(surfaces) == {z["id"] for z in scene["zones"]} and
          all(Polygon(z["polygon"],z.get("holes",[])).equals(surfaces[z["id"]]) for z in scene["zones"]))
    original = evaluate(route)
    reserved = original["space_plan"]
    areas={f["properties"]["role"]:shape(f["geometry"]) for f in reserved["layers"]["features"]}
    check("reserve walkways and fixed footprints before measuring the remaining site",
          reserved["status"]=="reserved" and
          abs(areas["design_domain"].area-96)<1e-8 and
          areas["remaining_for_layout"].intersection(areas["protected_walk"]).area<1e-8)
    check("one closed circuit and three linked approaches have full-width support",
          len(original["routes"])==4 and all(row["status"]=="supported" for row in original["routes"]) and
          original["required_loops"][0]["status"]=="supported")
    check("two seats and both foot areas share one platform with the root edge",
          original["tree_courts"][0]["status"]=="supported" and
          abs(original["tree_courts"][0]["rim_shared_lengths"]["root"]-8)<1e-8)
    opened = deepcopy(route)
    opened["routes"][0]["points"].pop()
    check("removing the last leg opens the required loop",
          evaluate(opened)["required_loops"][0]["status"]=="blocked")
    wrong_gate = deepcopy(route)
    wrong_gate["required_loops"][0]["connector_targets"]["west"] = [0,3]
    check("an approach ending at the wrong gate fails its connection",
          "unverified_connection" in evaluate(wrong_gate)["required_loops"][0]["issues"])
    wrong_site = deepcopy(route)
    wrong_site["obstacles"].append({"id":"remote-building","geometry":{"type":"Polygon","coordinates":[
        [[11,7],[11.7,7],[11.7,7.7],[11,7.7],[11,7]]]},"blocks_walk":True,"base_z":0,"top_z":3.2})
    wrong_site["required_loops"][0]["enclose_ids"].append("remote-building")
    check("a tree circuit does not certify a separately required building circuit",
          "wrong_enclosed_footprint" in evaluate(wrong_site)["required_loops"][0]["issues"])
    peak = deepcopy(route)
    peak["obstacles"].append({"id":"standing-queue","geometry":{"type":"Polygon","coordinates":[
        [[.35,3.6],[1.2,3.6],[1.2,4.2],[.35,4.2],[.35,3.6]]]},"blocks_walk":True,"base_z":0,"top_z":1.75})
    peak["space_plan"]["exclude_ids"].append("standing-queue")
    peak_result=evaluate(peak)
    check("peak queuing blocks the west gate even while the circuit stays walkable",
          next(r for r in peak_result["routes"] if r["id"]=="west")["status"]=="blocked" and
          next(r for r in peak_result["routes"] if r["id"]=="loop")["status"]=="supported" and
          "unverified_connection" in peak_result["required_loops"][0]["issues"] and
          peak_result["space_plan"]["clearance_conflicts"]["standing-queue"]>0)
    narrow = deepcopy(route)
    narrow["routes"][0]["width"] = 1.4
    check("a wider requested route overflows the paved corridor",
          evaluate(narrow)["routes"][0]["outside_verified_support_area"]>0.01)
    detached = deepcopy(route)
    foot = detached["tree_courts"][0]["use_areas"][1]
    ring = foot["geometry"]["coordinates"][0]
    foot["geometry"]["coordinates"][0] = [[x-1,y] for x,y in ring]
    check("foot space outside the platform is reported",
          "disconnected_seat_or_foot_space" in evaluate(detached)["tree_courts"][0]["issues"])
    layout = lay(read("patch.json"))
    exclusions = read("exclusions.json")
    check("a planted bed touching the field boundary has no net-tile overlap",
          overlap_report(layout,exclusions)["status"]=="clear")
    intruding=deepcopy(exclusions)
    ring=[[.49,.11],[.67,.11],[.67,.18],[.49,.18],[.49,.11]]
    intruding["exclusions"].append({"id":"planting-in-field","required_gap_mm":0,"geometry":{"type":"Polygon","coordinates":[ring]}})
    conflict=overlap_report(layout,intruding)
    check("a small planted reserve crossing a joint flags the two actual tile IDs",
          conflict["status"]=="blocked" and set(conflict["affected_tiles"])=={"0:0:0","0:1:0"} and
          abs(conflict["unique_overlap_m2"]-(.18-.004)*.07)<1e-9)
    corrected=read("patch.json")
    corrected["holes"]=[ring[:-1]]
    fixed=overlap_report(lay(corrected),intruding)
    check("cutting the actual reserve from the field returns net-tile overlap to zero",
          fixed["status"]=="clear" and fixed["unique_overlap_m2"]==0)
    wider_gap=deepcopy(exclusions)
    wider_gap["exclusions"][0]["required_gap_mm"]=3
    gap=overlap_report(layout,wider_gap)
    check("missing a required edge gap fails even with zero overlap",
          gap["status"]=="blocked" and gap["unique_overlap_m2"]==0)
    result = audit_net(layout,.1,"long")
    check("the metric patch has 22 whole tiles and four standard halves",
          result["counts"]=={"full":22,"half":4,"exception":0} and layout["overlap_m2"]<1e-8 and layout["outside_m2"]<1e-8)
    triangle = Polygon([(0,0),(596,0),(0,296)])
    check("a triangular piece with half the full area is an exceptional cut",
          classify_rect(triangle,[600,300],[4,4],.1,"long")=="exception")
    def short_half(width):
        return Polygon([(0,0),(596,0),(596,width),(0,width)])
    check("a short-axis catalog half is 146 mm net; a 148 mm cut keeps its exception",
          classify_rect(short_half(146),[600,300],[4,4],.1,"y")=="half" and
          classify_rect(short_half(148),[600,300],[4,4],.1,"y")=="exception")
    motif = read("motif-layout.json")
    check("the four correctly rotated corners have identical shared edge colors",
          compare_motifs(motif,EXAMPLES)["failed"]==0)
    altered = deepcopy(motif)
    altered["tiles"][1]["ccw_deg"]=0
    check("turning one corner the wrong way breaks its motif ports",
          compare_motifs(altered,EXAMPLES)["failed"]>0)
    context = scene["paving_context"]
    groups = {}
    for line in (EXAMPLES/"scale-fixture.obj").read_text("ascii").splitlines():
        if line.startswith("o "):
            group = groups.setdefault(line[2:],[])
        if line.startswith("v "):
            group.append(tuple(float(v) for v in line.split()[1:]))
    person_z=[v[2] for k,vertices in groups.items() if k.startswith("adult-") for v in vertices]
    ground=max(v[2] for v in groups["ground"])
    lintel=min(v[2] for v in groups["lintel"])
    pitch=groups["grid-one"][0][0]-groups["grid-zero"][0][0]
    check("measure shoe/head, ground/lintel and one grid pitch from the OBJ vertices",
          [min(person_z),max(person_z)]==context["scale"]["people_z"]["adult"] and
          [ground,lintel]==context["scale"]["portals"]["west"]["clear_z"] and
          pitch==context["scale"]["fine_grid_side_units"])
    check("declared scale and neighboring finishes match the example brief",review(context)["findings"]==[])
    changed = deepcopy(context)
    changed["scale"]["m_per_unit"]=2
    check("changing the map conversion invalidates the fine-grid check","fine_grid_conversion" in review(changed)["findings"])
    changed = deepcopy(context)
    changed["scale"]["portals"]["west"]["clear_z"]=[0,1.68]
    check("comparing head to lintel catches insufficient modeled height",
          "west/headroom_below_person" in review(changed)["findings"])
    changed = deepcopy(context)
    changed["finishes"]["neighbors"][0]["Lstar"]=[62,83]
    check("increasing the neighboring field contrast exceeds this project's limit",
          "west-east/base_finish_contrast" in review(changed)["findings"])
    changed = deepcopy(context)
    changed["finishes"]["marks"][0]["equivalent_nodes"]=[]
    check("an unpaired accent without a unique function requires review",
          "threshold/isolated_accent" in review(changed)["findings"])


if __name__=="__main__":
    main()
