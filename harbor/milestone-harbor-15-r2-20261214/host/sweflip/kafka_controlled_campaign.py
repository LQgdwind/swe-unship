"""One root-authorized fourth Kafka post-release repair, never a budget reset."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[1]
STATE=ROOT/'runs/round2-all-candidates-20261128'
SEED=ROOT/'runs/round2-fixed-deletion-auto-kafka-reviewed-application-seed-20261128/e2e-kafka-python'
CONSUMED=STATE/'kafka-postrelease-fourth-campaign-consumption.json'
FORMAT='sweflip.kafka-postrelease-controlled-fourth-campaign.v1'
SEED_FILES={'status.json','rework-result.json','rework-feedback.json','required-repair-issues.json',
    'prior-artifacts/round-plan.json','prior-artifacts/material.json','prior-artifacts/spec.json','prior-artifacts/instruction.md'}


def row_digest(row):
    return hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def validate(row,task,jobs,continuation):
    from .construction_reference_mapping import _bound,file_binding
    from .reference_correction_agent import read
    clean={k:v for k,v in row.items() if k!='_reviewed_kafka_fourth'}
    if (clean.get('id')!='e2e-kafka-python' or task.get('id')!='e2e-kafka-python'
            or task.get('job')!=str(SEED) or task.get('status')!='needs_repair_support' or task.get('complete') is not False
            or continuation.get('id')!='e2e-kafka-python' or continuation.get('job')!=str(SEED)):
        raise ValueError('Controlled fourth campaign applies only to exact Kafka fresh support seed')
    authority_path=_bound(continuation['controlled_fourth_authority']);authority=read(authority_path)
    repairs=[deepcopy(r) for r in jobs if r.get('id')=='e2e-kafka-python' and r.get('mode')=='repair']
    if (authority.get('format')!=FORMAT or authority.get('id')!='e2e-kafka-python'
            or authority.get('root_authorized_fourth_campaign') is not True or authority.get('campaign_number')!=4
            or authority.get('maximum_additional_campaigns')!=1 or authority.get('automatic_fifth_authorized') is not False
            or authority.get('global_budget_reset') is not False or authority.get('hold_release_authorized') is not False
            or len(repairs)!=3 or [r.get('cycle') for r in repairs]!=[1,2,3]
            or repairs!=authority.get('complete_previous_three_repair_items')
            or authority.get('row_sha256')!=row_digest(clean)
            or authority.get('current_mapping')!=clean.get('construction_reference_mapping')
            or authority.get('fresh_seed')!=str(SEED)):
        raise ValueError('Kafka fourth authority changed exact row/mapping/history or exceeded one extra campaign')
    _bound(authority['current_mapping'])
    root=_bound(authority['root_mapping_review']);review=read(root)
    if review.get('approved') is not True or review.get('fresh_support_seed_authorized') is not True:
        raise ValueError('Kafka fresh seed lacks exact root mapping review')
    if (_bound(authority['consumer_code'])!=Path(__file__).resolve()
            or _bound(authority['supervisor_code'])!=(ROOT/'scripts/supervise_fixed_deferral.py').resolve()):
        raise ValueError('Kafka controlled continuation code changed')
    if set(authority['seed_files'])!=SEED_FILES:raise ValueError('Kafka controlled seed inventory changed')
    for name,record in authority['seed_files'].items():
        if _bound(record)!=(SEED/name).resolve():raise ValueError('Kafka controlled seed bytes changed')
    status=read(SEED/'status.json');result=read(SEED/'rework-result.json')
    if (status.get('status')!='needs_repair_support' or status.get('prepared_only') is not True
            or result.get('prepared_only') is not True or result.get('semantic_rejection_claimed') is not False
            or result.get('paid_agent_started') is not False):
        raise ValueError('Kafka fourth seed is not the exact unexecuted root audit request')
    if CONSUMED.exists():raise ValueError('Kafka fourth one-shot authority already consumed')
    return authority


def claim(row,task,jobs,continuation,campaign):
    from scripts.bulk_campaign import lease
    from .reference_correction_agent import save
    from .construction_reference_mapping import file_binding
    with lease(CONSUMED.with_suffix('.lock')):
        authority=validate(row,task,jobs,continuation)
        value=dict(id='e2e-kafka-python',campaign_number=4,campaign=campaign,status='claimed_before_launch',
            authority=deepcopy(continuation['controlled_fourth_authority']),prior_job=str(SEED),
            previous_three_repair_items=authority['complete_previous_three_repair_items'],
            old_three_cycles_preserved=True,semantic_budget_reset=False,automatic_fifth_authorized=False,
            claimed_unix=time.time())
        save(CONSUMED,value)
    return file_binding(CONSUMED)


def record_launch(campaign,pid):
    from .reference_correction_agent import read,save
    from .construction_reference_mapping import file_binding
    value=read(CONSUMED)
    if value.get('status')!='claimed_before_launch' or value.get('campaign')!=campaign:
        raise ValueError('Kafka fourth launch does not match its one-shot claim')
    value.update(status='launched',pid=pid,launched_unix=time.time());save(CONSUMED,value)
    return file_binding(CONSUMED)
