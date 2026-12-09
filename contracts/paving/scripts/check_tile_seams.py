"""Measure finished edge setbacks and affine motif UV continuity on named tile joints."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("expected a finite number")
    return value


def point(values):
    x, y = values
    return number(x), number(y)


def difference(a, b):
    return a[0] - b[0], a[1] - b[1]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def edge_offset_mm(edge, station, tangent, normal):
    start, end = map(point, edge)
    direction = difference(end, start)
    projected = dot(direction, tangent)
    if abs(projected) < 1e-12:
        raise ValueError("net edge does not cross the probe transversely")
    t = dot(difference(station, start), tangent) / projected
    if not -1e-10 <= t <= 1.0 + 1e-10:
        raise ValueError("probe misses named net edge")
    intersection = (start[0] + t * direction[0], start[1] + t * direction[1])
    return 1000 * dot(difference(intersection, station), normal)


def uv_rows(values):
    if len(values) != 2 or any(len(row) != 3 for row in values):
        raise ValueError("motif transform must contain two affine rows of length three")
    return [[number(value) for value in row] for row in values]


def motif_result(spec, start, end):
    mode = spec["mode"]
    if mode == "designed-transition":
        if not spec.get("reason"):
            raise ValueError("describe the intended pattern transition")
        return {"mode": mode, "reason": spec["reason"]}
    if mode != "continuous" or not spec.get("common_pattern"):
        raise ValueError("continuous motifs require a common pattern coordinate system")
    phase_tol = number(spec["phase_tol_cycles"])
    basis_tol = number(spec["basis_tol_cycles_per_m"])
    if not 0 <= phase_tol < 0.5 or basis_tol < 0:
        raise ValueError("invalid motif tolerance")
    a, b = uv_rows(spec["a_world_to_uv"]), uv_rows(spec["b_world_to_uv"])
    phase_error = basis_error = 0.0
    for row_a, row_b in zip(a, b):
        du, dv, offset = (x - y for x, y in zip(row_a, row_b))
        at_start = du * start[0] + dv * start[1] + offset
        at_end = du * end[0] + dv * end[1] + offset
        integer_shift = round(at_start)
        phase_error = max(phase_error, abs(at_start - integer_shift), abs(at_end - integer_shift))
        basis_error = max(basis_error, math.hypot(du, dv))
    return {"mode": mode, "max_phase_error_cycles": phase_error,
            "max_basis_error_cycles_per_m": basis_error,
            "pass": phase_error <= phase_tol and basis_error <= basis_tol}


def measure(joint):
    start, end = map(point, joint["design_axis_m"])
    axis = difference(end, start)
    length = math.hypot(*axis)
    if length <= 0:
        raise ValueError("design axis has zero length")
    tangent = (axis[0] / length, axis[1] / length)
    normal = (tangent[1], -tangent[0])
    target_a, target_b = point(joint["setbacks_mm"])
    tolerance = number(joint["tolerance_mm"])
    if min(tolerance, target_a, target_b) < 0:
        raise ValueError("negative design setback or tolerance")
    if not joint["stations"]:
        raise ValueError("no probes")
    samples = []
    for fraction in joint["stations"]:
        if not 0 < number(fraction) < 1:
            raise ValueError("stations must be inside the axis")
        station = (start[0] + fraction * axis[0], start[1] + fraction * axis[1])
        a = -edge_offset_mm(joint["a_net_edge_m"], station, tangent, normal)
        b = edge_offset_mm(joint["b_net_edge_m"], station, tangent, normal)
        gap = a + b
        error = max(abs(a - target_a), abs(b - target_b), abs(gap - target_a - target_b))
        samples.append({"station": fraction, "a_setback_mm": a, "b_setback_mm": b,
                        "signed_gap_mm": gap, "pass": gap >= 0 and error <= tolerance + 1e-9})
    motif = motif_result(joint["motif"], start, end)
    return {"id": joint["id"], "probes": samples, "motif": motif,
            "pass": all(sample["pass"] for sample in samples) and motif.get("pass", True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        payload = args.input.read_bytes()
        data = json.loads(payload)
        if data["units"] != "m" or not data["joints"]:
            raise ValueError("use nonempty joints and metre coordinates")
        rows = [measure(joint) for joint in data["joints"]]
        identifiers = [row["id"] for row in rows]
        if any(not isinstance(key, str) or not key for key in identifiers) or len(set(identifiers)) != len(rows):
            raise ValueError("joint ids must be nonempty unique strings")
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f"Invalid seam input: {error}\n")
    ok = all(row["pass"] for row in rows)
    print(json.dumps({"input_sha256": hashlib.sha256(payload).hexdigest(),
                      "scope": "named design axes, net edges, probes and affine motif transforms",
                      "pass": ok, "joints": rows}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
