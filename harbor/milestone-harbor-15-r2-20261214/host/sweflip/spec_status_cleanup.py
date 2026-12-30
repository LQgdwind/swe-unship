"""Deletion-only cleanup of authoring status; executable artifacts are immutable."""
from copy import deepcopy
import hashlib
import json
import re


STATUS = re.compile(r'no tests|no execution|not (?:yet |already |been )?(?:run|executed|measured)|'
    r'unmeasured|unexecuted|pending|prospective|future|later |not claim|not report|'
    r'no .{0,45}(?:claim|measur)|await|outstanding|fresh .{0,25}(?:execut|evidence|run)|'
    r'previous|preceding|measurements? .{0,30}(?:not|neither)|not .{0,30}measure|'
    r'none is claimed|neither is claimed|no .{0,35}reported|not asserted|'
    r'claim|propos|presumed complete|release authorization|specification time|subsequent|not .{0,25}approv|'
    r'asserted|refreshed|re.execut|must still|remains controller work|remains subject|unchanged|'
    r'this (?:submission|response)|not executions performed|\bstill\b|newly|'
    r'revised|earlier|fresh|inapplicable|^re-$', re.I)

PROTECTED = {'assertion_evidence', 'source_evidence', 'original_quote'}


def material_prose(material):
    """A projection containing only nonexecuting descriptions, never test bodies/policies."""
    view = {key:deepcopy(material[key]) for key in ['validation_notes', 'construction_history'] if key in material}
    groups = {}
    for name, block in material.get('groups', {}).items():
        row = {}
        if 'description' in block:
            row['description'] = block['description']
        tests = [{key:test[key] for key in ['description'] if key in test} for test in block.get('tests', [])]
        if tests:
            row['tests'] = tests
        groups[name] = row
    view['groups'] = groups
    return view


def apply_material(material, proposal):
    view = material_prose(material)
    wrapped = {'sections': {'metadata': view}}
    edits = []
    for edit in proposal:
        edits.append(dict(path=['sections', 'metadata', *edit['path']],
            remove=edit.get('remove', []), replace=edit.get('replace', [])))
    filtered, rejected = status_edits_only(wrapped, {'edits': edits})
    _, receipt = apply(wrapped, filtered)
    revised = deepcopy(material)
    for change in receipt['changes']:
        path = change['path'][2:]
        parent = revised
        for part in path[:-1]:
            parent = parent[part]
        parent[path[-1]] = change['new']
        change['path'] = path
    return revised, receipt, rejected


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def candidates(spec):
    rows = []
    def walk(value, path):
        if isinstance(value, dict):
            for key, child in value.items():
                if key not in PROTECTED:
                    walk(child, path+[key])
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, path+[index])
        elif isinstance(value, str) and STATUS.search(value):
            rows.append(dict(path=path, text=value))
    walk(spec.get('sections', {}), ['sections'])
    return rows


def status_edits_only(spec, proposal):
    """Discard out-of-scope proposals; preserve their literal rejected audit trail."""
    allowed = {tuple(row['path']) for row in candidates(spec)}
    accepted, rejected = [], []
    for edit in proposal.get('edits', []):
        if tuple(edit.get('path', [])) not in allowed:
            rejected.append(dict(edit=edit, reason='Protected/non-status evidence field'))
            continue
        keep = []
        for text in edit.get('remove', []):
            if isinstance(text, str) and STATUS.search(text):
                keep.append(text)
            else:
                rejected.append(dict(path=edit['path'], text=text, reason='Not authoring-status prose'))
        replacements = [row for row in edit.get('replace', []) if isinstance(row, dict)
            and isinstance(row.get('old'), str) and STATUS.search(row['old'])]
        if keep or replacements:
            accepted.append(dict(path=edit['path'], remove=keep, replace=replacements))
    return dict(edits=accepted), rejected


def apply(spec, proposal):
    """Accept literal deletions only, never replacement guarantees or new claims."""
    revised = deepcopy(spec)
    changes = []
    allowed = {tuple(row['path']) for row in candidates(spec)}
    seen = set()
    for edit in proposal.get('edits', []):
        path = edit.get('path', [])
        if not path or tuple(path) not in allowed or tuple(path) in seen:
            raise ValueError('Cleanup path is not an eligible unique section string')
        seen.add(tuple(path))
        parent = revised
        for part in path[:-1]:
            parent = parent[part]
        old = parent[path[-1]]
        new = old
        removals = edit.get('remove', [])
        replacements = edit.get('replace', [])
        if not isinstance(removals, list) or not isinstance(replacements, list) or not (removals or replacements):
            raise ValueError('Cleanup needs literal status deletions')
        for text in removals:
            if not isinstance(text, str) or not text.strip() or new.count(text) != 1:
                raise ValueError('Status deletion must match exactly once')
            if not STATUS.search(text):
                raise ValueError('Deleted text lacks an authoring-status cue')
            new = new.replace(text, '', 1)
        for row in replacements:
            before, after = row.get('old'), row.get('new')
            if (not isinstance(before, str) or not STATUS.search(before) or new.count(before) != 1
                    or after not in {'Acceptance requires ', 'Require ', 'Requires ', ' requires ', 'Test protocol: ',
                        'must be ', 'are required'}):
                raise ValueError('Only a literal status prefix may become a timeless prerequisite prefix')
            new = new.replace(before, after, 1)
        parent[path[-1]] = new.strip()
        changes.append(dict(path=path, old=old, new=parent[path[-1]], removed=removals,
            grammatical_prefix_replacements=replacements))
    if revised.get('round_revision') != spec.get('round_revision'):
        raise ValueError('Cleanup changed immutable phase plan')
    return revised, dict(before_sha256=digest(spec), after_sha256=digest(revised),
        changes=changes, deletion_only=not any(x['grammatical_prefix_replacements'] for x in changes), plan_unchanged=True)
