"""Structural boundary for complete, ancillary-only specification revisions."""
from .contract_candidate import ContractCandidateRejected

SECTIONS=('01_task','02_changes','03_preserved','04_contract')


def _shape(value):
    if isinstance(value,dict):
        return dict(type='object',required=list(value),
                    properties={key:_shape(item) for key,item in value.items()})
    if isinstance(value,list):return dict(type='array',items={})
    if isinstance(value,str):return dict(type='string')
    if type(value)is bool:return dict(type='boolean')
    if type(value)is int:return dict(type='integer')
    return {}


def complete_spec_schema(current=None):
    current=current if isinstance(current,dict) else {}
    schema=_shape(current)
    schema.setdefault('properties',{})
    schema.setdefault('required',[])
    if 'sections' not in schema['required']:schema['required'].append('sections')
    sections=current.get('sections',{})
    schema['properties']['sections']=dict(type='object',required=list(SECTIONS),
        additionalProperties=False,properties={name:_shape(sections.get(name,{})) for name in SECTIONS})
    if current.get('format') is not None:
        schema['properties']['format']={'enum':[current['format']]}
    if current.get('format')=='sweflip.two_round.revision.v1' or 'round_revision' in current:
        if 'round_revision' not in schema['required']:schema['required'].append('round_revision')
        schema['properties']['round_revision']=_shape(current.get('round_revision',{}))
    return schema


def nullable_spec_schema(current=None):
    return {'anyOf':[{'type':'null'},complete_spec_schema(current)]}


def require_complete_spec_revision(revised,current):
    from .shell_repair_agent import schema_errors
    errors=schema_errors(revised,complete_spec_schema(current))
    if isinstance(revised,dict) and 'round_revision' in current and revised.get('round_revision')!=current['round_revision']:
        errors.append('$.round_revision must preserve the independently approved current phase plan')
    if errors:
        raise ContractCandidateRejected('Incomplete or altered critical spec revision: '+'; '.join(errors))
    return revised
