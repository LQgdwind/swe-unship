"""Keep explicitly changed production files inside derived snapshot scope."""
import fnmatch


def preserve_required_sources(metadata, config, material):
    paths=sorted({e['path'] for e in material.get('reference_edits',[])}
                 | set(material.get('reference_create_files',{}))
                 | set(material.get('reference_delete_files',[])))
    changes=[]
    for label,value,keys in [('metadata',metadata,['exclude_patterns','exclude']),
                             ('repo_config',config,['exclude_patterns','exclude'])]:
        for key in keys:
            if key not in value:
                continue
            exemptions=['!'+name for name in paths if any(
                not pattern.startswith('!') and fnmatch.fnmatchcase(name,pattern)
                for pattern in value[key]) and '!'+name not in value[key]]
            if exemptions:
                value[key]=[*value[key],*exemptions]
                changes.append({'source':label,'field':key,'added_exact_exemptions':exemptions})
    # Never silently move required production outside the repository source
    # roots. Such a task needs a reviewed source-scope change instead.
    for path in paths:
        roots=metadata.get('repo_src_dirs',config.get('repo_src_dirs',[]))
        if roots and not any(path.startswith(root.rstrip('/')+'/') or path==root.rstrip('/') for root in roots):
            raise ValueError('Required production file is outside snapshot source roots: '+path)
    if changes:
        metadata['sweflip_snapshot_contract']={'required_production_paths':paths,'changes':changes,
            'reason':'Final stage production changes must survive snapshot capture and residue pruning.'}
    return changes
