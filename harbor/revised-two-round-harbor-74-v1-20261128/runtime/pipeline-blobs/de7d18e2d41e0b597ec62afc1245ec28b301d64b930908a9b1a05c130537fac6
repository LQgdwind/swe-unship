"""Require an approved, actually passing effective baseline after a raw defect."""
def approved_effective_baseline(remote, material, original_test_count):
    if not material.get('assertion_repairs'):
        raise RuntimeError('Raw original baseline failed without a proposed exact assertion correction')
    remote.sync(material)
    approval=remote.request.get('assertion_repair_approval',{})
    if approval.get('passed') is not True or approval.get('source_files_verified') is not True:
        raise RuntimeError('Effective baseline requires independent exact assertion approval')
    record=remote.execute('test','round1','upstream','contract-approved-effective-baseline-upstream')
    statuses=record.get('statuses',{})
    attestation=record.get('original_upstream_execution_attestation',{}) or {}
    if (record.get('ok') is not True or record.get('native_infrastructure_errors')
            or len(statuses)!=original_test_count or not statuses
            or any(value!='PASSED' for value in statuses.values())
            or record.get('assertion_repair_policy_sha256')!=approval.get('policy_sha256')
            or attestation.get('verified_after_native_execution') is not True):
        raise RuntimeError('Approved effective original baseline did not actually pass every original identity with canonical attestation')
    return record
