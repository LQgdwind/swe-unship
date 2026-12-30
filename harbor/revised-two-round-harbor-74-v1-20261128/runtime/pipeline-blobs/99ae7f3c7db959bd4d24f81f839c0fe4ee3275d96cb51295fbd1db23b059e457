"""Snapshot-bound release evidence for previously audited, directed repairs.

This is a separate release protocol. It never rewrites the historical native
quality budget, independent critical verdict, or comprehensive rejection.
"""
import hashlib
import json
from pathlib import Path

INPUTS = ('spec.json', 'material.json', 'instruction.md', 'baseline.json',
          'validated-review.json', 'critical_review.json', 'assertion-repair-approval.json')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def input_identity(job):
    job = Path(job)
    return {name: sha(job / name) for name in INPUTS if (job / name).exists()}


def valid_receipt(job):
    """Fail closed when either current inputs or retained evidence changed."""
    job = Path(job)
    path = job / 'scoped-release.json'
    if not path.exists():
        return False
    record = read(path)
    if (record.get('protocol') != 'directed-repair-release-v1'
            or record.get('input_identity') != input_identity(job)
            or record.get('passed') is not True
            or record.get('full_comprehensive_reaudit_performed') is not False):
        return False
    evidence = record.get('evidence_files', {})
    if not evidence:
        return False
    for name, digest in evidence.items():
        item = job / name
        if not item.is_file() or sha(item) != digest:
            return False
    native = read(job / record['native_report'])
    review = read(job / record['independent_review'])
    return (native.get('passed') is True and review.get('passed') is True
            and review.get('all_known_findings_resolved') is True
            and review.get('public_contract_consistent') is True
            and review.get('original_obligations_preserved') is True
            and not review.get('unresolved_findings') and not review.get('introduced_defects')
            and not review.get('needed_evidence'))
