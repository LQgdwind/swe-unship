"""Cross-process admission limits for local campaign model requests."""
from contextlib import contextmanager
import os
from pathlib import Path
import random
import time


@contextmanager
def api_slot(directory=None, slots=12, start=0, exclude=(), poll_interval=None):
    if not 0 <= start < slots:
        raise ValueError('Admission range must contain at least one slot')
    available = [index for index in range(start, slots) if index not in exclude]
    if not available:
        raise ValueError('Admission range must contain at least one nonexcluded slot')
    directory = Path(directory) if directory is not None else Path(__file__).resolve().parents[1] / 'work/api-leases'
    directory.mkdir(parents=True, exist_ok=True)
    held = None
    while held is None:
        for index in random.sample(available, len(available)):
            handle = (directory / f'slot-{index}.lock').open('a+b')
            handle.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                handle.close()
                continue
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b'0')
                handle.flush()
            held = handle
            break
        if held is None:
            time.sleep(1 + random.random() if poll_interval is None else poll_interval)
    try:
        yield
    finally:
        held.close()
