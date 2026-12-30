"""Capture exact pytest nodeids and distinguish collection/setup errors."""
import json
import os
from pathlib import Path
import subprocess
import pytest

events = []
collected = []


def subprocess_infrastructure_error(error):
    """Separate launching/timing out a probe from a product assertion failure."""
    nested = getattr(error, 'sweflip_infrastructure_error', None)
    if isinstance(nested, str) and nested.startswith('nested_runner_'):
        return nested
    if isinstance(error, subprocess.TimeoutExpired):
        return 'subprocess_timeout'
    if isinstance(error, ImportError):
        return 'python_import_failure'
    if isinstance(error, OSError):
        trace=error.__traceback__
        while trace is not None:
            code=trace.tb_frame.f_code
            if Path(code.co_filename).name=='subprocess.py' and code.co_name in {
                    '__init__','_execute_child','_posix_spawn'}:
                return 'subprocess_launch_failure'
            trace=trace.tb_next
    return None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item,call):
    outcome=yield
    report=outcome.get_result()
    if call.excinfo is not None:
        report.sweflip_infrastructure_error=subprocess_infrastructure_error(call.excinfo.value)


def pytest_collection_finish(session):
    collected.extend(item.nodeid for item in session.items)


def pytest_collection_modifyitems(session, config, items):
    root=os.environ.get('SWEFLIP_GENERATED_ROOT')
    if not root:return
    root=Path(root).resolve()
    for item in items:
        path=Path(str(item.path)).resolve()
        try:relative=path.relative_to(root).as_posix()
        except ValueError:continue
        _,separator,suffix=item.nodeid.partition('::')
        item._nodeid=relative+(separator+suffix if separator else '')


def pytest_runtest_logreport(report):
    events.append({"nodeid": report.nodeid, "when": report.when, "outcome": report.outcome,
                   "longrepr": str(report.longrepr) if report.failed else None,
                   "user_properties": list(getattr(report, 'user_properties', [])),
                   "infrastructure_error": getattr(report,'sweflip_infrastructure_error',None)})


def pytest_collectreport(report):
    if report.failed:
        events.append({"nodeid": report.nodeid, "when": "collection", "outcome": "failed", "longrepr": str(report.longrepr)})


def pytest_sessionfinish(session, exitstatus):
    path = Path(os.environ["SWEFLIP_CAPTURE"])
    body = json.dumps({"exitstatus": int(exitstatus), "collected": collected, "events": events}, indent=2)
    sessions = path.with_name(path.name + '.sessions')
    sessions.mkdir(exist_ok=True)
    (sessions / (str(os.getpid()) + '.json')).write_text(body, encoding='utf-8')
    path.write_text(body, encoding='utf-8')
