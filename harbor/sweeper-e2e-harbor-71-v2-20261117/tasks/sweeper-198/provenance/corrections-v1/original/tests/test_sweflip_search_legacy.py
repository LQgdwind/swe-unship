from urllib.parse import urljoin, urlsplit, parse_qs
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_support import setup, submit_old, records, navigate, active_search, membership, summary, sentence


def test_old_presentation():
    with browser_page() as page:
        setup(page)
        submit_old(page, 'yourlsblog')
        expect(page.locator('input[name=search]')).to_have_value('yourlsblog')
        expect(page.locator('#search_in')).to_have_value('keyword')
        expect(sentence(page)).to_have_text('Searching for yourlsblog in Short URL.')


def test_old_basic_narrowing():
    with browser_page() as page:
        setup(page)
        submit_old(page, 'yourlsblog')
        got = records(page)
        assert 'yourlsblog' in got
        assert 'ozh' not in got, 'Keyword search excludes a nonmatch'


def test_old_field_scope():
    with browser_page() as page:
        setup(page)
        submit_old(page, 'yourlsblog', 'keyword')
        assert 'yourlsblog' in records(page)
        submit_old(page, 'yourlsblog', 'url')
        assert 'yourlsblog' not in records(page), 'URL scope differs from keyword scope'


def test_old_wildcard():
    with browser_page() as page:
        setup(page)
        submit_old(page, 'yo*blog')
        assert 'yourlsblog' in records(page), 'Separated fragments match with an asterisk'
        assert 'ozh' not in records(page)
        submit_old(page, 'yoblog')
        assert 'yourlsblog' not in records(page), 'Uninterrupted fragments do not match'


def test_old_intersection():
    with browser_page() as page:
        setup(page)
        submit_old(page, 'yourls', limit=1)
        got = records(page)
        assert 'yourls' in got
        assert 'yourlsblog' not in got, 'Click threshold excludes a text match'
        assert 'ozh' not in got, 'Text search excludes a click-eligible nonmatch'


def test_old_subset_summary():
    with browser_page() as page:
        data = setup(page)
        threshold = max(v['clicks'] for v in data.values()) + 1
        subset = {k: v for k, v in data.items() if 'ozh' in k.lower()}
        if len(subset) == len(data) or sum(v['clicks'] for v in subset.values()) == sum(v['clicks'] for v in data.values()):
            raise RuntimeError('Infrastructure: summary fixture must discriminate both totals')
        navigate(page, search='ozh', search_in='keyword', click_filter='less', click_limit=threshold, perpage=10000)
        active_search(page)
        summary(page, 1, len(subset), len(subset), sum(v['clicks'] for v in subset.values()))


def test_old_search_pagination():
    with browser_page() as page:
        data = setup(page)
        matching = sorted(k for k in data if 'yourls' in k.lower())
        if len(matching) < 2 or len(matching) == len(data):
            raise RuntimeError('Infrastructure: pagination fixture unavailable')
        submit_old(page, 'yourls', perpage=1)
        membership(page, [matching[0]])
        link = page.locator('#pagination').get_by_role('link', name='2', exact=True)
        expect(link, 'Historical search page 2 exists').to_be_visible()
        href = urljoin(page.url, link.get_attribute('href'))
        assert parse_qs(urlsplit(href).query).get('search') == ['yourls']
        link.click()
        page.locator('#main_table').wait_for(state='visible')
        active_search(page)
        membership(page, [matching[1]])
        assert 'ozh' not in records(page)
        summary(page, 2, 2, len(matching), sum(data[k]['clicks'] for k in matching))
