"""Summarize complete milestone sequences; missing stages never pass."""
import argparse
import json
from pathlib import Path


def result(record, expected):
    rows = record.get('step_results') or []
    complete = (len(rows) == len(expected) and [r.get('step_name') for r in rows] == expected)
    passed = sum(not row.get('exception_info') and
                 ((row.get('verifier_result') or {}).get('rewards') or {}).get('reward') == 1 for row in rows)
    return dict(task=record.get('task_name'), expected_stages=len(expected),
                observed_stages=len(rows), passed_stages=passed,
                strict_passed=bool(complete and not record.get('exception_info') and passed == len(expected)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('job', type=Path)
    parser.add_argument('--release', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    manifest = json.loads((args.release / 'manifest.json').read_text())
    lookup = {'sweflip/' + row['id']: [step['name'] for step in row['steps']] for row in manifest['tasks']}
    rows = []
    for path in sorted(args.job.rglob('result.json')):
        value = json.loads(path.read_text())
        if value.get('task_name') in lookup and 'step_results' in value:
            rows.append(dict(result(value, lookup[value['task_name']]), path=str(path)))
    print(json.dumps(dict(trials=len(rows), strict_passed=sum(r['strict_passed'] for r in rows), results=rows), indent=2))


if __name__ == '__main__':
    main()
