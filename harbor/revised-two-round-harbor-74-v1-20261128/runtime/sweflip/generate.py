"""Four separately audited specification calls and executable pilot material."""
import argparse
import json
from pathlib import Path

from .model import call_json


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def materialize(out, value):
    for name, content in value["files"].items():
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
            raise ValueError("Unsafe generated artifact path")
        if path.parts[0] not in {"tests", "solution"}:
            raise ValueError("Generated file outside tests/ or solution/")
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    dump(out / "test_manifest.json", value["test_manifest"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--context", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", default="gpt-6.1-sol")
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    if (out / "status.json").exists():
        raise RuntimeError("This run already has generated material. Review it or use a new output directory.")
    context = json.loads(args.context.read_text(encoding="utf-8"))
    dump(out / "source.json", context)
    common = (
        "Construct round TWO of a SWE Flip benchmark task, grounded in the provided official task's round-one reference-completed source. "
        "This is task construction, not an evaluation submission to the original benchmark. Honor the scope exactly. "
        "Remove typed int/float/Path list support but preserve string lists and scalar Path. "
        "IMPORTANT BASELINE BOUNDARY: annotated scalar Path works, but an UNANNOTATED default Path('...') is a PosixPath instance and type(default) is NOT accepted by the baseline adapter. Do NOT promise or add Path-subclass/default inference. Preserve its existing ValueError rejection as an explicit P2P boundary. Only int/float/str/bool default inference is supported. Never broaden the completed round1 baseline. "
        "Do not equate P2F legacy probes with acceptance requirements: legacy acceptance tests should pass on round1 and fail on round2, "
        "while separate new-contract rejection tests fail on round1 and pass on round2. P2P tests must pass on both. "
        "A P2F is an observed transition of the SAME frozen test, not a test whose assertion was edited. "
        "Provide at least six distinct meaningful legacy scenarios. No fabricated observed results.\nCONTEXT:\n"
        + json.dumps(context, ensure_ascii=False)
    )
    definitions = [
        ("01_task", "Return {title, task_description}. Describe a realistic product motivation for removing non-string list coercion while retaining all named scalar/string functionality. Keep it narrow and executable."),
        ("02_changes", "Return {requirements:[{id,description,legacy_behavior,new_behavior}], p2f_scenarios:[{id,description,requirement_id}]}. Define at least 6 meaningful typed-list removal scenarios spanning required positional, default/optional options, direct type adapter and execution boundaries. Specify construction-time ValueError rejection of removed annotations, including optional wrappers; do not demand exact error wording beyond Unsupported type. Do not introduce unrelated cleanup."),
        ("03_preserved", "Return {requirements:[{id,description}]}. Enumerate observable preserved behaviors, bounded by the provided implementation and scope. Include list[str], ANNOTATED scalar Path/int/float/str/bool, supported Optional wrappers, Literal, explicit parse_args, sync/async returns, help/docs and defaults. Unannotated default inference supports int/float/str/bool only; unannotated Path instances, list, None and unsupported annotations retain ValueError rejection. Include these negative boundaries in tests. Do not promise arbitrary nested annotations, keyword-only args, or behavior absent in round1. Do not fix existing baseline limitations."),
        ("04_contract", "Return {api_contract:[{id,interface,inputs,outputs,errors}], test_protocol:{comparison,legacy_p2f,new_f2p,p2p}}. Document observable API behavior consistently with the preceding sections, including supported types, Optional forms, failure timing and which legacy tests are explicitly retired from final acceptance. No new requirements outside scope."),
    ]
    parts = {}
    for name, instruction in definitions:
        parts[name] = call_json(common + "\nPREVIOUS SECTIONS:\n" + json.dumps(parts, ensure_ascii=False) + "\nYOUR SECTION:\n" + instruction,
                                out / "calls", name, model=args.model)
    spec = {"format": "sweflip.two_round.v1", "source_instance_id": context["instance_id"], "sections": parts}
    dump(out / "spec.json", spec)
    text = []
    for name, part in parts.items():
        text.append("## " + name + "\n\n" + json.dumps(part, indent=2, ensure_ascii=False))
    (out / "spec.md").write_text("# SWE Flip: round two\n\n" + "\n\n".join(text), encoding="utf-8")
    prompt = common + "\nFROZEN SPEC:\n" + json.dumps(spec, ensure_ascii=False) + '''
Generate executable material. Return {files:{relative_path: full_file_content}, test_manifest:[{test_id,group,requirement_ids,description}]}.
Allowed files: tests/test_legacy.py, tests/test_contract.py, tests/test_preserved.py, solution/fn_to_cli.py.
Use pytest, import FnToCLI from scripts.solr_builder.solr_builder.fn_to_cli; no conftest or package __init__ files.
Legacy group = legacy_p2f: >=6 independent pytest functions that ASSERT old acceptance and should fail on the new implementation.
Contract group = new_f2p: >=6 independent pytest functions that ASSERT construction-time ValueError for removed typed-list annotations.
Preserved group = p2p: meaningful boundary tests for every preserved requirement. Test direct type_to_argparse only to enforce the documented adapter contract; otherwise test public construction/parsing/run.
Every pytest test function must be in test_manifest, using exact tests/test_*.py::test_function nodeid, with nonempty requirement_ids from the spec. Avoid parameterized tests (explicit stable nodeids simplify auditing).
Do not add old and new contradictory assertions to the same acceptance suite. They are separate historical probes.
The solution is a complete version of ONLY the source file. Keep all supported behavior. Never modify tests to make the solution pass. Do not add unrelated functionality.
All tests must actually call production code and assert results, including typed conversion and return values; no source-string inspections, no mocks that bypass the production behavior, no unconditional pass or xfail/skip.
Use clear unique test names. No future annotations (the source uses typing.get_type_hints; local function closures with unresolved locals are fragile).
Do not run sys.argv-dependent parsing before explicit parse_args(tokens). Callable definitions should use signatures supported by the source (positional-or-keyword).
'''
    artifacts = call_json(prompt, out / "calls", "05_material", model=args.model)
    materialize(out, artifacts)
    dump(out / "status.json", {"status": "generated_unvalidated", "accepted": False, "generation_model": args.model,
                               "critical_review": "pending", "source_instance_id": context["instance_id"]})


if __name__ == "__main__":
    main()
