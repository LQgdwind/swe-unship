"""Persistent browser owner keeps official export attachments available."""
from .sweeper_remote import SweeperRemote


def applicable(row):
    if row.get('id') == 'sweeper-162' and row.get('repo') == 'https://github.com/fossar/selfoss':
        return True
    source = row.get('source_row', {})
    return (row.get('id') == 'sweeper-172'
            and row.get('repo') == 'https://github.com/Stirling-Tools/Stirling-PDF'
            and source.get('base_commit') == '1c1ead5d6243969f034e67d40d41bb44ceb0f033'
            and source.get('reference_commit') == 'b7da84d2579e17c4c492b1f0745a901e10fce215')

LAUNCH = '''import sys
from playwright.sync_api import sync_playwright
width,height=map(int,sys.argv[1].split(','))
p=sync_playwright().start()
context=p.chromium.launch_persistent_context('/tmp/sweflip-download-profile',
 executable_path='/usr/bin/chromium',headless=True,accept_downloads=True,
 viewport={'width':width,'height':height},
 args=['--no-sandbox','--disable-dev-shm-usage','--remote-debugging-port=9222'])
context.on('dialog',lambda dialog:None)
while True:context.pages[0].wait_for_timeout(1000)
'''


class DownloadRemote(SweeperRemote):
    def __init__(self, host, job, row, campaign):
        if not applicable(row):
            raise ValueError('Attachment recovery is limited to the measured original task')
        super().__init__(host, job, row, campaign)
        self.request['browser_attachment_transport'] = 'persistent-playwright-owner-accept-downloads'

    def shell(self, args, timeout=120):
        if (args[:3] == ['docker', 'run', '-d'] and '--entrypoint' in args
                and args[args.index('--entrypoint') + 1] == '/usr/bin/chromium'):
            index = args.index('--entrypoint')
            viewport = next(a.split('=', 1)[1] for a in args if a.startswith('--window-size='))
            args = args[:index] + ['--entrypoint', 'python3', args[index + 2], '-u', '-c', LAUNCH, viewport]
        return super().shell(args, timeout=timeout)
