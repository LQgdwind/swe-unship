"""Validate the SWE-Unship release offline with Python 3.11+."""
import argparse
import csv
import hashlib
import json
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(name):
    with (ROOT / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="also verify all packaged files")
    args = parser.parse_args()
    inventory = read("tasks.csv")
    ids = {t["task_id"] for t in inventory}
    require(len(ids) == len(inventory) == 160, "Expected 160 distinct tasks")
    for field, expected in [
        ("source", {"DeepSWE": 39, "E2E-SWE": 91, "SWEeper": 15, "SWE-Milestone": 15}),
        ("sequence", {"two-round": 145, "full-dag": 7, "sub-dag": 8}),
        ("final_request", {"Removal only": 71, "Compound": 89}),
    ]:
        require(Counter(t[field] for t in inventory) == expected, field)
    instructions = defaultdict(list)
    for row in read("instructions.csv"):
        instructions[row["task_id"]].append(row)
    require(instructions.keys() == ids, "Instruction IDs differ from the inventory")
    paths = set()
    for pkg in sorted((ROOT / "harbor").iterdir()):
        if not pkg.is_dir():
            continue
        manifest = json.loads((pkg / "manifest.json").read_text())
        listed = {t["path"] for t in manifest["tasks"]}
        actual = {str(d.relative_to(pkg)) for d in (pkg / "tasks").iterdir() if d.is_dir()}
        require(listed == actual and len(listed) == len(manifest["tasks"]) == manifest["total"], pkg)
        paths.update(str((pkg / path).relative_to(ROOT)) for path in listed)
        if "source_counts" in manifest:
            require(Counter(t["source"] for t in manifest["tasks"]) == manifest["source_counts"], pkg)
        if args.full:
            hashes = {}
            for line in (pkg / "FILES.sha256").read_text().splitlines():
                digest, name = line.split("  ", 1)
                require(checksum(pkg / name) == digest, name)
                hashes[name] = digest
            native = pkg / "native-inputs.json"
            if native.is_file():
                inputs = json.loads(native.read_text())
                require({k[7:]: v for k, v in hashes.items() if k.startswith("native/")} == inputs, native)
        print(f"{pkg.name}: {len(listed)} tasks")
    require(paths == {t["path"] for t in inventory} and len(paths) == 160, "Package directories differ")
    for task in inventory:
        tid = task["task_id"]
        path = ROOT / task["path"]
        cfg = tomllib.loads((path / "task.toml").read_text())
        names = [s["name"] for s in cfg["steps"]]
        require(path.name == tid and cfg["schema_version"] == "1.4", tid)
        require(len(names) == len(set(names)) == int(task["steps"]) == len(instructions[tid]), tid)
        require(set(names) == {d.name for d in (path / "steps").iterdir() if d.is_dir()}, tid)
        for i, (name, row) in enumerate(zip(names, instructions[tid], strict=True), 1):
            spec = path / "steps" / name / "instruction.md"
            require(int(row["step"]) == i and ROOT / row["path"] == spec, spec)
            require(spec.stat().st_size and checksum(spec) == row["sha256"], spec)
    require(sum(map(len, instructions.values())) == 473, "Unexpected total step count")
    print("Verified 160 tasks and 473 ordered instructions.")


if __name__ == "__main__":
    main()
