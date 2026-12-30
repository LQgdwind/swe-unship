from urllib.parse import urljoin
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_support import setup, navigate, records, membership, summary, sentence, clean_url


def test_new_controls_removed():
    with browser_page() as page:
        setup(page)
        expect(page.locator('#filter_form input[name=search]')).to_have_count(0)
        expect(page.locator('#filter_form select[name=search_in]')).to_have_count(0)
        expect(page.locator('#submit-sort')).to_be_visible()


def test_new_ordinary_and_split_urls():
    with browser_page() as page:
        data = setup(page)
        navigate(page, search='yourlsblog', search_in='keyword', perpage=10000)
        membership(page, data)
        expect(sentence(page)).to_have_count(0)
        navigate(page, route='index.php', perpage=10000)
        membership(page, data)
        navigate(page, route='index.php', search_protocol='https:', search_slashes='//', search='blog.yourls.org/', search_in='url', perpage=10000)
        membership(page, data)
        expect(sentence(page)).to_have_count(0)


def test_new_scopes_ignored():
    with browser_page() as page:
        data = setup(page)
        navigate(page, route='index.php', search='yourlsblog', search_in='url', perpage=10000)
        membership(page, data)
        navigate(page, route='index.php', search='yourlsblog', search_in='keyword', perpage=10000)
        membership(page, data)


def test_new_wildcard_ignored():
    with browser_page() as page:
        data = setup(page)
        navigate(page, search='yo*blog', search_in='keyword', perpage=10000)
        membership(page, data)
        assert {'ozh', 'yourlsblog'} <= set(records(page))


def test_new_click_only_selection():
    with browser_page() as page:
        data = setup(page)
        navigate(page, search='yourls', search_in='keyword', click_filter='less', click_limit=1, perpage=10000)
        membership(page, {k for k, v in data.items() if v['clicks'] < 1})
        assert {'yourls', 'ozh'} <= set(records(page))
        assert 'yourlsblog' not in records(page)


def test_new_summary_ignores_search():
    with browser_page() as page:
        data = setup(page)
        threshold = max(v['clicks'] for v in data.values()) + 1
        navigate(page, search='ozh', search_in='keyword', click_filter='less', click_limit=threshold, perpage=10000)
        summary(page, 1, len(data), len(data), sum(v['clicks'] for v in data.values()))
        expect(sentence(page)).to_have_count(0)


def test_new_pagination_drops_search():
    with browser_page() as page:
        data = setup(page)
        ordered = sorted(data)
        nonmatches = [(i + 1, k) for i, k in enumerate(ordered) if i > 0 and 'yourlsblog' not in k.lower()]
        if not nonmatches:
            raise RuntimeError('Infrastructure: no nonmatching later page')
        number, keyword = nonmatches[0]
        # All four nonempty retired values reconstruct the historical keyword search.
        navigate(page, route='index.php', search_protocol='your', search_slashes='ls', search='blog', search_in='keyword', sort_by='keyword', sort_order='asc', perpage=1)
        link = page.locator('#pagination').get_by_role('link', name=str(number), exact=True)
        expect(link, 'Pagination includes formerly excluded records').to_be_visible()
        clean_url(urljoin(page.url, link.get_attribute('href')))
        link.click()
        page.locator('#main_table').wait_for(state='visible')
        membership(page, [keyword])
        summary(page, number, number, len(data))
        clean_url(page.url)


def test_new_form_drops_search():
    with browser_page() as page:
        data = setup(page)
        # Nonempty split fragments reconstruct 'yourls' on the historical implementation.
        navigate(page, search='ls', search_in='keyword', search_protocol='yo', search_slashes='ur', perpage=10000)
        page.locator('#click_filter').select_option('less')
        page.locator('input[name=click_limit]').fill('1')
        page.locator('#sort_by').select_option('keyword')
        page.locator('#sort_order').select_option('asc')
        page.locator('#submit-sort').click()
        page.locator('#main_table').wait_for(state='visible')
        expected = {k for k, v in data.items() if v['clicks'] < 1}
        membership(page, expected)
        assert list(records(page)) == sorted(expected)
        clean_url(page.url)
