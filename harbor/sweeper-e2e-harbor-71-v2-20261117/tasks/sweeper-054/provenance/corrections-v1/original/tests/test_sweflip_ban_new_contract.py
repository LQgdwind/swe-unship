from urllib.parse import urlsplit, parse_qs
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_ban_browser import start, home, rows, listing, discover, witness, wildcard, compare, DATE_ERROR, FIELDS


def later_page(page):
    data = listing(page, order='ip', direction='DESC', p=2)
    if not data:
        raise RuntimeError('Infrastructure: later-page comparison fixture is empty')
    if parse_qs(urlsplit(page.url).query).get('p') != ['2']:
        raise RuntimeError('Infrastructure: later-page fixture navigation failed')
    return data


def check_later(page, criteria):
    expected = later_page(page)
    got = listing(page, criteria, order='ip', direction='DESC', p=2)
    assert got == expected, 'Direct legacy page-two URL must ignore criteria with IP descending selected'
    assert parse_qs(urlsplit(page.url).query).get('p') == ['2']
    assert not page.get_by_text(DATE_ERROR, exact=True).count()
    return expected


def test_n1_form_retirement():
    with browser_page() as page:
        start(page)
        assert page.get_by_role('heading', name='Ban search', exact=True).is_visible()
        form = page.locator('form').filter(has=page.locator('[name="order_by"]'))
        assert form.count() == 1
        for field in FIELDS:
            assert form.locator('[name="' + field + '"]').count() == 0, 'Search criterion must be retired: ' + field
        text = form.inner_text().lower()
        assert 'wildcard' not in text and 'asterisk' not in text
        assert 'yyyy-mm-dd' not in text
        assert form.locator('[name="order_by"]').is_visible()
        assert form.locator('[name="direction"]').is_visible()
        assert form.locator('[name="find_ban"]').first.is_visible()
        form.locator('[name="find_ban"]').first.click()
        assert rows(page), 'Remaining browser form must open populated results'


def new_exact(page, field, index):
    start(page)
    data = discover(page)
    r = witness(data)
    # Exercise direct old URLs at a populated later page before the page-one check.
    # Choose a later-page row so the old exact filter cannot equal that whole page.
    late = later_page(page)
    chosen = next((item for item in late if item[index] and any(other[index] != item[index] for other in late)), None)
    if chosen is None:
        raise RuntimeError('Infrastructure: no discriminating later-page text witness')
    expected_late = check_later(page, {field: chosen[index]})
    assert any(other[index] != chosen[index] for other in expected_late)
    expected = compare(page, {field: r[index]})
    assert any(other[index] != r[index] for other in expected)


def test_n2_username_url():
    with browser_page() as page:
        new_exact(page, 'form[username]', 0)


def test_n3_ip_url():
    with browser_page() as page:
        new_exact(page, 'form[ip]', 2)


def test_n4_email_url():
    with browser_page() as page:
        new_exact(page, 'form[email]', 1)


def test_n5_message_url():
    with browser_page() as page:
        new_exact(page, 'form[message]', 4)


def test_n6_expiry_urls():
    with browser_page() as page:
        start(page)
        discover(page)
        late = later_page(page)
        if not any(r[3] == 'Never' for r in late):
            raise RuntimeError('Infrastructure: no permanent later-page expiry witness')
        for field, value in [('expire_after', '2000-01-01'), ('expire_before', '2099-01-01')]:
            expected_late = check_later(page, {field: value})
            assert any(r[3] == 'Never' for r in expected_late)
            expected = compare(page, {field: value})
            assert any(r[3] == 'Never' for r in expected)


def test_n7_invalid_expiry_urls():
    with browser_page() as page:
        start(page)
        discover(page)
        for field in ('expire_after', 'expire_before'):
            check_later(page, {field: 'not-a-date'})
            compare(page, {field: 'not-a-date'})
            assert not page.get_by_text(DATE_ERROR, exact=True).count()


def test_n8_patterns_intersection_pagination():
    with browser_page() as page:
        start(page)
        data = discover(page)
        pattern, subset = wildcard(data)
        a = witness(data)
        b = next(r for r in data if r[0] != a[0] and r[2] != a[2])
        late = later_page(page)
        # Derive a pattern that excludes at least one row of the later page.
        late_pattern = None
        for item in late:
            for size in range(1, len(item[0])):
                prefix = item[0][:size]
                matches = [r for r in data if r[0].startswith(prefix)]
                if 2 <= len(matches) <= 50 and any(not r[0].startswith(prefix) for r in late):
                    late_pattern = prefix + '*'
                    break
            if late_pattern is not None:
                break
        if late_pattern is None:
            raise RuntimeError('Infrastructure: no discriminating later-page wildcard fixture')
        check_later(page, {'form[username]': late_pattern})
        check_later(page, {'form[username]': a[0], 'form[ip]': b[2]})
        compare(page, {'form[username]': pattern}, 'ip')
        compare(page, {'form[username]': a[0], 'form[ip]': b[2]}, 'ip')
        link = page.get_by_role('link', name='2', exact=True).first
        assert link.count() and link.is_visible(), 'Unfiltered legacy URL must expose generated page two'
        link.click()
        assert parse_qs(urlsplit(page.url).query).get('p') == ['2']
        got = rows(page)
        expected = listing(page, order='ip', p=2)
        assert got == expected and got
