"""Unapplied reference-correction proposal for an explicit original APScheduler rule."""
import ast
import hashlib


NUMERIC_WEEKDAY_BLOCK = '''        # Convert numeric weekday expressions into textual ones
        match = RangeExpression.value_re.match(expr)
        if match:
            groups = match.groups()
            first = int(groups[0]) - 1
            first = 6 if first < 0 else first
            if groups[1]:
                last = int(groups[1]) - 1
                last = 6 if last < 0 else last
            else:
                last = first

            expr = f"{WEEKDAYS[first]}-{WEEKDAYS[last]}"

'''


def weekday_reference_proposal(source):
    replacements=[dict(old='    "day_of_week": 7,',new='    "day_of_week": 6,'),
        dict(old=NUMERIC_WEEKDAY_BLOCK,new='')]
    fixed=source
    for patch in replacements:
        if fixed.count(patch['old'])!=1:
            raise ValueError('Reference correction anchor is not unique')
        fixed=fixed.replace(patch['old'],patch['new'],1)
    ast.parse(fixed)
    return dict(path='src/apscheduler/triggers/cron/fields.py',replacements=replacements,
        original_sha256=hashlib.sha256(source.encode()).hexdigest(),
        corrected_sha256=hashlib.sha256(fixed.encode()).hexdigest(),corrected_source=fixed,
        rationale='Numeric weekday values are already expressed in datetime.weekday Monday=0 coordinates. Let the existing RangeExpression handle numeric scalars/ranges/steps directly; retain existing named-weekday handling. Limit numeric weekday domain to 0..6 so impossible numeric 7 is rejected rather than searched indefinitely.',
        changes_existing_baseline_completion=True,applied_to_immutable_baseline=False,
        requires_explicit_protocol_authorization=True)


WEEKDAY_VALIDATION=r'''import hashlib,json,pathlib,shutil,sys
from datetime import datetime,timezone
request=json.loads(sys.argv[1]);original=pathlib.Path('/app/src/apscheduler/triggers/cron/fields.py')
before=hashlib.sha256(original.read_bytes()).hexdigest()
shutil.copytree('/app/src','/probe/src')
target=pathlib.Path('/probe/src/apscheduler/triggers/cron/fields.py');text=target.read_text()
for patch in request['replacements']:
 if text.count(patch['old'])!=1:raise AssertionError('Patch anchor mismatch')
 text=text.replace(patch['old'],patch['new'],1)
target.write_text(text)
sys.path.insert(0,'/probe/src')
from apscheduler.triggers.cron import CronTrigger
start=datetime(2024,1,1,tzinfo=timezone.utc)
fields=dict(year='*',month='*',day='*',week='*',hour=9,minute=0,second=0,start_time=start,end_time=None,timezone=timezone.utc)
rows=[]
for value,weekdays in [(0,[0]),(1,[1]),(6,[6]),('0',[0]),('1',[1]),('6',[6]),
 ('0-4',[0,1,2,3,4,0]),('0-6/2',[0,2,4,6,0]),('*/2',[0,2,4,6,0]),
 ('mon',[0]),('sun',[6]),('mon-fri',[0,1,2,3,4,0]),('mon,wed',[0,2,0,2])]:
 trigger=CronTrigger(**dict(fields,day_of_week=value));actual=[trigger.next() for _ in weekdays]
 assert [dt.weekday() for dt in actual]==weekdays,(value,actual,weekdays)
 assert all(dt.hour==9 and dt.minute==0 for dt in actual)
 rows.append(dict(api='constructor',value=value,weekdays=weekdays,times=[dt.isoformat() for dt in actual],passed=True))
for token,weekdays in [('0',[0]),('1',[1]),('6',[6]),('0-4',[0,1,2,3,4,0]),
 ('0-6/2',[0,2,4,6,0]),('*/2',[0,2,4,6,0]),('mon',[0]),('sun',[6])]:
 trigger=CronTrigger.from_crontab('0 9 * * '+token,start_time=start,end_time=None,timezone=timezone.utc)
 actual=[trigger.next() for _ in weekdays]
 assert [dt.weekday() for dt in actual]==weekdays,(token,actual,weekdays)
 rows.append(dict(api='from_crontab',value=token,weekdays=weekdays,times=[dt.isoformat() for dt in actual],passed=True))
for value in [7,'7','0-7']:
 try:CronTrigger(**dict(fields,day_of_week=value))
 except ValueError:rows.append(dict(api='invalid_numeric_constructor',value=value,passed=True))
 else:raise AssertionError('Out-of-domain weekday was accepted')
after=hashlib.sha256(original.read_bytes()).hexdigest();assert before==after
print(json.dumps(dict(records=rows,original_source_sha256_before=before,original_source_sha256_after=after,
 corrected_source_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),original_baseline_unchanged=True,
 all_cases_passed=True,temporary_copy_only=True)))
'''
