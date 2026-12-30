"""Limit native host work without reserving a CPU slot during model reviews."""
from contextlib import contextmanager
from functools import wraps
from threading import local
from pathlib import Path
import json

from .api_capacity import api_slot


def limit_remote_host(remote, directory, slots=2):
    """Bind admission to remote operations; nested operations reuse their lease."""
    # A local campaign capacity override shares the same numbered OS leases;
    # existing workers holding the earlier slots remain mutually exclusive.
    capacity = Path(directory) / 'capacity.json'
    if capacity.exists():
        configured = json.loads(capacity.read_text(encoding='utf-8'))['slots']
        if type(configured) is not int or not 1 <= configured <= 4:
            raise ValueError('Native campaign host capacity must be between one and four')
        slots = configured
    state = local()

    @contextmanager
    def admitted():
        if getattr(state, 'depth', 0):
            state.depth += 1
            try:
                yield
            finally:
                state.depth -= 1
        else:
            with api_slot(directory, slots=slots, poll_interval=0.5):
                state.depth = 1
                try:
                    yield
                finally:
                    state.depth = 0

    def bounded(method):
        @wraps(method)
        def invoke(*args, **kwargs):
            with admitted():
                return method(*args, **kwargs)
        return invoke

    # sync may ask an independent model to approve assertion corrections.
    # Admit its actual shell operations, never its whole model-bearing body.
    for name in ('shell', 'execute'):
        setattr(remote, name, bounded(getattr(remote, name)))
    return remote
