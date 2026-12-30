"""Bounded test repair loop, followed by an independent critical-model call."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

from .generate import dump, materialize
from .model import call_json
from .observe import build_report, load

ROOT = Path(__file__).resolve().parents[1]
REPAIR_PROMPT = """Repair the executable test material according to this review, keeping the frozen spec unchanged. Never change test expectations merely to match a wrong implementation. Fix test defects; if the reference solution contradicts the spec, fix only its offending implementation. The first-round completed source is immutable. Do not add new functionality to it or claim an existing baseline failure is P2P. Return {files:{relative_path:complete_contents}, test_manifest:[{test_id,group,requirement_ids,description}]}. Return all three test files and the complete single source solution. Same paths and group conventions as before. No skips/xfails. Do not add mocks bypassing production or source-string assertions.
REVIEW:
"""


def contents(sample):
    return {p.relative_to(sample).as_posix(): p.read_text(encoding="utf-8")
            for folder in ["tests", "solution"] for p in sorted((sample / folder).glob("*.py"))}


def review_context(sample, report):
    return json.dumps({"spec": load(sample / "spec.json"), "source": load(sample / "source.json"),
                       "files": contents(sample), "test_manifest": load(sample / "test_manifest.json"),
                       "observations": report}, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=Path, required=True)
    parser.add_argument("--host", default="einsia-gpu192-0")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--critical-model", default="gpt-6.1-sol")
    args = parser.parse_args()
    sample = args.sample.resolve()
    if (sample / "status.json").exists():
        state = load(sample / "status.json").get("status", "")
        if state == "accepted" or state.startswith("failed_"):
            raise RuntimeError("This sample has a terminal verdict. Use a new run for further construction.")
    code_snapshot = sample / "pipeline-at-review"
    if not code_snapshot.exists():
        for folder in ["sweflip", "scripts"]:
            (code_snapshot / folder).mkdir(parents=True, exist_ok=True)
            for file in (ROOT / folder).glob("*.py"):
                shutil.copyfile(file, code_snapshot / folder / file.name)
    passed = False
    report = None
    for attempt in range(1, 4):
        step = sample / f"attempt-{attempt}"
        if (step / "test_review.json").exists():
            previous = load(step / "test_review.json")
            if previous.get("passed") is True:
                report = load(step / "observations.json")
                from hashlib import sha256
                current_hashes = {p.relative_to(sample).as_posix(): sha256(p.read_bytes()).hexdigest()
                                  for p in (sample / "tests").glob("*.py")}
                if current_hashes != report["test_sha256"]:
                    raise RuntimeError("Tests changed after cached review")
                passed = True
                break
            if attempt == 3:
                break
            repair = call_json(
                REPAIR_PROMPT
                + json.dumps(previous) + "\nCONTEXT:\n" + review_context(step, load(step / "observations.json")),
                sample / "calls", f"07_repair_{attempt}", model=args.model)
            materialize(sample, repair)
            continue
        step.mkdir(exist_ok=True)
        dump(sample / "status.json", {"status": "checking_tests", "attempt": attempt, "accepted": False})
        try:
            subprocess.run([sys.executable, str(ROOT / "scripts/run_remote.py"), "--sample", str(sample), "--host", args.host], check=True)
        except subprocess.CalledProcessError as error:
            dump(sample / "status.json", {"status": "failed_infrastructure", "accepted": False,
                                          "attempt": attempt, "runner_returncode": error.returncode})
            return 2
        report = build_report(sample)
        dump(sample / "observations.json", report)
        dump(step / "observations.json", report)
        for folder in ["tests", "solution", "execution"]:
            shutil.copytree(sample / folder, step / folder, dirs_exist_ok=True)
        for name in ["spec.json", "source.json", "test_manifest.json"]:
            shutil.copyfile(sample / name, step / name)
        prompt = '''You are the test quality reviewer for a SWE Flip construction pipeline, in a fresh review call.
Check the spec against executable tests and observed runs. Historical legacy acceptance probes and the new rejection tests are deliberately in separate suites; they are NOT jointly required to pass in round two and their differing assertions are not a contradiction.
Check tests are meaningful, distinct, deterministic, reasonable and consistent within each contract. Preserve required P2P boundaries. Distinguish test bugs from reference-solution bugs; do not weaken assertions to fit an incorrect reference implementation. Check no false legacy failures from infrastructure/import/setup, and that >=6 independent P2F scenarios actually occur.
The first-round completed source is immutable; never propose changing it to fit a generated spec. If the spec requires preservation of a behavior absent in that source, set baseline_contract_conflict=true so this candidate can fail early rather than corrupt the baseline.
Return {passed:boolean, baseline_contract_conflict:boolean, issues:[{kind,detail,file}], repair_instructions:string}. You may pass only if the execution_gate_passed is true and no quality/conflict issue remains. Coverage completeness is checked separately by the subsequent critical reviewer, but report obvious omissions now.
CONTEXT:
''' + review_context(sample, report)
        review = call_json(prompt, sample / "calls", f"06_test_review_{attempt}", model=args.model)
        if review.get("passed") is True and report["execution_gate_passed"]:
            passed = True
            dump(step / "test_review.json", review)
            break
        review["passed"] = False
        dump(step / "test_review.json", review)
        if review.get("baseline_contract_conflict") is True:
            dump(sample / "status.json", {"status": "failed_baseline_contract", "accepted": False, "attempts": attempt,
                                          "reason": review["issues"]})
            return 1
        if attempt == 3:
            break
        prompt = REPAIR_PROMPT + json.dumps(review) + "\nCONTEXT:\n" + review_context(step, report)
        repair = call_json(prompt, sample / "calls", f"07_repair_{attempt}", model=args.model)
        materialize(sample, repair)
    if not passed:
        dump(sample / "status.json", {"status": "failed_test_review", "accepted": False, "attempts": 3})
        return 1
    dump(sample / "status.json", {"status": "critical_review", "accepted": False, "test_attempts": attempt})
    prompt = '''You are an independent critical reviewer, with no access to the generator's private reasoning. Your review is a new API call.
Focus on spec/test coverage IN BOTH DIRECTIONS and test contradictions. Check all normative behaviors and edge cases promised by the spec, including API Contract, have meaningful tests or explicit runner-level evidence. Test requirement labels alone are not proof: read assertions. Check every test assertion is justified by spec. The historical legacy suite and the new contract suite intentionally assert different version-specific behavior and are not jointly required to pass.
Keep all core deletion scenarios and required P2P boundaries. If coverage is missing, identify the EXACT corresponding spec portion to revise; do not silently drop core requirements or pretend untested behavior has been validated. A description may narrow an overbroad non-core promise, but core required functionality without tests must fail this question. User policy: modify corresponding spec portions, then recheck conflicts; any conflict after critical revision fails the question. Do not change tests in the critical stage.
Return {coverage_complete:boolean, conflicts:[string], uncovered_requirements:[{requirement_id,detail}], undeclared_tests:[string], core_requirement_missing:boolean, spec_revision:null OR complete_revised_spec_object, coverage_map:[{requirement_id,test_ids,evidence}], retired_upstream_tests:[{test_id,reason}], verdict:string}.
If spec_revision is provided it must keep the exact four sections and all required deletion/preservation scope, and explicitly explain remaining runtime-vs-protocol evidence. Do not erase requirements merely to obtain a pass. List original first-round tests retired because they assert removed typed-list behavior; all other original tests must still pass on round2.
CONTEXT:
''' + review_context(sample, report)
    critical = call_json(prompt, sample / "calls", "08_critical", model=args.critical_model)
    dump(sample / "critical_review.json", critical)
    if critical.get("spec_revision") is not None:
        shutil.copyfile(sample / "spec.json", sample / "spec.before-critical.json")
        dump(sample / "spec.json", critical["spec_revision"])
        dump(sample / "status.json", {"status": "post_critical_check", "accepted": False, "test_attempts": attempt})
        recheck = call_json(
            "Independently recheck the revised spec/test coverage, preservation of all original core scope, and conflicts after critical spec edits. Do not modify anything. Return {coverage_complete:boolean, core_scope_preserved:boolean, conflicts:[string], issues:[string]}. Pass only if every core requirement remains and is covered. CONTEXT:\n"
            + review_context(sample, report) + "\nPREVIOUS CRITICAL REVIEW:\n" + json.dumps(critical),
            sample / "calls", "09_post_critical_check", model=args.critical_model)
        dump(sample / "post_critical_check.json", recheck)
        report = build_report(sample)
        dump(sample / "observations.json", report)
        critical_ok = (recheck.get("coverage_complete") is True and recheck.get("core_scope_preserved") is True
                       and not recheck.get("conflicts") and not recheck.get("issues"))
    else:
        critical_ok = critical.get("coverage_complete") is True
    retired = {row["test_id"] for row in critical.get("retired_upstream_tests", [])}
    upstream_after = report["original_tests"]["round2-upstream"]
    unexpected_failures = [node for node, outcome in upstream_after.items() if outcome != "passed" and node not in retired]
    accepted = bool(critical_ok and not critical.get("conflicts") and not critical.get("core_requirement_missing")
                    and not critical.get("undeclared_tests") and not unexpected_failures and report["execution_gate_passed"])
    final = {"status": "accepted" if accepted else "failed_critical_review", "accepted": accepted,
             "test_attempts": attempt,
             "generation_model": args.model, "critical_model": args.critical_model,
             "critical_independence": "fresh API call with no shared conversation state; same model family",
             "counts": report["counts"], "unexpected_upstream_failures": unexpected_failures}
    dump(sample / "status.json", final)
    # Render the actual final spec after any critical revision.
    (sample / "spec.md").write_text("# SWE Flip: final specification\n\n" + json.dumps(load(sample / "spec.json"), indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(final, indent=2), flush=True)
    return 0 if accepted else 1


if __name__ == "__main__":
    sys.exit(main())
