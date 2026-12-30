"""Use the official product network for a measured DNS-dependent startup."""
from .sweeper_remote import SweeperRemote


def applicable(row):
    source = row.get('source_row', {})
    pins = {
        'sweeper-059': ('https://github.com/FOSSBilling/FOSSBilling',
            '28d71f9e2ea1dadbb7033fff75e7dd8120e0c658', 'a7e545db30ebe1ac6dcaacb01395e0da68c34195'),
        'sweeper-169': ('https://github.com/SolidInvoice/SolidInvoice',
            '6fc370496f75bc02631ef802eaa4ad254ad34dd7', '8a92cb86100391b9e5fe924bb48433f220e603cb'),
        'sweeper-069': ('https://github.com/go-gitea/gitea',
            'c337ff0ec70618ef2ead7850f90ab2a8458db192', '681ae6aa42813917296dedebfc8777dd939f4025'),
        'sweeper-132': ('https://github.com/osTicket/osTicket',
            '7283ac813f6016ee4e636617173b24ecc5eef117', '902b5d3513fcf25eacfe28240dddf49c1ffe8bcb'),
        'sweeper-189': ('https://github.com/muety/wakapi',
            '2493da214f2ea7942dd75b54e849d42239524161', '957db683207b6119a490e8b2d6214bf6c2bfe364'),
        'sweeper-188': ('https://github.com/go-vikunja/vikunja',
            '3c048223c35d83c47472df60eedede0d1e8ff08c', 'fa6e1f8e4934dc2d532791872685d0338f4fc5b4'),
        'sweeper-191': ('https://github.com/wekan/wekan',
            'c11aa2a194acb113dedcdbce3c5b34ade15601f9', '37142f3bb9f4f10a3049a9837456c0753e6e329a'),
        'sweeper-082': ('https://github.com/idurar/idurar-erp-crm',
            '741c7063d9003d42e18fba78f052f494f280923c', '0ac17e8fc2a0cb0b5b7aa05b00c174ee79d7cebd'),
        'sweeper-138': ('https://github.com/CE-PhoenixCart/PhoenixCart',
            'ab937a2f765ee561cba30d2099b891840dcef1d3', '515de986749fc6df6783d7ba9c86cd8f84d1fe8c'),
        'sweeper-077': ('https://github.com/ajnart/homarr',
            '4933b4f60d053b1afb23b6d727abb942257779cf', '02249d20c2578edaea3eaea1507ec8e854433886'),
    }
    return pins.get(row.get('id')) == (row.get('repo'), source.get('base_commit'),
                                     source.get('reference_commit'))


class OriginalNetworkRemote(SweeperRemote):
    def __init__(self, host, job, row, campaign):
        if not applicable(row):
            raise ValueError('Original network recovery requires the measured pinned source pair')
        super().__init__(host, job, row, campaign)
        self.request['product_network_transport'] = 'official-docker-bridge-dns'
        if row['id'] in {'sweeper-069', 'sweeper-169'}:
            self.request['product_proxy_transport'] = 'official-all-proxy-for-icon-service'
        if row['id'] == 'sweeper-191':
            self.request['product_proxy_transport'] = 'official-npm-proxy-for-pinned-dependencies'

    def shell(self, args, timeout=120):
        if args[:3] == ['docker', 'run', '-d'] and '--name' in args:
            name = args[args.index('--name') + 1]
            if (name.startswith(('niufang-sweflip-product-sweeper-059-',
                                 'niufang-sweflip-product-sweeper-169-',
                                 'niufang-sweflip-product-sweeper-069-',
                                 'niufang-sweflip-product-sweeper-132-',
                                 'niufang-sweflip-product-sweeper-189-',
                                 'niufang-sweflip-product-sweeper-188-',
                                 'niufang-sweflip-product-sweeper-191-',
                                 'niufang-sweflip-product-sweeper-082-',
                                 'niufang-sweflip-product-sweeper-138-',
                                 'niufang-sweflip-product-sweeper-077-'))
                    and '-browser-' not in name and not name.endswith('-port-bridge')
                    and '--network' in args and args[args.index('--network') + 1] == 'none'):
                args = list(args)
                args[args.index('--network') + 1] = 'bridge'
                if name.startswith('niufang-sweflip-product-sweeper-169-'):
                    # The official product launcher forwards ALL_PROXY; its
                    # startup clears only HTTP_PROXY/http_proxy/HTTPS_PROXY.
                    index = args.index('--network')
                    args[index:index] = ['-e', 'ALL_PROXY=http://10.0.0.4:3128',
                                        '-e', 'all_proxy=http://10.0.0.4:3128',
                                        '-e', 'NO_PROXY=127.0.0.1,localhost,::1',
                                        '-e', 'no_proxy=127.0.0.1,localhost,::1']
                if name.startswith('niufang-sweflip-product-sweeper-069-'):
                    index = args.index('--network')
                    args[index:index] = ['-e', 'http_proxy=http://10.0.0.4:3128',
                        '-e', 'https_proxy=http://10.0.0.4:3128',
                        '-e', 'HTTP_PROXY=http://10.0.0.4:3128',
                        '-e', 'HTTPS_PROXY=http://10.0.0.4:3128',
                        '-e', 'NO_PROXY=127.0.0.1,localhost,::1',
                        '-e', 'no_proxy=127.0.0.1,localhost,::1']
                if name.startswith('niufang-sweflip-product-sweeper-191-'):
                    # Official product.sh forwards these npm settings; the
                    # immutable product-yarn launcher clears HTTP_PROXY only.
                    index = args.index('--network')
                    args[index:index] = ['-e', 'npm_config_proxy=http://10.0.0.4:3128',
                        '-e', 'npm_config_http_proxy=http://10.0.0.4:3128',
                        '-e', 'npm_config_https_proxy=http://10.0.0.4:3128',
                        '-e', 'NO_PROXY=127.0.0.1,localhost,::1',
                        '-e', 'no_proxy=127.0.0.1,localhost,::1']
        return super().shell(args, timeout=timeout)
