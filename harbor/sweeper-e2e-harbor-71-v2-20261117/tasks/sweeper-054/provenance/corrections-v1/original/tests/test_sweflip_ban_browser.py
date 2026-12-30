from urllib.parse import urlencode, urlsplit, parse_qs
from collections import Counter
from sweflip_browser import browser_page, BASE_URL

ROOT = BASE_URL.rstrip('/')
DATE_ERROR = 'You entered an invalid expire date.'
FIELDS = ['form[username]', 'form[ip]', 'form[email]', 'form[message]', 'expire_after', 'expire_before']


def start(page):
    page.goto(ROOT + '/')
    page.get_by_role('link', name='Login', exact=True).click()
    page.locator('input[name="req_username"]').fill('owen.briggs')
    page.locator('input[name="req_password"]').fill('slateQuill5!')
    page.locator('input[name="login"]').click()
    try:
        page.get_by_role('link', name='Administration', exact=True).wait_for(state='visible')
    except Exception as exc:
        raise RuntimeError('Infrastructure: authenticated administration setup failed') from exc
    home(page)


def home(page):
    page.goto(ROOT + '/admin_bans.php')


def rows(page):
    result = []
    for tr in page.locator('table tbody tr').all():
        cells = tr.locator('td')
        if cells.count() == 7:
            result.append(tuple(c.inner_text().strip() for c in cells.all()))
    return result


def url(criteria=None, order='username', direction='ASC', p=1):
    args = {'find_ban': '', 'order_by': order, 'direction': direction, 'p': str(p)}
    args.update(criteria or {})
    return ROOT + '/admin_bans.php?' + urlencode(args)


def listing(page, criteria=None, order='username', direction='ASC', p=1):
    page.goto(url(criteria, order, direction, p))
    return rows(page)


def discover(page):
    data = listing(page)
    if not data:
        raise RuntimeError('Infrastructure: no usable baseline ban fixtures')
    seen = {page.url}
    while page.get_by_role('link', name='Next', exact=True).count():
        link = page.get_by_role('link', name='Next', exact=True).first
        link.click()
        if page.url in seen:
            raise RuntimeError('Infrastructure: fixture enumeration did not advance')
        seen.add(page.url)
        data += rows(page)
    if len(data) <= 50:
        raise RuntimeError('Infrastructure: pagination fixture requires more than 50 bans')
    return data


def witness(data):
    counts = [Counter(r[i] for r in data) for i in range(5)]
    for r in data:
        if r[3] == 'Never' and all(r[i] and counts[i][r[i]] == 1 for i in (0, 1, 2, 4)):
            return r
    raise RuntimeError('Infrastructure: unique permanent fixture unavailable')


def control(page, name):
    loc = page.locator('[name="' + name + '"]')
    assert loc.count() > 0, 'Retired historical criteria control missing: ' + name
    assert loc.first.is_visible(), 'Historical criteria control not visible: ' + name
    return loc.first


def search(page, criteria):
    home(page)
    for name, value in criteria.items():
        control(page, name).fill(value)
    page.locator('[name="find_ban"]').first.click()
    return rows(page)


def exact_history(page, field, index):
    start(page)
    data = discover(page)
    r = witness(data)
    got = search(page, {field: r[index]})
    assert got == [r], 'Historical exact criterion must isolate its complete matching row'
    assert any(other != r for other in data)


def wildcard(data):
    names = [r[0] for r in data]
    for name in names:
        for size in range(1, len(name)):
            prefix = name[:size]
            subset = [r for r in data if r[0].startswith(prefix)]
            if 2 <= len(subset) <= 50 and len(subset) < len(data):
                return prefix + '*', subset
    raise RuntimeError('Infrastructure: no discriminating wildcard fixture')


def compare(page, criteria, order='username', direction='ASC', p=1):
    expected = listing(page, order=order, direction=direction, p=p)
    if not expected:
        raise RuntimeError('Infrastructure: criteria-free comparison page is empty')
    got = listing(page, criteria, order, direction, p)
    assert got == expected, 'Retired criteria must leave complete visible rows and ordering unchanged'
    return expected


def test_h1_username():
    with browser_page() as page:
        exact_history(page, 'form[username]', 0)


def test_h2_ip():
    with browser_page() as page:
        exact_history(page, 'form[ip]', 2)


def test_h3_email():
    with browser_page() as page:
        exact_history(page, 'form[email]', 1)


def test_h4_message():
    with browser_page() as page:
        exact_history(page, 'form[message]', 4)


def test_h5_expire_after():
    with browser_page() as page:
        start(page)
        r = witness(discover(page))
        got = search(page, {'expire_after': '2000-01-01'})
        assert page.get_by_role('heading', name='Search Results', exact=True).count() > 0
        assert r not in got, 'Permanent bans historically do not satisfy an expiry lower bound'


def test_h6_expire_before():
    with browser_page() as page:
        start(page)
        r = witness(discover(page))
        got = search(page, {'expire_before': '2099-01-01'})
        assert page.get_by_role('heading', name='Search Results', exact=True).count() > 0
        assert r not in got, 'Permanent bans historically do not satisfy an expiry upper bound'


def test_h7_wildcard():
    with browser_page() as page:
        start(page)
        data = discover(page)
        pattern, expected = wildcard(data)
        got = search(page, {'form[username]': pattern})
        assert got == expected, 'Historical asterisk matching must return exactly its matching subset'


def test_h8_intersection():
    with browser_page() as page:
        start(page)
        data = discover(page)
        a = witness(data)
        b = next(r for r in data if r[0] != a[0] and r[2] != a[2])
        assert search(page, {'form[username]': a[0]}) == [a]
        ip_rows = search(page, {'form[ip]': b[2]})
        assert b in ip_rows and a not in ip_rows
        got = search(page, {'form[username]': a[0], 'form[ip]': b[2]})
        assert got == []
        assert page.get_by_text('No match', exact=True).is_visible()


def test_h9_date_validation():
    with browser_page() as page:
        start(page)
        discover(page)
        for field in ('expire_after', 'expire_before'):
            search(page, {field: 'not-a-date'})
            assert page.get_by_text(DATE_ERROR, exact=True).is_visible()
            assert rows(page) == []


def test_p1_default_pagination():
    with browser_page() as page:
        start(page)
        # Establish the complete stable record inventory through an independent,
        # retained explicit email ordering, not through the default under test.
        inventory = listing(page, order='email', direction='DESC')
        if not inventory:
            raise RuntimeError('Infrastructure: no browser-visible pagination inventory')
        seen = {page.url}
        while page.get_by_role('link', name='Next', exact=True).count():
            link = page.get_by_role('link', name='Next', exact=True).first
            assert link.is_visible()
            link.click()
            if page.url in seen:
                raise RuntimeError('Infrastructure: independent inventory enumeration did not advance')
            seen.add(page.url)
            portion = rows(page)
            if not portion:
                raise RuntimeError('Infrastructure: independent inventory page is empty')
            inventory += portion
        if len(inventory) <= 50:
            raise RuntimeError('Infrastructure: pagination fixture requires more than 50 bans')
        names = [r[0] for r in inventory]
        if len(set(names)) != len(names) or not all(names):
            raise RuntimeError('Infrastructure: pagination inventory requires unique nonempty usernames')
        expected = sorted(inventory, key=lambda r: r[0])
        home(page)
        assert page.locator('[name="order_by"]').input_value() == 'username', 'Fresh form must select Username by default'
        assert page.locator('[name="direction"]').input_value() == 'ASC', 'Fresh form must select Ascending by default'
        page.locator('[name="find_ban"]').first.click()
        first = rows(page)
        assert len(first) == 50
        assert first == expected[:50], 'Default page one must contain the complete expected first portion'
        link = page.get_by_role('link', name='2', exact=True).first
        assert link.is_visible()
        link.click()
        assert parse_qs(urlsplit(page.url).query).get('p') == ['2']
        second = rows(page)
        assert second == expected[50:100], 'Default page two must contain the complete next portion without omissions'
        assert second
        names1 = [r[0] for r in first]
        names2 = [r[0] for r in second]
        assert not set(names1).intersection(names2)
        assert names1 + names2 == sorted(names1 + names2)
        back = page.get_by_role('link', name='1', exact=True).first
        assert back.is_visible()
        back.click()
        assert rows(page) == first


def test_p2_ip_direction():
    with browser_page() as page:
        start(page)
        discover(page)
        home(page)
        options = page.locator('[name="order_by"] option')
        assert 'ip' in options.evaluate_all('(es) => es.map(e => e.value)')
        assert 'DESC' in page.locator('[name="direction"] option').evaluate_all('(es) => es.map(e => e.value)')
        page.locator('[name="order_by"]').select_option('ip')
        page.locator('[name="direction"]').select_option('ASC')
        page.locator('[name="find_ban"]').first.click()
        asc = rows(page)
        home(page)
        page.locator('[name="order_by"]').select_option('ip')
        page.locator('[name="direction"]').select_option('DESC')
        page.locator('[name="find_ban"]').first.click()
        desc = rows(page)
        assert asc and desc and asc != desc
        assert [r[2] for r in asc] == sorted(r[2] for r in asc)
        assert [r[2] for r in desc] == sorted((r[2] for r in desc), reverse=True)
        assert len(set(r[2] for r in asc + desc)) > 1


def editor(page):
    assert page.get_by_role('heading', name='Ban advanced settings', exact=True).is_visible()
    for field in ('ban_user', 'ban_ip', 'ban_email', 'ban_message', 'ban_expire', 'add_edit_ban'):
        assert page.locator('[name="' + field + '"]').is_visible()
    # Search guidance retirement must not remove the retained editor guidance.
    # Observe visible text without requiring a particular tab or container.
    guidance = (
        'The username to ban (case-insensitive).',
        'The IP address or IP-ranges you wish to ban (e.g. 150.11.110.1 or 150.11.110). Separate addresses with spaces. If an IP is entered already it is the last known IP of this user in the database.',
        'The email or email domain you wish to ban (e.g. someone@somewhere.com or somewhere.com). See "Allow banned email addresses" in Permissions for more info.',
        'A message that will be displayed to the banned user when he/she visits the board.',
        'The date when this ban should be automatically removed (format: yyyy-mm-dd). Leave blank to remove manually.',
        'You should be very careful when banning an IP-range because of the possibility of multiple users matching the same partial IP.',
    )
    for text in guidance:
        matches = page.get_by_text(text, exact=False)
        assert any(match.is_visible() for match in matches.all()), 'Retained editor guidance missing: ' + text


def test_p3_add_editor():
    with browser_page() as page:
        start(page)
        assert page.locator('[name="new_ban_user"]').is_visible()
        assert page.locator('[name="add_ban"]').is_visible()
        page.locator('[name="new_ban_user"]').fill('')
        page.locator('[name="add_ban"]').click()
        editor(page)
        home(page)
        assert page.locator('[name="add_ban"]').is_visible()


def test_p4_edit_population():
    with browser_page() as page:
        start(page)
        listing(page)
        data = rows(page)
        if not data:
            raise RuntimeError('Infrastructure: no edit fixture')
        r = next((r for r in data if all(r[i] for i in (0, 1, 2, 4))), None)
        if r is None:
            raise RuntimeError('Infrastructure: no fully populated edit fixture')
        tr = page.locator('table tbody tr').filter(has=page.get_by_text(r[0], exact=True))
        edit = tr.get_by_role('link', name='Edit', exact=True)
        assert edit.count() == 1 and edit.is_visible()
        edit.click()
        editor(page)
        for field, index in [('ban_user', 0), ('ban_ip', 2), ('ban_email', 1), ('ban_message', 4)]:
            assert page.locator('[name="' + field + '"]').input_value() == r[index]
        home(page)
        assert page.locator('[name="add_ban"]').is_visible()
