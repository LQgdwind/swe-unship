"""Logging-only PHP compatibility for one measured original source/runtime pair."""
from .sweeper_remote import SweeperRemote

PROFILE = 'monica-116-php-warnings-to-log'
PHP_PREFIX = ('mkdir -p /tmp/sweflip-php-ini && '
    'printf "display_errors=Off\\nlog_errors=On\\n" > /tmp/sweflip-php-ini/display.ini && '
    'export PHP_INI_SCAN_DIR=:/tmp/sweflip-php-ini && ')


def applicable(row):
    source = row.get('source_row', {})
    return (row.get('id') == 'sweeper-116' and row.get('repo') == 'https://github.com/monicahq/monica'
        and source.get('base_commit') == '180aedd11a3304055c77dcdd1abbf9d8c23efed1'
        and source.get('reference_commit') == 'f769c18d4617c3ef8997a69026708a17a626acff')


class MonicaLoggingRemote(SweeperRemote):
    def __init__(self, host, job, row, campaign):
        if not applicable(row):
            raise ValueError('PHP logging compatibility requires the measured pinned source pair')
        super().__init__(host, job, row, campaign)
        self.request['runtime_compatibility'] = dict(profile=PROFILE, display_errors=False,
            log_errors=True, source_and_dependencies_unchanged=True)

    def shell(self, args, timeout=120):
        if (len(args) > 3 and args[:3] == ['docker', 'exec', '-d']
                and isinstance(args[-1], str) and args[-1].startswith('cd /workspace/product && product-yarn start ')):
            args = [*args[:-1], PHP_PREFIX + args[-1]]
        return super().shell(args, timeout=timeout)


def sweeper_adapter(row):
    from .sweeper_archive_compat import applicable as archive_reader, ArchiveReaderRemote
    if archive_reader(row):
        return ArchiveReaderRemote
    from .sweeper_browser_cdn import applicable as browser_cdn, BrowserCdnRemote
    if browser_cdn(row):
        return BrowserCdnRemote
    from .sweeper_meteor_cache import applicable as meteor_cache, MeteorCacheRemote
    if meteor_cache(row):
        return MeteorCacheRemote
    from .sweeper_original_network import applicable as original_network, OriginalNetworkRemote
    if original_network(row):
        return OriginalNetworkRemote
    if row.get('id') == 'sweeper-162' and row.get('repo') == 'https://github.com/fossar/selfoss':
        from .sweeper_downloads import DownloadRemote
        return DownloadRemote
    return MonicaLoggingRemote if applicable(row) else SweeperRemote
