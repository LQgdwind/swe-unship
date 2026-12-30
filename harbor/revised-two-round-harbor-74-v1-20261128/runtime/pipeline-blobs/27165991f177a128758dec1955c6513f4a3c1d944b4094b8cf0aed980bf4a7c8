"""Keep unattended construction subprocesses out of Windows terminal windows."""
import os
import subprocess


def install():
    if os.name != 'nt' or getattr(subprocess.Popen, '_sweflip_background', False):
        return
    original = subprocess.Popen

    class BackgroundPopen(original):
        _sweflip_background = True

        def __init__(self, *args, **kwargs):
            kwargs['creationflags'] = kwargs.get('creationflags', 0) | subprocess.CREATE_NO_WINDOW
            startup = kwargs.get('startupinfo') or subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = subprocess.SW_HIDE
            kwargs['startupinfo'] = startup
            super().__init__(*args, **kwargs)

    subprocess.Popen = BackgroundPopen
