"""Runs inside a fresh benchmark container. No credentials or network needed."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

SOURCE = "scripts/solr_builder/solr_builder/fn_to_cli.py"


def write(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", choices=["base", "round1", "round2"], required=True)
    parser.add_argument("--kind", choices=["upstream", "flip"], required=True)
    args = parser.parse_args()
    payload = Path("/payload")
    results = Path("/results")
    results.mkdir(exist_ok=True)
    os.chdir("/app")
    if args.state != "base":
        subprocess.run(["git", "apply", str(payload / "upstream/solution/gold_patch.diff")], check=True)
    if args.state == "round2":
        shutil.copyfile(payload / "sample/solution/fn_to_cli.py", SOURCE)
    if args.kind == "upstream":
        subprocess.run(["git", "apply", str(payload / "upstream/tests/test_patch.patch")], check=True)
        targets = ["scripts/solr_builder/tests/test_fn_to_cli.py"]
        root = Path("/app")
    else:
        root = Path("/app/.sweflip")
        root.mkdir(exist_ok=True)
        shutil.copytree(payload / "sample/tests", root / "tests")
        targets = ["tests/test_legacy.py", "tests/test_contract.py", "tests/test_preserved.py"]
    env = dict(os.environ, PYTHONPATH="/app:/payload", PYTHONDONTWRITEBYTECODE="1",
               SWEFLIP_CAPTURE=str(results / "events.json"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="")
    command = [sys.executable, "-m", "pytest", "-p", "capture_plugin", "-p", "no:cacheprovider",
               "--override-ini", "addopts=", "--confcutdir=" + str(root), "-q", *targets]
    if args.kind == "flip":
        command[3:3] = ["-c", "/dev/null", "--rootdir=" + str(root)]
    try:
        run = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=240)
        (results / "pytest.log").write_text(run.stdout + "\n" + run.stderr, encoding="utf-8")
        code = run.returncode
    except subprocess.TimeoutExpired:
        code = 124
    write(results / "run.json", {"state": args.state, "kind": args.kind, "returncode": code,
          "base_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd="/app", text=True).strip(),
          "source_sha256": hashlib.sha256(Path("/app", SOURCE).read_bytes()).hexdigest(),
          "python": sys.version, "command": command,
          "test_sha256": {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in sorted((root / "tests").glob("test_*.py"))} if args.kind == "flip" else {}})
    return code


if __name__ == "__main__":
    sys.exit(main())
