"""Capture exact pytest nodeids and distinguish collection/setup errors."""
import json
import os
from pathlib import Path

events = []
collected = []


def pytest_collection_finish(session):
    collected.extend(item.nodeid for item in session.items)


def pytest_runtest_logreport(report):
    events.append({"nodeid": report.nodeid, "when": report.when, "outcome": report.outcome,
                   "longrepr": str(report.longrepr) if report.failed else None})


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
