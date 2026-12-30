"""Summarize strict double-round success from Harbor trial result documents."""
import argparse
import json
from pathlib import Path


def result(record):
    steps = {s.get('step_name'): s for s in record.get('step_results', [])}
    rewards = {name: (steps.get(name, {}).get('verifier_result') or {}).get('rewards', {})
               for name in ['round1', 'round2']}
    no_errors = not record.get('exception_info') and all(
        name in steps and not steps[name].get('exception_info') for name in rewards)
    return dict(task=record.get('task_name'),
        round1_passed=rewards['round1'].get('round_passed') == 1,
        round2_passed=rewards['round2'].get('round_passed') == 1,
        strict_passed=no_errors and all(r.get('reward') == 1 for r in rewards.values()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('job', type=Path)
    args = parser.parse_args()
    records = []
    for path in sorted(args.job.rglob('result.json')):
        record = json.loads(path.read_text(encoding='utf-8'))
        if 'task_name' in record and 'step_results' in record:
            records.append(dict(result(record), path=str(path)))
    print(json.dumps(dict(trials=len(records),
        round1_passed=sum(r['round1_passed'] for r in records),
        round2_passed=sum(r['round2_passed'] for r in records),
        strict_passed=sum(r['strict_passed'] for r in records), results=records), indent=2))


if __name__ == '__main__':
    main()
