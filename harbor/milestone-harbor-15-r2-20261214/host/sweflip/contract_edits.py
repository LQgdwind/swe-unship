"""Apply exact proposal edits without regenerating already-correct artifacts."""
from copy import deepcopy
import hashlib
import json

from .contract_candidate import ContractCandidateRejected


def apply_contract_edits(spec,material,proposal):
    if 'edits' not in proposal:return proposal
    if 'spec' in proposal or 'material' in proposal:
        raise ContractCandidateRejected('Use exact edits or complete objects, not both')
    documents=deepcopy(dict(spec=spec,material=material));receipts=[]
    if not isinstance(proposal['edits'],list):
        raise ContractCandidateRejected('Contract edits must be an array')
    for index,edit in enumerate(proposal['edits']):
        document=edit.get('document');path=edit.get('path')
        if document not in documents or not isinstance(path,list):
            raise ContractCandidateRejected('Invalid contract edit target '+str(index))
        if not path and edit.get('text_replace'):
            raise ContractCandidateRejected('Document-root replacement requires exact old/new values')
        try:
            if path:
                parent=documents[document]
                for part in path[:-1]:parent=parent[part]
                key=path[-1]
            else:
                # Adding a formerly absent top-level key replaces the exact
                # complete document; immutable input evidence stays untouched.
                parent=documents;key=document
            before=parent[key]
        except (KeyError,IndexError,TypeError):
            raise ContractCandidateRejected('Contract edit path does not exist: '+str(path))
        old,new=edit.get('old'),edit.get('new')
        if edit.get('text_replace') is True:
            if not isinstance(before,str) or not isinstance(old,str) or not old or before.count(old)!=1 or not isinstance(new,str):
                raise ContractCandidateRejected('Contract text edit requires one exact unique anchor: '+str(path))
            after=before.replace(old,new,1)
        else:
            if before!=old:raise ContractCandidateRejected('Contract edit old value differs: '+str(path))
            after=new
        parent[key]=after
        def sha(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        receipts.append(dict(document=document,path=path,old_sha256=sha(before),new_sha256=sha(after)))
    return dict(proposal,spec=documents['spec'],material=documents['material'],applied_edit_receipts=receipts)


EDIT_PROTOCOL='''You may return exact edits instead of repeating complete spec/material:
{edits:[{document:"spec"|"material",path:[exact JSON object keys or array indexes],old:exact_existing_value,
new:replacement_value,text_replace:false}],resolutions:[...],unresolved:[...],pending_validation:[...]}.
For a string field, text_replace:true replaces one exact unique old substring by new, retaining the rest.
Every path must already exist. To add/remove an array element or object field, replace its existing parent
array/object with exact old/new values. An empty path replaces the complete named document, requiring its
exact complete old value; use it only when the existing parent is the document root. All edits apply in order to latest_candidate_to_repair (or the supplied
current spec/material in quality repair). No edits and complete objects together. Prefer minimal edits that
retain already-correct tests/requirements. This is proposed code only; normal independent gates still apply.'''
