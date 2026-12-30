"""Keep existing builders alive when replacing a repair coordinator."""
import ctypes
import json
import os
from pathlib import Path


def adoptions(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig')) if path else []


def wait_for_child(record):
    if os.name != 'nt':
        raise RuntimeError('Coordinator handoff currently requires Windows')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x00100000, False, record['pid'])
    if not handle:
        if ctypes.get_last_error() == 87:
            return
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        while True:
            result = kernel.WaitForSingleObject(handle, 20000)
            if result == 0:
                return
            if result != 258:
                raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(handle)


def lanes(rows, active, workers, first_slot):
    """An inherited child occupies a lane until completion, before new work."""
    by_id = {row['id']: row for row in rows}
    active_ids = [item['id'] for item in active if item['id'] in by_id]
    if len(active_ids) != len(set(active_ids)) or len(active_ids) > workers:
        raise ValueError('Inherited children exceed available lanes or duplicate a task')
    groups = [[] for _ in range(workers)]
    for index, task in enumerate(active_ids):
        groups[index].append(by_id[task])
    remaining = [row for row in rows if row['id'] not in set(active_ids)]
    for index, row in enumerate(remaining):
        groups[index % workers].append(row)
    return [(group, first_slot + index) for index, group in enumerate(groups) if group]
