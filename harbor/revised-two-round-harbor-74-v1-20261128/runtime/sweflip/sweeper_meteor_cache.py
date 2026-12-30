"""Retain the official image's unchanged ignored Meteor dependency caches."""
from .sweeper_original_network import OriginalNetworkRemote, applicable as network_applicable

PROFILE = 'wekan-191-original-meteor-dependency-cache'
CACHE_SETUP = '''for package in wekan-accounts-cas wekan-fullcalendar wekan-ldap; do
    cached="/opt/product-deps/packages/$package"
    target="/workspace/product/packages/$package"
    if test -f "$target/package.js" && test -d "$cached/.npm" &&
       cmp -s "$cached/package.js" "$target/package.js" && test ! -e "$target/.npm"; then
        cp -a "$cached/.npm" "$target/.npm" || exit "$?"
    fi
done
'''


def applicable(row):
    return row.get('id') == 'sweeper-191' and network_applicable(row)


class MeteorCacheRemote(OriginalNetworkRemote):
    def __init__(self, host, job, row, campaign):
        if not applicable(row):
            raise ValueError('Meteor cache recovery requires the measured pinned Wekan source pair')
        super().__init__(host, job, row, campaign)
        self.request['runtime_compatibility'] = dict(profile=PROFILE,
            dependencies_from_original_image=True, tracked_source_unchanged=True,
            package_declarations_must_match=True)

    def shell(self, args, timeout=120):
        if (len(args) > 3 and args[:3] == ['docker', 'exec', '-d']
                and isinstance(args[-1], str)
                and args[-1].startswith('cd /workspace/product && product-yarn start ')):
            args = [*args[:-1], CACHE_SETUP + args[-1]]
        return super().shell(args, timeout=timeout)
