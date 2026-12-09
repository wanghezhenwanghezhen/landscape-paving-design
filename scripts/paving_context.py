"""Check measured map scale and authored paving roles alongside the drawing delivery."""
import math


def finite(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Expected a finite measured number")
    return value


def span(pair):
    bottom, top = map(finite, pair)
    if top <= bottom:
        raise ValueError("Expected an increasing measured extent")
    return top - bottom


def review(data):
    findings, result = [], {}
    if "scale" in data:
        scale = data["scale"]
        factor = finite(scale["m_per_unit"])
        grid = finite(scale["fine_grid_side_units"]) * factor
        if factor <= 0 or grid <= 0 or finite(scale["expected_side_m"]) <= 0:
            raise ValueError("Map dimensions must be positive")
        if not math.isclose(grid, scale["expected_side_m"], rel_tol=1e-6):
            findings.append("fine_grid_conversion")
        if not scale.get("source"):
            findings.append("missing_transform_source")
        persons = {k: span(v)*factor for k, v in scale.get("people_z", {}).items()}
        if not persons:
            findings.append("missing_foot_and_head")
        portals = {}
        for key, entry in scale.get("portals", {}).items():
            if key in portals or entry["person_id"] not in persons:
                raise ValueError("Unresolved portal reference " + key)
            height = span(entry["clear_z"]) * factor
            person = persons[entry["person_id"]]
            portals[key] = {"height_m": height, "person_m": person, "spare_m": height-person,
                            "evidence_kind": entry["kind"]}
            if person >= height:
                findings.append(key + "/headroom_below_person")
            if entry["kind"] != "clear_opening" or not entry.get("source"):
                findings.append(key + "/opening_unverified")
        if not portals:
            findings.append("missing_comparable_portal")
        result["scale"] = {"fine_grid_side_m": grid, "cell_area_m2": grid**2, "people_m": persons,
                           "portals": portals}
    if "finishes" in data:
        finishes = data["finishes"]
        pairs = {}
        for pair in finishes.get("neighbors", []):
            key = pair["id"]
            if key in pairs:
                raise ValueError("Duplicate neighborhood pair " + key)
            if not pair.get("same_light_source"):
                findings.append(key + "/missing_comparable_base_or_light")
                pairs[key] = {"difference_Lstar": None}
                continue
            a, b = map(finite, pair["Lstar"])
            limit = finite(pair["project_delta_L_limit"])
            if not (0 <= a <= 100 and 0 <= b <= 100 and limit >= 0):
                raise ValueError("Invalid L* sample or local review threshold")
            delta = abs(a - b)
            pairs[key] = {"difference_Lstar": delta, "project_limit": limit}
            if delta > limit and not pair.get("functional_exception"):
                findings.append(key + "/base_finish_contrast")
        result["neighbor_pairs"] = pairs
        if not pairs:
            findings.append("missing_neighbor_comparison")
        for mark in finishes.get("marks", []):
            key = mark["id"]
            if not all(mark.get(field) for field in ("object_source", "function", "anchor_ids")):
                findings.append(key + "/unresolved_mark")
            if mark["role"] == "accent" and not mark.get("equivalent_nodes") and not mark.get("unique_event"):
                findings.append(key + "/isolated_accent")
    if not result:
        raise ValueError("A paving context needs scale or finishes")
    return dict(result, findings=findings, scope="Supplied measurements and authored roles; verify the source frame and geometry.")
