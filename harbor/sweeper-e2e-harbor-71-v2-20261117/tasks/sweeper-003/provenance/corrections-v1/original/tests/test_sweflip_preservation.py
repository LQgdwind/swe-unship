from urllib.parse import urlsplit, parse_qsl
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_support import browse, ALPHA, BETA


def test_existing_record_edit_navigation():
    with browser_page() as page:
        clean, column = browse(page)
        table = dict(parse_qsl(urlsplit(clean).query))['select']
        row = page.locator('#table tbody tr').filter(has_text=ALPHA)
        row.get_by_role('link', name='edit', exact=True).click()
        assert dict(parse_qsl(urlsplit(page.url).query)).get('edit') == table
        expect(page.get_by_role('heading', name='Edit: Products', exact=True)).to_be_visible()
        expect(page.locator('#form')).to_be_visible()
        expect(page.get_by_role('button', name='Save', exact=True)).to_be_visible()
        controls = page.locator('#form input[name^="fields["]:visible, #form textarea[name^="fields["]:visible')
        assert ALPHA in [controls.nth(i).input_value() for i in range(controls.count())]


def test_new_item_insert_navigation():
    with browser_page() as page:
        clean, column = browse(page)
        table = dict(parse_qsl(urlsplit(clean).query))['select']
        page.get_by_role('link', name='New item', exact=True).click()
        assert dict(parse_qsl(urlsplit(page.url).query)).get('edit') == table
        expect(page.get_by_role('heading', name='Insert: Products', exact=True)).to_be_visible()
        expect(page.locator('#form')).to_be_visible()
        expect(page.locator('#form [name^="fields["]:visible').first).to_be_visible()
        expect(page.get_by_role('button', name='Save', exact=True)).to_be_visible()


def test_heading_sort_changes_visible_order():
    with browser_page() as page:
        clean, column = browse(page)
        headers = page.locator('#table thead th').filter(has=page.locator('a')).all()
        target = next(h for h in headers if dict(parse_qsl(urlsplit(h.locator('a').first.get_attribute('href')).query)).get('order[0]') == column)
        expect(target).to_have_attribute('aria-sort', 'ascending')
        before = [r.strip() for r in page.locator('#table tbody tr').all_text_contents()]
        assert len(before) == 2 and ALPHA in ''.join(before) and BETA in ''.join(before)
        target.locator('a').first.click()
        expect(page.locator('#table thead th[aria-sort="descending"]')).to_have_count(1)
        after = [r.strip() for r in page.locator('#table tbody tr').all_text_contents()]
        assert after == list(reversed(before))


def test_limit_selector_retains_one_hundred():
    with browser_page() as page:
        browse(page)
        limit = page.locator('select[name="limit"]')
        expect(limit.get_by_role('option', name='50', exact=True)).to_have_count(1)
        expect(limit.get_by_role('option', name='100', exact=True)).to_have_count(1)
        limit.select_option(label='50')
        page.get_by_role('button', name='Select', exact=True).click()
        expect(page.locator('select[name="limit"]')).to_have_value('50')
        page.locator('select[name="limit"]').select_option(label='100')
        page.get_by_role('button', name='Select', exact=True).click()
        expect(page.locator('select[name="limit"]')).to_have_value('100')
        expect(page.locator('#table').get_by_text(ALPHA, exact=True)).to_be_visible()
        expect(page.locator('#table').get_by_text(BETA, exact=True)).to_be_visible()
