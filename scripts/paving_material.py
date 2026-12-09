# Public edition: standalone receipts, portable fonts and read-only Blender imports.
"""Run the pinned paving material provider from the landscape delivery entry."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


SKILL = Path(__file__).resolve().parents[1]
PIN = SKILL / "references/paving-material-provider.json"


def invoke(provider, record=None, require_three_views=False):
    pin = json.loads(PIN.read_text(encoding="utf-8"))
    from verify_material import CONTRACT, ROOT, verify_files
    root = Path(provider).resolve() if provider else CONTRACT.resolve()
    if not provider and not root.is_relative_to(ROOT):
        raise ValueError("Bundled provider outside the installed skill")
    script = verify_files(root)
    digest = pin["contract_sha256"]
    args = [sys.executable, "-I", "-B", str(script)]
    args += ["measure", str(Path(record).resolve())] if record is not None else ["verify-contract"]
    if require_three_views:
        if record is None:
            raise ValueError("Three-view validation requires a frame record")
        args.append("--require-three-views")
    run = subprocess.run(args, capture_output=True)
    if run.returncode not in (0, 1) or not run.stdout.strip():
        raise ValueError(run.stderr.decode("utf-8", errors="replace").strip() or "Provider verification failed")
    result = json.loads(run.stdout)
    if result["version"] != pin["version"] or result["contract_sha256"] != digest:
        raise ValueError("Provider readback differs from the pinned version")
    return run.returncode, {**result, "provider_root":str(root)}


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-root", type=Path, help="Explicit path to a frozen provider copy")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("verify-contract")
    measure = modes.add_parser("measure")
    measure.add_argument("record", type=Path)
    measure.add_argument("--require-three-views", action="store_true")
    args = parser.parse_args(argv)
    try:
        code, result = invoke(args.provider_root, getattr(args, "record", None),
                              getattr(args, "require_three_views", False))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, str(error) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return code
