from urllib.parse import urlsplit, parse_qs
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_support import setup, navigate, membership, summary


def test_preserved_less_filter():
    with browser_page() as page:
        data = setup(page)
        page.locator('#click_filter').select_option('less')
        page.locator('input[name=click_limit]').fill('1')
        page.locator('#submit-sort').click()
        page.locator('#main_table').wait_for(state='visible')
        membership(page, {k for k, v in data.items() if v['clicks'] < 1})
        expect(page.locator('td.keyword').get_by_role('link', name='ozh', exact=True)).to_be_visible()
        expect(page.locator('td.keyword').get_by_role('link', name='yourls', exact=True)).to_be_visible()
        expect(page.locator('td.keyword').get_by_role('link', name='yourlsblog', exact=True)).to_have_count(0)


def test_preserved_click_order_limit():
    with browser_page() as page:
        data = setup(page)
        top = max(v['clicks'] for v in data.values())
        highest = [k for k, v in data.items() if v['clicks'] == top]
        if len(highest) != 1:
            raise RuntimeError('Infrastructure: unique highest-click fixture required')
        page.locator('#sort_by').select_option('clicks')
        page.locator('#sort_order').select_option('desc')
        page.locator('input[name=perpage]').fill('1')
        page.locator('#submit-sort').click()
        page.locator('#main_table').wait_for(state='visible')
        expect(page.locator('#sort_by')).to_have_value('clicks')
        expect(page.locator('#sort_order')).to_have_value('desc')
        expect(page.locator('input[name=perpage]')).to_have_value('1')
        membership(page, highest)


def test_preserved_ordinary_pagination():
    with browser_page() as page:
        data = setup(page)
        ordered = sorted(data)
        navigate(page, sort_by='keyword', sort_order='asc', perpage=1)
        membership(page, [ordered[0]])
        summary(page, 1, 1, len(data))
        link = page.locator('#pagination').get_by_role('link', name='2', exact=True)
        expect(link).to_be_visible()
        link.click()
        page.locator('#main_table').wait_for(state='visible')
        membership(page, [ordered[1]])
        summary(page, 2, 2, len(data))


def test_preserved_clear():
    with browser_page() as page:
        data = setup(page)
        # The established fixture must fit the default page so Clear can be
        # observed directly, without a subsequent form submission.
        navigate(page)
        default_capacity = int(page.locator('input[name=perpage]').input_value())
        if len(data) > default_capacity:
            raise RuntimeError('Infrastructure: Clear fixture exceeds default page capacity')
        membership(page, data)
        navigate(page, click_filter='more', click_limit=1, perpage=10000)
        eligible = {k for k, v in data.items() if v['clicks'] > 1}
        membership(page, eligible)
        assert eligible != set(data)
        expect(page.locator('#submit-clear-filter')).to_be_visible()
        page.locator('#submit-clear-filter').click()
        page.locator('#main_table').wait_for(state='visible')
        query = parse_qs(urlsplit(page.url).query, keep_blank_values=True)
        assert not query.get('click_limit', [''])[0], 'Clear removes active click restriction'
        membership(page, data)
