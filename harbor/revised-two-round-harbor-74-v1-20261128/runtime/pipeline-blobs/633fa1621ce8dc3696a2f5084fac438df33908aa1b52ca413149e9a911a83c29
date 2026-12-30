"""Adapt full native results to the older construction review's phase model.

This adapter is for construction only. Final solver scoring must consume the
full results with round_revision.phase_expected, not the compatibility view.
"""
from copy import deepcopy
import hashlib
import json
import re

from .bulk_review import save
from .round_revision import (phase_expected, phase_result, plan_digest,
    require_round_plan, upstream_partition)
from .round_revision_remote import prepare_reduced_reference


class RevisionRemote:
    """Delegate native execution, retaining complete evidence before projection."""

    def __init__(self, inner, plan):
        require_round_plan(plan)
        object.__setattr__(self, '_inner', inner)
        object.__setattr__(self, '_plan', deepcopy(plan))
        object.__setattr__(self, '_plan_digest', plan_digest(plan))
        object.__setattr__(self, '_raw_results', {})
        object.__setattr__(self, '_checked_results', {})
        object.__setattr__(self, '_reduction_receipt', None)

    @property
    def plan(self):
        return deepcopy(self._plan)

    @property
    def reduction_receipt(self):
        return deepcopy(self._reduction_receipt)

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def __setattr__(self, name, value):
        if name.startswith('_'):
            object.__setattr__(self, name, value)
        else:
            setattr(self._inner, name, value)

    def prepare_reference(self):
        """Prepare the full witness first, then select the reduced witness.

        Call before collecting context or measuring the first-round baseline.
        This never replaces the immutable original solver start environment.
        """
        self._inner.prepare_reference()
        receipt = prepare_reduced_reference(self._inner, self._plan)
        self._inner.reference_image = receipt['image_id']
        object.__setattr__(self, '_reduction_receipt', receipt)
        return receipt

    def _record(self, label, state, group, raw, checked, projected):
        digest = hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        name = re.sub(r'[^A-Za-z0-9_.-]', '_', label)[:100]
        path = (self._inner.job / 'round-revision' / 'native-results' / self._plan_digest[:16] /
            (name + '-' + digest[:16] + '.json'))
        save(path, dict(plan_sha256=self._plan_digest, state=state, group=group,
            full_native_result=raw,
            contract_check={key: checked[key] for key in
                ['ok', 'native_ok', 'error', 'round_revision_contract_failures'] if key in checked},
            compatibility_statuses=projected.get('statuses', {})))
        return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())

    def _mixed_parents(self, phase):
        """Edited mixed parents remain scored; they never become retired IDs."""
        field = str(phase)
        return {row['id'] for row in self._plan['upstream_tests']
            if row.get('phase_assertion_edit_ids', {}).get(field)}

    def execute(self, action, state='round1', group='upstream', label=None):
        raw = self._inner.execute(action, state, group, label)
        if action != 'test' or state not in {'round1', 'round2'}:
            return raw
        phase = 1 if state == 'round1' else 2
        raw = deepcopy(raw)
        self._raw_results.setdefault(state, {})[group] = raw
        checked = deepcopy(raw)
        projected = deepcopy(raw)
        if group == 'upstream':
            statuses = raw.get('statuses', {})
            failures = {}
            expected_inventory = {row['id'] for row in self._plan['upstream_tests']}
            if not isinstance(statuses, dict):
                failures['invalid_native_statuses'] = 'Native statuses is not an object'
                statuses = {}
            actual_inventory = set(statuses)
            missing = sorted(expected_inventory - actual_inventory)
            unexpected = sorted(actual_inventory - expected_inventory)
            if missing or unexpected:
                failures['upstream_inventory'] = dict(missing=missing, unexpected=unexpected)
            invalid = {name: value for name, value in statuses.items()
                if value not in ('PASSED', 'FAILED')}
            if invalid:
                failures['invalid_native_outcomes'] = invalid
            mixed = self._mixed_parents(phase)
            bad_mixed = {name: statuses.get(name, 'MISSING') for name in mixed
                if statuses.get(name) != 'PASSED'}
            if bad_mixed:
                failures['mixed_parent_retained_assertions'] = bad_mixed
            # bulk_review can propose new reclassifications after this call.
            # A failed mixed parent is already rejected here, and any stale
            # material attempting to retire it must also fail closed.
            reclassified = {row.get('test_id') for row in
                (getattr(self._inner, 'material', None) or {}).get('upstream_reclassifications', [])}
            forbidden = mixed & reclassified
            if forbidden:
                failures['mixed_parent_cannot_be_retired'] = sorted(forbidden)
            first_round_ids = upstream_partition(self._plan, 1)['required']
            if phase == 2:
                deferred = upstream_partition(self._plan, 1)['deferred']
                bad = {name: statuses.get(name, 'MISSING') for name in deferred
                    if statuses.get(name) != 'PASSED'}
                if bad:
                    failures['deferred_round2_obligations'] = bad
            if failures:
                checked['native_ok'] = raw.get('ok')
                checked['ok'] = False
                checked['round_revision_contract_failures'] = failures
                # Classify as a contract rejection, preserving actual native
                # infrastructure flags and the unmodified underlying result.
                checked['error'] = raw.get('error') or 'Round revision contract validation failed'
            projected = deepcopy(checked)
            # bulk_review compares only the first-round obligation inventory.
            # Restored/deferred obligations are separately enforced above.
            projected['statuses'] = {name: statuses.get(name, 'MISSING') for name in first_round_ids}
            projected['round_revision_projection'] = dict(
                phase=phase, plan_sha256=self._plan_digest,
                selected_ids=first_round_ids,
                excluded_statuses={name: value for name, value in statuses.items()
                    if name not in set(first_round_ids)},
                actual_outcomes_unchanged=True,
                purpose='construction_bulk_review_compatibility_only')
        self._checked_results.setdefault(state, {})[group] = checked
        receipt = self._record(label or action + '-' + state + '-' + group,
            state, group, raw, checked, projected)
        if group == 'upstream':
            projected['round_revision_projection']['full_native_receipt'] = receipt['path']
            projected['round_revision_projection']['full_native_receipt_sha256'] = receipt['sha256']
        return projected

    def raw_phase_results(self):
        """Return all measured native groups without filtering any identities."""
        return deepcopy(self._raw_results)

    def phase_results(self, material=None):
        """Re-evaluate actual phase duties, including restored original tests."""
        material = material if material is not None else self._inner.material
        results = {}
        for phase in (1, 2):
            state = 'round' + str(phase)
            expected = phase_expected(self._plan, material, phase)
            results[state] = dict(phase_result(expected, self._checked_results.get(state, {})),
                expected=expected, full_native_results=deepcopy(self._raw_results.get(state, {})))
        return results
