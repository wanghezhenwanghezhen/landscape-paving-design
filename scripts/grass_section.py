"""Validate grass construction profiles independently of camera visibility and shading."""
import argparse
import json
import math
from pathlib import Path


def audit(data):
    issues = []
    def check(ok, message):
        if not ok:
            issues.append(message)
    check(data.get("schema") == "grass-edge-section/2.0.0", "schema")
    check(data.get("units") == "m" and data.get("up") == "+Z", "coordinate frame")
    domains = data.get("domains", [])
    check(bool(domains), "empty domains")
    ids = [d["id"] for d in domains]
    check(len(set(ids)) == len(ids), "duplicate domain")
    for d in domains:
        label = d["id"] + ": "
        levels = d["sectionZ"]
        if len(levels) != 4 or not all(math.isfinite(x) for x in levels):
            issues.append(label + "four finite levels required")
            continue
        cap, root_base, soil_base, base = levels
        check(cap > root_base > soil_base >= base, label + "layer inversion")
        close = lambda x,y: math.isclose(x,y,abs_tol=1e-6,rel_tol=0)
        check(close(cap,d["measuredEnvelopeZ"][1]) and close(base,d["measuredEnvelopeZ"][0]),label+"changed support envelope")
        check(close(cap-root_base,d["rootMatM"]),label+"root mat")
        check(close(root_base-soil_base,d["rootedTopsoilM"]),label+"topsoil thickness")
        check(d["sectionBasis"] in ("candidate","measured"),label+"section provenance")
        check(d["diagnosticAreaM2"] > 0 and d["diagnosticAreaM2"] < d["naturalAreaM2"],label+"cut must remove a local area")
        check(close(d["naturalAreaM2"],d["sourceAreaM2"]),label+"changed surface")
        edge_ids = [edge["id"] for edge in d["edges"]]
        check(bool(edge_ids) and len(set(edge_ids)) == len(edge_ids),label+"edge inventory")
        for edge in d["edges"]:
            if edge["kind"] not in ("retained","shore","exposed","unknown"):
                issues.append(label + "unclassified "+edge["id"])
            if edge["naturalLayerSide"] and edge["kind"] != "exposed":
                issues.append(label + "unsubstantiated natural side "+edge["id"])
        macro_ids = d["macroIds"]
        check(len(macro_ids) == len(set(macro_ids)),label+"duplicate grass instance")
        check(len(d["sourceMacroIds"]) == len(macro_ids) and set(d["sourceMacroIds"]) == set(macro_ids),label+"replace-or-keep instance IDs")
        check(d["providersForLeafGeometry"] == 1,label+"multiple grass providers")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("section",type=Path)
    args=parser.parse_args()
    try:
        data=json.loads(args.section.read_text(encoding="utf-8-sig"))
        errors=audit(data)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        errors=[str(exc)]
    print(json.dumps({"passed":not errors,"issues":errors},ensure_ascii=False))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
