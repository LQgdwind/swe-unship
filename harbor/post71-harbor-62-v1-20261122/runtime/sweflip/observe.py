"""Gate on observed, exact-nodeid transitions rather than aggregate pytest exit."""
from collections import Counter
import hashlib
import json
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def outcomes(path):
    run = load(path / "run.json")
    events = load(path / "events.json")
    errors = []
    if run["returncode"] not in [0, 1]:
        errors.append("Invalid pytest returncode")
    for event in events["events"]:
        if event["when"] != "call" and event["outcome"] != "passed":
            errors.append("Non-call failure/skip: " + event["nodeid"])
    calls = {e["nodeid"]: e["outcome"] for e in events["events"] if e["when"] == "call"}
    if len(events["collected"]) != len(set(events["collected"])):
        errors.append("Duplicate collected nodeids")
    if set(calls) != set(events["collected"]):
        errors.append("Some collected tests have no call report")
    if any(outcome not in {"passed", "failed"} for outcome in calls.values()):
        errors.append("Skipped/unknown call outcome")
    return calls, errors


def build_report(sample):
    sample = Path(sample)
    manifest = load(sample / "test_manifest.json")
    errors = []
    spec = load(sample / "spec.json")
    def collect_ids(value):
        if isinstance(value, dict):
            found = {value["id"]} if isinstance(value.get("id"), str) else set()
            return found.union(*(collect_ids(child) for child in value.values()))
        if isinstance(value, list):
            return set().union(*(collect_ids(child) for child in value))
        return set()
    known_requirements = collect_ids(spec)
    ids = [row["test_id"] for row in manifest]
    if len(ids) != len(set(ids)):
        errors.append("Duplicate manifest nodeids")
    if any(not row.get("requirement_ids") for row in manifest):
        errors.append("Unmapped test")
    if any(set(row.get("requirement_ids", [])) - known_requirements for row in manifest):
        errors.append("Manifest refers to a nonexistent spec requirement")
    expected = {"legacy_p2f": ("passed", "failed"), "new_f2p": ("failed", "passed"), "p2p": ("passed", "passed")}
    counts = Counter(row["group"] for row in manifest)
    for group, minimum in [("legacy_p2f", 6), ("new_f2p", 6), ("p2p", 1)]:
        if counts[group] < minimum:
            errors.append("Insufficient " + group)
    executions = {}
    for name in ["base-upstream", "round1-upstream", "round1-flip", "round2-flip", "round2-upstream"]:
        executions[name], issues = outcomes(sample / "execution" / name)
        errors.extend(name + ": " + issue for issue in issues)
    for name in ["round1-flip", "round2-flip"]:
        if set(executions[name]) != set(ids):
            errors.append("Manifest/collection mismatch: " + name)
    rows = []
    for row in manifest:
        group = row["group"]
        before = executions["round1-flip"].get(row["test_id"])
        after = executions["round2-flip"].get(row["test_id"])
        matched = group in expected and (before, after) == expected[group]
        if not matched:
            errors.append("Unexpected transition: " + row["test_id"])
        rows.append({**row, "before": before, "after": after, "matched": matched})
    context = load(sample / "source.json")
    import ast
    cfg = context["original_test_config"]
    def test_list(name):
        value = cfg[name]
        return ast.literal_eval(value) if isinstance(value, str) else value
    for node in test_list("fail_to_pass"):
        if executions["base-upstream"].get(node) != "failed" or executions["round1-upstream"].get(node) != "passed":
            errors.append("Original F2P baseline not reproduced: " + node)
    for node in test_list("pass_to_pass"):
        if any(executions[name].get(node) != "passed" for name in ["base-upstream", "round1-upstream", "round2-upstream"]):
            errors.append("Original P2P regressed: " + node)
    fingerprints = {p.relative_to(sample).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted((sample / "tests").glob("*.py"))}
    for name in ["round1-flip", "round2-flip"]:
        run = load(sample / "execution" / name / "run.json")
        if run["test_sha256"] != fingerprints:
            errors.append("Frozen test hash mismatch: " + name)
    for name in ["base-upstream", "round1-upstream", "round1-flip", "round2-flip", "round2-upstream"]:
        if load(sample / "execution" / name / "run.json")["base_commit"] != context["base_commit"]:
            errors.append("Wrong base commit: " + name)
    expected_sources = {
        "round1": hashlib.sha256(context["round1_completed_source"].encode()).hexdigest(),
        "round2": hashlib.sha256((sample / "solution/fn_to_cli.py").read_bytes()).hexdigest(),
    }
    for name in ["round1-upstream", "round1-flip", "round2-flip", "round2-upstream"]:
        state = name.split("-", 1)[0]
        if load(sample / "execution" / name / "run.json")["source_sha256"] != expected_sources[state]:
            errors.append("Wrong source snapshot: " + name)
    failure_details = {}
    for name in ["round1-flip", "round2-flip"]:
        capture = load(sample / "execution" / name / "events.json")
        failure_details[name] = [e for e in capture["events"] if e["outcome"] == "failed"]
    return {"execution_gate_passed": not errors, "errors": errors, "counts": dict(counts),
            "transitions": rows, "test_sha256": fingerprints, "original_tests": executions,
            "failure_details": failure_details,
            "original_f2p_count": len(test_list("fail_to_pass")), "original_p2p_count": len(test_list("pass_to_pass"))}


if __name__ == "__main__":
    import sys
    report = build_report(Path(sys.argv[1]))
    Path(sys.argv[1], "observations.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ["execution_gate_passed", "counts", "errors"]}, indent=2))
