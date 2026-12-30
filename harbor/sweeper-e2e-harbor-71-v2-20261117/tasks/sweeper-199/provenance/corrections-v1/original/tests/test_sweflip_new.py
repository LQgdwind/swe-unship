from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_common import login, rows, panel, first_record, select_record, no_authoring, go, snapshot, witnesses


def test_new_no_create():
    with browser_page() as page:
        login(page)
        expect(rows(page).first).to_be_visible()
        expect(page.get_by_role('button', name='New Page', exact=True)).to_have_count(0)
        no_authoring(page)


def test_new_no_row_editor():
    with browser_page() as page:
        login(page)
        expect(rows(page).first).to_be_visible()
        expect(rows(page).get_by_role('button', name='Edit', exact=True)).to_have_count(0)
        no_authoring(page)


def test_new_no_summary_editor():
    with browser_page() as page:
        login(page)
        select_record(page, first_record(page))
        expect(panel(page)).to_contain_text('HTML Content:')
        expect(panel(page).get_by_role('button', name='Edit', exact=True)).to_have_count(0)
        no_authoring(page)


def test_new_no_delete():
    with browser_page() as page:
        login(page)
        select_record(page, first_record(page))
        expect(panel(page)).to_contain_text('HTML Content:')
        expect(panel(page).get_by_role('button', name='Delete', exact=True)).to_have_count(0)
        no_authoring(page)


def rejected_route(page, action, with_id):
    login(page)
    ids = list(dict.fromkeys(witnesses(page).values()))
    for rid in ids:
        before = snapshot(page, rid)
        suffix = '&ezID=' + rid if with_id else ''
        go(page, 'admin/index.php?cmd=ezpages&action=' + action + suffix)
        expect(page.locator('select[name=reset_ez_sort_order]'), 'Retired route must display ordinary list').to_be_visible()
        expect(rows(page).first).to_be_visible()
        no_authoring(page)
        expect(page.get_by_text('Are you sure you want to delete this page?', exact=True)).to_have_count(0)
        assert snapshot(page, rid) == before
        no_authoring(page)


def test_new_create_route():
    with browser_page() as page:
        rejected_route(page, 'new', False)


def test_new_edit_route():
    with browser_page() as page:
        rejected_route(page, 'new', True)


def test_new_delete_route():
    with browser_page() as page:
        rejected_route(page, 'delete', True)
