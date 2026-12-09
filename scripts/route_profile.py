"""Measure continuous support, height changes and sightlines along design routes.

All coordinates, widths, elevations and stations use the contract's named unit.
Shapely 2 is required for the optional route-profile workflow.
"""
import argparse
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

from shapely.geometry import LineString, Point, shape
from shapely.ops import unary_union


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Expected a finite number, got {value!r}")
    return value


def positive(value):
    if number(value) <= 0:
        raise ValueError("Expected a positive length")
    return value


def unique(rows):
    result = {}
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or not key or key in result:
            raise ValueError(f"Empty or duplicate ID {key!r}")
        result[key] = row
    return result


def polygons(rows):
    indexed = unique(rows)
    for key, raw in indexed.items():
        poly = shape(raw["geometry"])
        if poly.geom_type not in ("Polygon", "MultiPolygon") or not poly.is_valid or poly.is_empty:
            raise ValueError(f"Invalid footprint for {key}")
        indexed[key] = dict(raw, area=poly)
    return indexed


def zplane(row):
    if row.get("height_plane") is not None:
        a, b, c = row["height_plane"]
        return number(a), number(b), number(c)
    if row.get("z") is not None:
        return 0.0, 0.0, number(row["z"])
    return None


def height(plane, point):
    a, b, c = plane
    return a * point.x + b * point.y + c


def vertices(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "Polygon":
        yield from geometry.exterior.coords
        for hole in geometry.interiors:
            yield from hole.coords
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from vertices(part)
    else:
        yield from geometry.coords


def stations(segment, boundaries):
    positions = {0.0, segment.length}
    for poly in boundaries:
        for xy in vertices(poly.boundary.intersection(segment)):
            positions.add(segment.project(Point(xy)))
    return sorted(positions)


def trace_sections(line, faces, eps):
    """Cut each leg at every footprint boundary; include very short holes."""
    parts = []
    offset = 0.0
    for start, end in zip(line.coords, list(line.coords)[1:]):
        leg = LineString([start, end])
        cuts = stations(leg, [f["area"] for f in faces])
        for left, right in zip(cuts, cuts[1:]):
            if right - left <= eps:
                continue
            mid = leg.interpolate((left + right) / 2)
            owners = [f for f in faces if f["area"].covers(mid)]
            interval = {"s0": offset + left, "s1": offset + right,
                        "support_ids": [f["id"] for f in owners], "z0": None, "z1": None}
            if owners and all(f["plane"] is not None for f in owners):
                endpoints = [[height(f["plane"], leg.interpolate(x)) for f in owners] for x in (left, right)]
                if all(max(values) - min(values) <= eps for values in endpoints):
                    interval["z0"], interval["z1"] = [sum(values) / len(values) for values in endpoints]
            parts.append(interval)
        offset += leg.length
    return parts


def route_line(route):
    for pair in route["points"]:
        if len(pair) != 2:
            raise ValueError("Route points must be XY pairs")
        for value in pair:
            number(value)
    points = route["points"]
    if len(points) < 2 or any(math.dist(a,b) == 0 for a,b in zip(points, points[1:])):
        raise ValueError("A route needs distinct consecutive XY points")
    return LineString(points)


def inspect_route(route, surfaces, obstacles, eps, area_tol):
    line = route_line(route)
    width = positive(route["width"])
    band = line.buffer(width / 2, cap_style="flat", join_style="mitre")
    # A missing top or a top whose walking status is unknown cannot establish support.
    level = route.get("level")
    near = [row for row in surfaces.values() if row["area"].intersects(band) and
            (level is None or row.get("level") in (None,level))]
    faces = [row for row in near if row.get("walkable") is True]
    covered = unary_union([row["area"] for row in faces])
    absent = band.difference(covered)
    issues = []
    def flag(kind, status, **details):
        issues.append(dict(kind=kind, status=status, **details))
    if absent.area > area_tol:
        flag("unverified_support", "needs_evidence", area=absent.area, xy=list(absent.representative_point().coords[0]))
    # A lower non-walkable surface can share XY with an upper deck. Without a
    # selected level, differences in elevation alone do not establish a blockage.
    for excluded in (row for row in near if row.get("walkable") is False):
        region = band.intersection(excluded["area"])
        if region.area <= area_tol:
            continue
        same_height = []
        for face in faces:
            common = region.intersection(face["area"])
            if common.area <= area_tol:
                continue
            matching_level = excluded.get("level") is not None and excluded.get("level")==face.get("level")
            matching_planes = (excluded["plane"] is not None and face["plane"] is not None and
                all(abs(height(excluded["plane"],Point(xy))-height(face["plane"],Point(xy)))<=eps for xy in vertices(common)))
            if matching_level or matching_planes or excluded.get("walk_exclusion"):
                same_height.append(common)
        blocked = region.difference(covered).union(unary_union(same_height))
        if blocked.area > area_tol:
            flag("nonwalkable_surface","blocked",id=excluded["id"],area=blocked.area)
        if region.area-blocked.area > area_tol:
            flag("unresolved_level","needs_evidence",id=excluded["id"],area=region.area-blocked.area)
    for obj in obstacles.values():
        overlap = band.intersection(obj["area"]).area
        if (level is None or obj.get("level") in (None,level)) and obj.get("blocks_walk") is True and overlap > area_tol:
            flag("occupied_clear_width", "blocked", id=obj["id"], area=overlap)
    for face in faces:
        if face["plane"] is None and face["area"].intersection(band).area > eps ** 2:
            flag("unmeasured_height", "needs_evidence", id=face["id"])
    max_step = number(route.get("max_step", 0.0))
    if max_step < 0:
        raise ValueError("max_step must be nonnegative")
    for i, first in enumerate(faces):
        for second in faces[i+1:]:
            if first["plane"] is None or second["plane"] is None:
                continue
            common = first["area"].intersection(second["area"]).intersection(band)
            if common.is_empty or (common.area <= eps**2 and common.length <= eps):
                continue
            delta, where = max((abs(height(first["plane"], Point(xy)) - height(second["plane"], Point(xy))), xy)
                               for xy in vertices(common))
            if delta > max_step + eps:
                ambiguous = common.area > eps**2
                flag("overlapping_levels" if ambiguous else "step", "needs_evidence" if ambiguous else "blocked",
                     support_ids=[first["id"], second["id"]], delta_z=delta, xy=list(where))
    longitudinal, cross = [], []
    # Also evaluate slopes beneath the outer part of each leg, including off-axis surfaces.
    points=list(line.coords)
    leg_strips=[LineString([a,b]).buffer(width/2,cap_style="flat") for a,b in zip(points,points[1:])]
    corner_areas=[]
    for i in range(1,len(points)-1):
        turn=LineString(points[i-1:i+2]).buffer(width/2,cap_style="flat",join_style="mitre")
        corner_areas.append(turn.difference(leg_strips[i-1].union(leg_strips[i])))
    if line.is_ring:
        closing = LineString([points[-2], points[0], points[1]]).buffer(width/2, cap_style="flat", join_style="mitre")
        corner_areas.append(closing.difference(leg_strips[-1].union(leg_strips[0])))
    for i,(a,b) in enumerate(zip(points,points[1:])):
        dx,dy=b[0]-a[0],b[1]-a[1]
        leg=LineString([a,b]);length=leg.length
        strip=leg_strips[i]
        for idx in ((i-1) % len(leg_strips) if line.is_ring else i-1,i):
            if 0<=idx<len(corner_areas):
                strip=strip.union(corner_areas[idx])
        for face in faces:
            if face["plane"] and face["area"].intersection(strip).area > eps**2:
                px,py,_=face["plane"]
                longitudinal.append(abs(px*dx+py*dy)/length)
                cross.append(abs(-px*dy+py*dx)/length)
    grades={"max_abs_grade":max(longitudinal,default=None),"max_abs_cross_grade":max(cross,default=None)}
    for key,value in grades.items():
        if key in route:
            limit = number(route[key])
            if limit < 0:
                raise ValueError("Grade limit must be nonnegative")
            if value is not None and value > limit + eps:
                flag(key,"blocked",value=value,limit=limit)
    sections=trace_sections(line,faces,eps)
    # Keep both elevations bounding an undocumented seam, without inventing a ramp.
    for i,part in enumerate(sections):
        if part["z0"] is not None or i==0 or sections[i-1]["z1"] is None:
            continue
        following=next((p for p in sections[i+1:] if p["z0"] is not None),None)
        if following:
            flag("profile_gap","needs_evidence",start=part["s0"],end=following["s0"],
                 delta_z=following["z0"]-sections[i-1]["z1"])
    status = "blocked" if any(x["status"]=="blocked" for x in issues) else "needs_evidence" if issues else "supported"
    return {"id":route["id"],"length":line.length,"width":width,"corridor_area":band.area,
            "outside_verified_support_area":absent.area,"sections":sections,**grades,"issues":issues,"status":status}


def sightline(view, route, obstacles, eps):
    line=route_line(route)
    at=number(view["station"])
    if not (0 <= at <= line.length + eps):
        raise ValueError(f"Station outside {route['id']}")
    origin=line.interpolate(at)
    if not str(view.get("target_id") or "").strip():
        raise ValueError("A viewing station needs a target ID")
    result={"id":view["id"],"path_id":route["id"],"station":at,"target_id":view["target_id"],"eye_xy":list(origin.coords[0])}
    if "camera_eye_xy" in view:
        offset=origin.distance(Point(view["camera_eye_xy"]))
        result["camera_offset"]=offset
        if offset>view.get("eye_position_tolerance",eps):
            return dict(result,status="needs_evidence",reason="Camera eye is offset from route station")
    xyz=view.get("target")
    if view.get("eye_z") is None or xyz is None or len(xyz)!=3 or any(v is None for v in xyz):
        return dict(result,status="needs_evidence",reason="Missing target or eye elevation")
    x,y,z=map(number,xyz); eye=number(view["eye_z"])
    subject=obstacles.get(view["target_id"])
    if subject is not None:
        outside_xy=subject["area"].distance(Point(x,y))
        if (outside_xy>eps or (subject.get("base_z") is not None and z<subject["base_z"]-eps)
                or (subject.get("top_z") is not None and z>subject["top_z"]+eps)):
            return dict(result,status="needs_evidence",reason="Aim point outside target envelope",distance_xy=outside_xy)
    ray=LineString([origin,(x,y)])
    if ray.length <= eps:
        return dict(result,status="needs_evidence",reason="Viewing direction undefined in plan")
    blocked=[];unknown=[]
    for obj in obstacles.values():
        if obj["id"]==view["target_id"]:
            continue
        hit=ray.intersection(obj["area"])
        if hit.is_empty:
            continue
        if obj.get("base_z") is None or obj.get("top_z") is None:
            unknown.append(obj["id"]);continue
        # Separate parts preserve openings in concave shapes and courtyard holes.
        parts=list(hit.geoms) if hasattr(hit,"geoms") else [hit]
        for part in parts:
            zs=[eye+(z-eye)*ray.project(Point(xy))/ray.length for xy in vertices(part)]
            if zs and max(zs)>=obj["base_z"]-eps and min(zs)<=obj["top_z"]+eps:
                blocked.append(obj["id"]);break
    return dict(result,target=[x,y,z],eye_z=eye,intersected_envelopes=blocked,missing_heights=unknown,
                status="envelope_intersection" if blocked else "needs_evidence" if unknown else "clear_in_supplied_envelopes")


def bind_scene(contract, scene):
    """Resolve explicit references to the same geometry used by the drawing stages."""
    from copy import deepcopy
    from scene_forms import footprint
    data = deepcopy(contract)
    paths = unique(scene.get("paths", []))
    zones = unique(scene["zones"])
    objects = unique(scene["objects"])
    for route in data["routes"]:
        if "path_ref" in route:
            if "points" in route:
                raise ValueError("Choose a path_ref or explicit route points")
            route["points"] = paths[route["path_ref"]]["points"]
    for face in data.get("surfaces", []):
        if "zone_ref" in face:
            if any(key in face for key in ("geometry","z","height_plane")):
                raise ValueError("Referenced surface geometry and height come from the scene")
            zone = zones[face["zone_ref"]]
            face.update(geometry={"type":"Polygon","coordinates":[zone["polygon"],*zone.get("holes",[])]},
                        z=zone.get("z",0), material_ref=zone.get("finish"))
    for obj in data.get("obstacles", []):
        if "object_ref" in obj:
            source = objects[obj["object_ref"]]
            obj.update(geometry={"type":"Polygon","coordinates":[footprint(source)]},
                       base_z=source.get("z",0),top_z=source.get("z",0)+source["size"][2])
    for view in data.get("views", []):
        if view.get("camera_ref"):
            camera = scene["cameras"][view["camera_ref"]]
            target = objects.get(view["target_id"]) or zones.get(view["target_id"])
            if target is None:
                raise ValueError("Camera target ID is absent from the scene")
            view["eye_z"] = camera["eye"][2]
            # Render optical axis can point beyond the named subject. A sightline requires
            # its own declared aim point on the subject if different from the camera target.
            view.setdefault("target", camera["target"])
            view["camera_eye_xy"] = camera["eye"][:2]
    return data


def scene_schedule(scene, contract=None):
    """Expose drawable regions, actual common edges and choices under their design IDs."""
    contract = contract or {}
    classes = contract.get("finish_classes", {})
    if set(classes) - set(scene.get("finishes", {})):
        raise ValueError("Unknown material in finish_classes")
    actions = unique(contract.get("actions", []))
    route_ids = set(unique(contract.get("routes", [])))
    view_ids = set(unique(contract.get("views", [])))
    zone_ids = set(unique(scene["zones"]))
    object_ids = set(unique(scene["objects"]))
    for action in actions.values():
        if (not action.get("activity") or action["path_id"] not in route_ids
                or set(action.get("zone_ids", [])) - zone_ids
                or set(action.get("object_ids", [])) - object_ids
                or (action.get("view_id") and action["view_id"] not in view_ids)):
            raise ValueError("Unresolved scene action "+action["id"])
    zone_geometry = {}
    zones = []
    for zone in scene["zones"]:
        geo = shape({"type":"Polygon","coordinates":[zone["polygon"],*zone.get("holes",[])]})
        if geo.is_empty or not geo.is_valid:
            raise ValueError("Invalid scene zone "+zone["id"])
        zone_geometry[zone["id"]] = geo
        zones.append({"id":zone["id"],"role":zone["role"],"surface_class":zone.get("surface_class",classes.get(zone.get("finish"))),
                      "finish":zone.get("finish"),"z":zone.get("z",0),"area":geo.area})
    edges = []
    for i,a in enumerate(zones):
        for b in zones[i+1:]:
            boundary = zone_geometry[a["id"]].boundary.intersection(zone_geometry[b["id"]].boundary)
            if boundary.length > 0:
                edges.append({"zones":[a["id"],b["id"]],"length":boundary.length,
                              "height_delta":b["z"]-a["z"],"materials":[a["finish"],b["finish"]],
                              "traversability":"unclassified"})
    return {"actions":list(actions.values()),"zones":zones,"edges":edges,"placements":[
        {"id":o["id"],"kind":o["kind"],"selection":o.get("selection"),"xy":o["xy"],
         "z":o.get("z",0),"rotation":o.get("rotation",0)} for o in scene["objects"]]}


def check_required_loops(specs, routes, measured, obstacles, eps):
    """Certify one supplied closed course, its enclosed footprints and named connections."""
    results = []
    for key, spec in unique(specs).items():
        route_id = spec["route_id"]
        subjects = spec["enclose_ids"]
        if not subjects:
            raise ValueError("Identify the footprints that the circuit is meant to enclose")
        tests = []
        if route_id not in routes:
            results.append({"id": key, "status": "needs_evidence", "issues": ["missing_loop_route"]})
            continue
        line = route_line(routes[route_id])
        if not line.is_ring:
            results.append({"id": key, "status": "blocked", "issues": ["open_or_self_crossing"]})
            continue
        from shapely.geometry import Polygon
        inside = Polygon(line)
        outside = [name for name in subjects if not inside.covers(obstacles[name]["area"])]
        if outside:
            tests.append("wrong_enclosed_footprint")
        if measured[route_id]["status"] != "supported":
            tests.append("unclear_loop_width_or_support")
        failed_links = []
        anchors = spec.get("connector_targets", {})
        if set(anchors) - set(spec.get("connector_ids", [])):
            raise ValueError("Unlisted connector target")
        for name in spec.get("connector_ids", []):
            if name not in routes:
                failed_links.append(name)
                continue
            connector = routes[name]
            endpoints = list(route_line(connector).boundary.geoms)
            if name in anchors:
                anchor = Point(anchors[name])
                if len(endpoints) != 2 or not any(endpoints[i].distance(line) <= eps and
                            endpoints[1-i].distance(anchor) <= eps for i in (0, 1)):
                    failed_links.append(name)
                    continue
            if (measured[name]["status"] != "supported" or not endpoints
                    or connector.get("level") != routes[route_id].get("level")
                    or min(point.distance(line) for point in endpoints) > eps):
                failed_links.append(name)
        if failed_links:
            tests.append("unverified_connection")
        known_block = outside or measured[route_id]["status"] == "blocked"
        status = "blocked" if known_block else "needs_evidence" if tests else "supported"
        results.append({"id": key, "status": status, "issues": tests, "length": line.length,
                        "enclosed_area": inside.area, "outside_targets": outside, "failed_links": failed_links})
    return results


def check_tree_courts(specs, surfaces, obstacles, area_tol, eps):
    """Use the finished platform outline (including its holes) and the actual seat-use polygons."""
    results = []
    for key, spec in unique(specs).items():
        support_ids = spec["surface_ids"]
        uses = polygons(spec["use_areas"])
        rims = spec["rim_ids"]
        if not support_ids or not uses or not rims:
            raise ValueError("A tree court needs its platform, tree edges, and occupied seat and foot areas")
        faces = [surfaces[name] for name in support_ids]
        deck = unary_union([row["area"] for row in faces])
        rims_by_id = {name: obstacles[name]["area"] for name in rims}
        clear = deck.difference(unary_union(list(rims_by_id.values())))
        parts = [clear] if clear.geom_type == "Polygon" else list(getattr(clear, "geoms", ()))
        parts = [part for part in parts if part.geom_type == "Polygon" and part.area > area_tol]
        uses_union = unary_union([item["area"] for item in uses.values()])
        best = max(parts, key=lambda part: part.intersection(uses_union).area, default=None)
        edge_min = positive(spec["min_shared_edge"])
        uncovered = {name: row["area"].difference(best).area if best is not None else row["area"].area
                     for name, row in uses.items()}
        edges = {name: best.boundary.intersection(rim.boundary).length if best is not None else 0.
                 for name, rim in rims_by_id.items()}
        issues = []
        if any(value > area_tol for value in uncovered.values()):
            issues.append("disconnected_seat_or_foot_space")
        if any(value + eps < edge_min for value in edges.values()):
            issues.append("unresolved_tree_platform_edge")
        if deck.intersection(unary_union(list(rims_by_id.values()))).area > area_tol:
            issues.append("platform_over_root_reserve")
        incomplete = any(row.get("walkable") is not True or row["plane"] is None for row in faces)
        for i, first in enumerate(faces):
            for second in faces[i+1:]:
                seam = first["area"].intersection(second["area"])
                if seam.is_empty or not first["plane"] or not second["plane"]:
                    continue
                if any(abs(height(first["plane"], Point(xy)) - height(second["plane"], Point(xy))) > eps
                       for xy in vertices(seam)):
                    issues.append("uneven_platform_connection")
                    break
        if incomplete:
            issues.append("unverified_walking_surface")
        results.append({"id": key, "status": ("blocked" if any(i != "unverified_walking_surface" for i in issues)
                                              else "needs_evidence" if issues else "supported"),
                        "issues": issues, "outside_same_component": uncovered, "rim_shared_lengths": edges})
    return results


def reserve_space(spec, routes, surfaces, obstacles, area_tol):
    """Reserve full walking corridors before placing new furniture or choosing finishes."""
    from shapely.geometry import mapping
    if not spec["domain_ids"] or not spec["route_ids"]:
        raise ValueError("Provide a design domain and the protected routes")
    domain = unary_union([surfaces[key]["area"] for key in spec["domain_ids"]])
    bands = {key:route_line(routes[key]).buffer(positive(routes[key]["width"])/2,
                 cap_style="flat", join_style="mitre") for key in spec["route_ids"]}
    reservations = unary_union(list(bands.values()))
    fixed = {key:obstacles[key]["area"] for key in dict.fromkeys(spec["exclude_ids"])}
    occupied = unary_union(list(fixed.values()))
    reserved = domain.intersection(reservations)
    free = domain.difference(reserved.union(occupied))
    outside = reservations.difference(domain).area
    clashes = {key:area.intersection(reserved).area for key, area in fixed.items()}
    clashes = {key:area for key, area in clashes.items() if area > area_tol}
    def feature(role, geom):
        return {"type":"Feature","properties":{"role":role,"area":geom.area},"geometry":mapping(geom)}
    layers = {"type":"FeatureCollection", "features":[feature("design_domain",domain),
              feature("protected_walk",reserved),feature("existing_and_queue",occupied.intersection(domain)),
              feature("remaining_for_layout",free)]}
    return {"layers":layers, "unit":spec.get("unit"), "outside_domain_area":outside,
            "clearance_conflicts":clashes,"remaining_area":free.area,
            "status":"needs_revision" if clashes or outside > area_tol else "reserved"}


def evaluate(data):
    if not data.get("unit") or not data.get("routes"):
        raise ValueError("A unit and at least one route are required")
    eps=positive(data.get("geometry_epsilon",1e-7))
    surfaces=polygons(data.get("surfaces",[]));obstacles=polygons(data.get("obstacles",[]))
    for face in surfaces.values():
        face["plane"]=zplane(face)
    for obj in obstacles.values():
        if obj.get("base_z") is not None and obj.get("top_z") is not None and number(obj["base_z"])>number(obj["top_z"]):
            raise ValueError("Obstacle top below base")
    routes=unique(data["routes"]); views=unique(data.get("views",[]))
    area_tol=number(data.get("area_tolerance",eps**2))
    if area_tol < 0:
        raise ValueError("area_tolerance must be nonnegative")
    measured=[inspect_route(route,surfaces,obstacles,eps,area_tol) for route in routes.values()]
    visibility=[sightline(view,routes[view["path_id"]],obstacles,eps) for view in views.values()]
    composition = {}
    if data.get("space_plan"):
        composition["space_plan"] = reserve_space(dict(data["space_plan"], unit=data["unit"]), routes, surfaces, obstacles, area_tol)
    if data.get("required_loops"):
        composition["required_loops"] = check_required_loops(data["required_loops"], routes, unique(measured), obstacles, eps)
    if data.get("tree_courts"):
        composition["tree_courts"] = check_tree_courts(data["tree_courts"], surfaces, obstacles, area_tol, eps)
    return {**composition, "site":data.get("site"),"unit":data["unit"],"routes":measured,"views":visibility,
            "scope":"Declared walking surfaces, full-width planar corridors, face heights and supplied obstacle envelopes.",
            "source":data.get("source"),"input_sha256":hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()}

def profile_svg(report):
    """Draw the real route stations and elevations, with individually scaled axes."""
    from xml.sax.saxutils import escape
    width=1060
    height=94+190*len(report["routes"])
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<style>text{font-family:"Microsoft YaHei",sans-serif;fill:#203e37} .small{font-size:14px}</style>',
           f'<rect width="{width}" height="{height}" fill="#f8f6ed"/>',
           '<text x="36" y="40" font-size="25" font-weight="bold">沿路纵剖 · 已登记可走顶面</text>',
           f'<text x="36" y="67" class="small">横轴为累计路程，纵轴为标高（{escape(report["unit"])}）。两轴独立缩放。断线表示高度或承托待核。</text>']
    for index,route in enumerate(report["routes"]):
        y=94+index*190
        sections=route["sections"]
        zs=[p[k] for p in sections for k in ("z0","z1") if p[k] is not None]
        low=min(zs,default=0);high=max(zs,default=0)
        span=high-low
        def sx(distance):
            return 100+distance/route["length"]*900
        def sy(z):
            return y+92 if span<=1e-9 else y+137-(z-low)/span*84
        label=escape(route["id"])
        parts.append(f'<text x="36" y="{y+20}" font-size="20" font-weight="bold">{label}</text>')
        parts.append(f'<path d="M100 {y+40}V{y+146}H1000" fill="none" stroke="#a8b5aa"/>')
        for part in sections:
            x1,x2=sx(part["s0"]),sx(part["s1"])
            if part["z0"] is None:
                parts.append(f'<rect x="{x1:.3f}" y="{y+44}" width="{max(0.2,x2-x1):.3f}" height="98" fill="#d49d7650"/>')
            else:
                parts.append(f'<path d="M{x1:.3f} {sy(part["z0"]):.3f} L{x2:.3f} {sy(part["z1"]):.3f}" stroke="#216a57" stroke-width="4" fill="none"/>')
        for z in sorted(set(zs and (low,high) or [])):
            parts.append(f'<text x="88" y="{sy(z)+5:.2f}" text-anchor="end" class="small">{z:.4g}</text>')
        for dist in (0,route["length"]/2,route["length"]):
            parts.append(f'<text x="{sx(dist)}" y="{y+166}" text-anchor="middle" class="small">{dist:.3g}</text>')
        for v in (v for v in report["views"] if v["path_id"]==route["id"]):
            x=sx(v["station"])
            parts.append(f'<path d="M{x:.3f} {y+43}v94" stroke="#98612d" stroke-dasharray="3 4"/>')
            parts.append(f'<text x="{x:.3f}" y="{y+38}" text-anchor="middle" class="small">{escape(v["id"])}</text>')
    parts.append('</svg>')
    return "\n".join(parts)


def save_report(directory, report):
    directory.mkdir(parents=True,exist_ok=True)
    files = [("profile.json",json.dumps(report,ensure_ascii=False,indent=2)), ("profile.svg",profile_svg(report))]
    if "space_plan" in report:
        files.append(("space-plan.geojson", json.dumps(report["space_plan"]["layers"],ensure_ascii=False)))
    for name,content in files:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",dir=directory,delete=False) as stream:
            stream.write(content)
            tmp=Path(stream.name)
        os.replace(tmp,directory/name)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    data=json.loads(args.contract.read_text(encoding="utf-8-sig"))
    report=evaluate(data)
    save_report(args.out,report)
    result = {r["id"]: r["status"] for r in report["routes"]}
    for group in ("required_loops", "tree_courts"):
        if group in report:
            result[group] = {r["id"]: r["status"] for r in report[group]}
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    main()
