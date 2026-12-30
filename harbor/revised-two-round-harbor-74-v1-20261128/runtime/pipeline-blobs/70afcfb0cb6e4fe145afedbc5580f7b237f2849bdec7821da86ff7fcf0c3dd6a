"""Explicit reviewed new construction references; frozen source IDs stay history."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

FORMAT = 'sweflip.reviewed-construction-reference.v1'


def file_binding(path):
    path = Path(path).resolve(strict=True)
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), sha256=sha, bytes=path.stat().st_size)


def _bound(binding):
    if not isinstance(binding, dict) or set(binding) != {'path', 'sha256', 'bytes'}:
        raise ValueError('Construction reference needs an exact file binding')
    path = Path(binding['path'])
    if not path.is_absolute() or path.resolve(strict=True) != path.absolute():
        raise ValueError('Construction reference evidence path uses a link or is not absolute')
    if file_binding(path) != binding:
        raise ValueError('Stale or tampered construction reference evidence: '+str(path))
    return path


def _read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def construction_environment(row):
    """Resolve only an explicit reviewed mapping, without writing source metadata."""
    source = Path(row['source_job'])
    original = _read(source/'environment.json')
    binding = row.get('construction_reference_mapping')
    if binding is None:
        from .construction_base_mapping import apply_reviewed_base_mapping
        return apply_reviewed_base_mapping(row, original)
    if row.get('construction_base_mapping'):
        raise ValueError('Construction base proof cannot be combined with a different reference mapping')
    mapping = _read(_bound(binding))
    from .construction_reference_application import FORMAT as APPLICATION_FORMAT,apply_reviewed_application_reference
    if mapping.get('format') == APPLICATION_FORMAT:
        return apply_reviewed_application_reference(row,original,mapping,binding)
    from .construction_kafka_reference_application import FORMAT as KAFKA_APPLICATION_FORMAT,apply_reviewed_application_reference as apply_kafka_application
    if mapping.get('format') == KAFKA_APPLICATION_FORMAT:
        return apply_kafka_application(row,original,mapping,binding)
    from .construction_source_repair_reference import FORMAT as REPAIR_FORMAT,apply_reviewed_source_repair_reference
    if mapping.get('format') == REPAIR_FORMAT:
        return apply_reviewed_source_repair_reference(row,original,mapping,binding)
    if (mapping.get('format') != FORMAT or mapping.get('root_reviewed') is not True
            or mapping.get('scope') != 'construction_reference_only'
            or mapping.get('status') != 'approved_new_reference'):
        raise ValueError('Construction reference mapping lacks explicit root review')
    if (mapping.get('id') != row['id'] or mapping.get('host') != row['host']
            or original.get('host') != row['host']):
        raise ValueError('Construction reference mapping changed pinned task/host')
    _bound(mapping['frozen_source_environment'])
    if Path(mapping['frozen_source_environment']['path']) != (source/'environment.json').resolve():
        raise ValueError('Construction reference belongs to a different source environment')
    _bound(mapping['current_source_status'])
    if (Path(mapping['current_source_status']['path']) != (source/'status.json').resolve()
            or _read(source/'status.json').get('status') != 'accepted'):
        raise ValueError('Construction reference does not grant source acceptance')
    for key, field in [('original_image_id', 'original_image_id'),
                       ('reference_image_id', 'historical_reference_image_id')]:
        if original.get(key) != mapping.get(field):
            raise ValueError('Construction reference changed frozen original/history image identity')
    image = mapping.get('new_reference_image_id', '')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', image) or image == original['reference_image_id']:
        raise ValueError('A reviewed new reference needs a distinct immutable image ID')
    proof = _read(_bound(mapping['source_replay_proof']))
    _bound(mapping['complete_source_archive'])
    inputs = proof['inputs']
    if (proof.get('stage') != 'canonical_passed'
            or proof.get('frozen_metadata_modified') is not False
            or proof.get('historical_image_identity_preserved_as_history') is not True
            or proof.get('new_reference_image_id') != image
            or inputs.get('original_image_id') != original['original_image_id']
            or inputs.get('historical_missing_reference_image_id') != original['reference_image_id']
            or inputs.get('source_archive_sha256') != mapping['complete_source_archive']['sha256']):
        raise ValueError('Construction reference replay proof does not bind the reviewed source/images')
    tree = proof['complete_tree_comparison']
    if tree.get('passed') is not True or tree.get('paths_bytes_modes_links_exact') is not True:
        raise ValueError('Construction reference has no complete exact source replay proof')
    canonical = proof['canonical']
    count = row['source_row']['original_test_case_count']
    if (canonical.get('passed') is not True or canonical.get('total') != count
            or canonical.get('exact_test_ids') is not True
            or canonical.get('canonical_assertion_bytes_unchanged') is not True
            or canonical.get('summary', {}).get('passed') != count
            or any(canonical.get('summary', {}).get(k) != 0 for k in ['failed','pending','skipped','other'])):
        raise ValueError('Construction reference lacks complete unchanged canonical test success')
    baseline = _read(_bound(mapping['canonical_baseline']))
    if Path(mapping['canonical_baseline']['path']) != (source/'baseline.json').resolve():
        raise ValueError('Construction reference baseline belongs to a different source')
    statuses = baseline.get('statuses') or baseline.get('runs', {}).get('round1', {}).get('statuses', {})
    names = []
    native_pytest = False
    for name, status in statuses.items():
        if status != 'PASSED' or not isinstance(name, str):
            raise ValueError('Construction reference baseline identity is not canonical')
        if name.startswith('ctrf::'):
            names.append(json.loads(name[len('ctrf::'):])[2])
        elif row.get('kind') == 'e2e' and re.fullmatch(r'[^:\r\n]+\.py::.+', name):
            # Pytest emits its full native node ID directly instead of a CTRF
            # adapter key. Keep that exact ID; never infer it from a test count.
            names.append(name)
            native_pytest = True
        else:
            raise ValueError('Construction reference baseline identity is not canonical')
    if len(names) != count or sorted(names) != sorted(inputs.get('canonical_names', [])):
        raise ValueError('Construction reference canonical identities changed')
    if native_pytest or 'actual_test_ids' in canonical or 'report_file' in canonical:
        report = _read(_bound(canonical.get('report_file'))).get('results', {})
        actual_tests = report.get('tests', [])
        actual_ids = [test.get('name') for test in actual_tests if isinstance(test, dict)]
        if (len(actual_ids) != count or len(set(actual_ids)) != count
                or any(not isinstance(name, str) for name in actual_ids)
                or sorted(actual_ids) != sorted(names)
                or canonical.get('actual_test_ids') != sorted(actual_ids)
                or any(test.get('status') != 'passed' for test in actual_tests)
                or report.get('summary') != canonical['summary']):
            raise ValueError('Construction reference actual canonical identities or results changed')
    frozen = row['source_row']['frozen_files']
    tests = mapping['canonical_test_files']
    if set(tests) != set(inputs.get('canonical_test_sha256', {})):
        raise ValueError('Construction reference canonical test file inventory changed')
    for name, record in tests.items():
        _bound(record)
        if record['sha256'] != inputs['canonical_test_sha256'][name] or record['sha256'] != frozen.get('tests/'+name):
            raise ValueError('Construction reference canonical test bytes changed')
    checkpoint = mapping['checkpoint']
    expected = '/mnt/jfs/home/niufang/sweflip/runtime-cache/images/'+image.split(':')[1]+'.tar.gz'
    if (checkpoint.get('image_id') != image or checkpoint.get('archive') != expected
            or checkpoint.get('gzip_verified') is not True
            or not re.fullmatch(r'[a-f0-9]{64}', str(checkpoint.get('sha256', '')))
            or not isinstance(checkpoint.get('bytes'), int) or checkpoint['bytes'] <= 0):
        raise ValueError('Construction reference has no valid immutable image checkpoint')
    effective = deepcopy(original)
    effective['reference_image_id'] = image
    effective['historical_reference_image_id'] = original['reference_image_id']
    effective['construction_reference_mapping'] = dict(mapping_file=deepcopy(binding),
        source_replay_proof=deepcopy(mapping['source_replay_proof']),
        original_image_id=original['original_image_id'],
        historical_reference_image_id=original['reference_image_id'],
        new_reference_image_id=image, host=row['host'], construction_only=True,
        recovered_historical_image=False, checkpoint=deepcopy(checkpoint))
    return effective


def install_job_environment(row, job):
    """A new/resumed job may consume the reviewed mapping; never overwrite source."""
    from .bulk_review import save
    job = Path(job)
    if job.resolve() == Path(row['source_job']).resolve():
        raise ValueError('Cannot install a construction mapping into frozen source metadata')
    environment = construction_environment(row)
    target = job/'environment.json'
    has_mapping = row.get('construction_reference_mapping') or row.get('construction_base_mapping')
    if has_mapping and target.exists():
        prior = _read(target)
        frozen = _read(Path(row['source_job'])/'environment.json')
        if prior not in [frozen, environment]:
            raise ValueError('Existing job environment differs from reviewed reference mapping')
    if row.get('construction_reference_mapping'):
        mapping=_read(_bound(row['construction_reference_mapping']))
        from .construction_reference_application import FORMAT as APPLICATION_FORMAT,install_provenance
        if mapping.get('format')==APPLICATION_FORMAT:
            install_provenance(row,job,mapping,environment)
        from .construction_kafka_reference_application import FORMAT as KAFKA_APPLICATION_FORMAT,install_provenance as install_kafka_provenance
        if mapping.get('format')==KAFKA_APPLICATION_FORMAT:
            install_kafka_provenance(row,job,mapping,environment)
    if has_mapping or not target.exists():
        save(target, environment)
    return _read(target)
