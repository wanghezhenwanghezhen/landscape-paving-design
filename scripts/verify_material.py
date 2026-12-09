"""Verify the public material contract and its exact seven companion files offline."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT/"contracts/paving"
VERSION = "paving-material-review/3.0.0"
PIN = "6df371bf05e55259496b4a77edf394325e8c0bdf33136dad92d17eeca052699f"
FILES = {
    "references/paving-material-review.md", "references/tile-seams.md",
    "references/visual-evidence.md", "scripts/paving_material_review.py",
    "scripts/check_tile_seams.py", "examples/paving_material_demo.py", "examples/tile-seams.json",
}


def checked_file(root, name):
    path=(root/name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Missing or outside the material contract directory: {name}")
    return path


def verify_files(directory):
    directory=directory.resolve()
    manifest=checked_file(directory,"references/paving-material-contract.json").read_bytes()
    if hashlib.sha256(manifest).hexdigest()!=PIN:
        raise ValueError("Embedded material contract differs from the pinned public release")
    data=json.loads(manifest)
    entries=data["files_sha256"]
    if data["version"]!=VERSION or set(entries)!=FILES:
        raise ValueError("Unexpected material contract file list or version")
    for name,expected in entries.items():
        if hashlib.sha256(checked_file(directory,name).read_bytes()).hexdigest()!=expected:
            raise ValueError(f"Material digest mismatch before checker invocation: {name}")
    return checked_file(directory,"scripts/paving_material_review.py")


def main():
    directory=CONTRACT.resolve()
    if not directory.is_relative_to(ROOT):
        raise ValueError("Material contract outside the installed skill")
    checker=verify_files(directory)
    run=subprocess.run([sys.executable,"-I","-B",str(checker),"verify-contract"],
                       check=True,capture_output=True)
    result=json.loads(run.stdout)
    if result["version"]!=VERSION or result["contract_sha256"]!=PIN or len(result["verified_files"])!=7:
        raise ValueError("Embedded material release is incomplete")
    print(f"{VERSION}: {PIN}; 7 companion files verified")


if __name__=="__main__":
    main()
