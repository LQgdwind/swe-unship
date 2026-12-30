"""Route original external browser assets through the CPU host egress proxy."""
from .sweeper_original_network import OriginalNetworkRemote, applicable as network_applicable

PROFILE = 'phoenix-138-browser-cdn-proxy'
CHROMIUM_CONFIG = '''mkdir -p /etc/chromium.d &&
printf '%s\n' 'CHROMIUM_FLAGS="$CHROMIUM_FLAGS --proxy-server=http://10.0.0.4:3128 --proxy-bypass-list=127.0.0.1;localhost;[::1]"' > /etc/chromium.d/sweflip-original-cdn &&
exec "$@"
'''


def applicable(row):
    return row.get('id') == 'sweeper-138' and network_applicable(row)


class BrowserCdnRemote(OriginalNetworkRemote):
    def __init__(self, host, job, row, campaign):
        if not applicable(row):
            raise ValueError('Browser CDN recovery requires the measured pinned Phoenix source pair')
        super().__init__(host, job, row, campaign)
        self.request['browser_asset_transport'] = PROFILE

    def shell(self, args, timeout=120):
        if (args[:2] == ['docker', 'run'] and '--entrypoint' in args and '--name' in args):
            name = args[args.index('--name') + 1]
            index = args.index('--entrypoint')
            executable = args[index + 1]
            if (name.startswith('niufang-sweflip-product-sweeper-138-')
                    and ('-browser-' in name or name.endswith('-probes'))
                    and executable in {'/usr/bin/chromium', 'python3'}):
                args = [*args[:index], '--entrypoint', 'bash', args[index + 2],
                    '-c', CHROMIUM_CONFIG, 'sweflip-browser-cdn', executable, *args[index + 3:]]
        return super().shell(args, timeout=timeout)
