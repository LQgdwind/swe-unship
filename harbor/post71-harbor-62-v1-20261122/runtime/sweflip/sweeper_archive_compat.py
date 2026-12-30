"""Use the host archive reader only while assembling one original image.

The original image's tar/glibc combination cannot open nested archive paths on
the measured host kernel. This changes no product executable or source bytes.
"""
from .sweeper_downloads import DownloadRemote


PROFILE = 'stirling-172-construction-archive-reader'


def applicable(row):
    source = row.get('source_row', {})
    return (row.get('id') == 'sweeper-172'
            and row.get('repo') == 'https://github.com/Stirling-Tools/Stirling-PDF'
            and source.get('base_commit') == '1c1ead5d6243969f034e67d40d41bb44ceb0f033'
            and source.get('reference_commit') == 'b7da84d2579e17c4c492b1f0745a901e10fce215')


class ArchiveReaderRemote(DownloadRemote):
    def __init__(self, host, job, row, campaign):
        if not applicable(row):
            raise ValueError('Archive reader compatibility requires the measured source pair')
        super().__init__(host, job, row, campaign)
        self.request['construction_archive_transport'] = PROFILE

    def shell(self, args, timeout=120):
        if (args[:2] == ['docker', 'run'] and '--name' in args
                and args[args.index('--name') + 1].startswith('niufang-sweflip-reference-sweeper-172-')
                and isinstance(args[-1], str) and 'tar -xzf /construction/' in args[-1]):
            # The tool is a read-only construction mount, absent from the
            # committed image and every product/browser execution container.
            args = [*args[:2], '--mount',
                    'type=bind,src=/usr/bin/tar,dst=/tmp/sweflip-compatible-tar,readonly',
                    *args[2:-1], args[-1].replace('tar -xzf /construction/',
                                                '/tmp/sweflip-compatible-tar -xzf /construction/')]
        return super().shell(args, timeout=timeout)
