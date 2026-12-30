import re
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_common import FLAGS, login, loaded, rows, first_record, row_id, select_record, snapshot, witnesses, restored_route_snapshot, click_navigation, page_numbers, select_number


def status_form(page, rid, flag):
    return row_id(page, rid).locator('form').filter(has=page.locator('input[name=fieldName][value="' + flag + '"]'))


def indicators(page, rid):
    result = {}
    for flag in FLAGS:
        icon = status_form(page, rid, flag).locator('button i')
        expect(icon).to_be_visible()
        classes = icon.get_attribute('class').split()
        assert ('txt-status-on' in classes) != ('txt-status-off' in classes)
        result[flag] = 'txt-status-on' in classes
    return result


def toggle_preserved(flag):
    with browser_page() as page:
        login(page)
        rid = first_record(page)
        select_record(page, rid)
        before = indicators(page, rid)
        control = status_form(page, rid, flag).locator('button')
        expect(control).to_be_visible()
        click_navigation(page, control)
        loaded(page)
        page.reload()
        loaded(page)
        after = indicators(page, rid)
        try:
            expected = dict(before)
            expected[flag] = not before[flag]
            assert after == expected
        finally:
            if after[flag] != before[flag]:
                click_navigation(page, status_form(page, rid, flag).locator('button'))
                loaded(page)
                page.reload()
                loaded(page)
        assert indicators(page, rid) == before


def test_keep_window():
    toggle_preserved('page_open_new_window')


def test_keep_sidebox():
    toggle_preserved('status_sidebox')


def test_keep_footer():
    toggle_preserved('status_footer')


def test_keep_mobile():
    toggle_preserved('status_mobile')


def test_keep_visible():
    toggle_preserved('status_visible')


def test_keep_toc():
    toggle_preserved('status_toc')


def test_keep_inspection():
    with browser_page() as page:
        login(page)
        for kind, rid in witnesses(page).items():
            before = snapshot(page, rid)
            text = before[2]
            if kind == 'external':
                value = text.split('External Link URL:', 1)[1].split('HTML Content:', 1)[0].strip()
                assert value and value != '--none--'
            elif kind == 'internal':
                value = text.split('Internal Link URL:', 1)[1].split('External Link URL:', 1)[0].strip()
                assert value and value != '--none--'
            else:
                assert text.split('HTML Content:', 1)[1].strip()
            page.reload()
            loaded(page)
            assert snapshot(page, rid) == before


def test_keep_display_order():
    with browser_page() as page:
        login(page)
        control = page.locator('select[name=reset_ez_sort_order]')
        choices = control.locator('option').all_text_contents()
        for choice in ['Chapter/TOC', 'Header', 'Sidebox', 'Footer', 'Mobile', 'Page Title', 'Page ID, Title']:
            assert choice in choices
        with page.expect_navigation(wait_until='load'):
            control.select_option(label='Header')
        loaded(page)
        tie_seen = False
        for number in page_numbers(page):
            select_number(page, number)
            values = []
            for row in rows(page).all():
                values.append((int(row.locator('td').nth(3).inner_text().strip()), row.locator('td').nth(1).inner_text().strip()))
            assert [v[0] for v in values] == sorted(v[0] for v in values)
            for order in set(v[0] for v in values):
                tied = [title for n, title in values if n == order and re.fullmatch(r'[A-Za-z ]+', title)]
                if len(tied) >= 2:
                    tie_seen = True
                    assert tied == sorted(tied, key=str.casefold)
        if not tie_seen:
            raise RuntimeError('Infrastructure: suitable existing title-order tie unavailable')
        page.reload()
        loaded(page)
        expect(control.locator('option:checked')).to_have_text('Header')


def test_keep_definitions_on_route_visits():
    with browser_page() as page:
        login(page)
        ids = list(dict.fromkeys(witnesses(page).values()))
        for rid in ids:
            before = snapshot(page, rid)
            page.reload()
            loaded(page)
            assert snapshot(page, rid) == before
            for suffix in ['&action=new', '&action=new&ezID=' + rid, '&action=delete&ezID=' + rid]:
                restored_route_snapshot(page, rid, before, suffix)
