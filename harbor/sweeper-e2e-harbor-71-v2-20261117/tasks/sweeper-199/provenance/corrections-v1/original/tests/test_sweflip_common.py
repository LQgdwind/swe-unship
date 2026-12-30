import re
from urllib.parse import urljoin, urlparse, parse_qs
from playwright.sync_api import expect, Error
from sweflip_browser import BASE_URL

FLAGS = ['page_open_new_window', 'status_header', 'status_sidebox', 'status_footer', 'status_mobile', 'status_visible', 'status_toc']


def go(page, path):
    page.goto(urljoin(BASE_URL.rstrip('/') + '/', path))


def click_navigation(page, control):
    with page.expect_navigation(wait_until='load'):
        control.click()


def rows(page):
    return page.locator('table[role=listbox] tbody tr')


def panel(page):
    return page.locator('.configurationColumnRight')


def loaded(page):
    page.locator('h1').filter(has_text='EZ-Pages').wait_for(state='visible')
    rows(page).first.wait_for(state='visible')


def listing(page):
    go(page, 'admin/ezpages.php')
    loaded(page)


def login(page):
    # Retry only authentication setup and the observed competing-navigation
    # race. Product assertions are performed outside this setup loop.
    last_race = None
    for attempt in range(5):
        try:
            go(page, 'admin/login.php')
            page.wait_for_load_state('load')
            page.wait_for_timeout(700)
            username = page.locator('input[name=admin_name]')
            if username.is_visible():
                username.fill('tamsin-reed')
                page.locator('input[name=admin_pass]').fill('loom-wick9')
                page.wait_for_timeout(2100)
                click_navigation(page, page.get_by_role('button', name='Submit', exact=True))
                page.wait_for_timeout(1000)
                page.wait_for_load_state('load')
            go(page, 'admin/ezpages.php')
            page.wait_for_load_state('load')
            page.wait_for_timeout(500)
            if rows(page).count() and not page.locator('input[name=admin_name]').is_visible():
                loaded(page)
                return
            if not page.locator('input[name=admin_name]').is_visible():
                raise RuntimeError('Infrastructure: login did not reach a login form or EZ-Pages list')
        except Error as exc:
            if 'interrupted by another navigation' not in str(exc):
                raise RuntimeError('Infrastructure: authenticated browser setup failed') from exc
            last_race = exc
            page.wait_for_timeout(1000)
    raise RuntimeError('Infrastructure: authentication retries exhausted') from last_race


def identity(row):
    field = row.locator('input[name=ezID]').first
    if field.count():
        return field.get_attribute('value')
    href = row.locator('a[href*="ezID="]').first.get_attribute('href')
    return parse_qs(urlparse(href).query)['ezID'][0]


def row_id(page, rid):
    return rows(page).filter(has=page.locator('input[name=ezID][value="' + rid + '"]'))


def page_numbers(page):
    control = page.locator('select[name=page]')
    if not control.count():
        return ['1']
    return control.first.locator('option').evaluate_all('(es) => es.map(e => e.value)')


def select_number(page, number):
    control = page.locator('select[name=page]')
    if control.count() and control.first.input_value() != number:
        with page.expect_navigation(wait_until='load'):
            control.first.select_option(number)
        loaded(page)


def inventory(page):
    listing(page)
    result = []
    seen = set()
    for number in page_numbers(page):
        select_number(page, number)
        for row in rows(page).all():
            rid = identity(row)
            if rid not in seen:
                result.append((rid, row.locator('td').nth(1).inner_text().strip()))
                seen.add(rid)
    if not result:
        raise RuntimeError('Infrastructure: existing inspection records unavailable')
    return result


def open_record(page, rid):
    go(page, 'admin/index.php?cmd=ezpages&ezID=' + rid)
    loaded(page)
    if row_id(page, rid).count() != 1:
        for number in page_numbers(page):
            select_number(page, number)
            if row_id(page, rid).count() == 1:
                break
    row = row_id(page, rid)
    expect(row, 'UI-discovered record remains present').to_have_count(1)
    return row


def first_record(page):
    loaded(page)
    return identity(rows(page).first)


def select_record(page, rid):
    row = open_record(page, rid)
    title = row.locator('td').nth(1).inner_text().strip()
    click_navigation(page, row.locator('td').nth(1))
    loaded(page)
    expect(panel(page)).to_contain_text(title)
    expect(panel(page)).to_contain_text('HTML Content:')
    return row_id(page, rid)


def definition_text(page):
    # Read rendered definition text while excluding controls structurally.
    # Content containing words such as Edit or Delete is not stripped.
    return panel(page).evaluate('''el => {
        const controls = [...el.querySelectorAll('a[role="button"], button, form')];
        const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        const parts = [];
        while (walker.nextNode()) {
            const node = walker.currentNode;
            if (controls.some(c => c.contains(node))) continue;
            const parent = node.parentElement;
            if (!parent || !parent.getClientRects().length) continue;
            if (getComputedStyle(parent).visibility === 'hidden') continue;
            parts.push(node.textContent);
        }
        return parts.join(' ').replace(/\\s+/g, ' ').trim();
    }''')


def snapshot(page, rid):
    row = select_record(page, rid)
    cells = row.locator('td')
    title = cells.nth(1).inner_text().strip()
    numbers = tuple(int(cells.nth(i).inner_text().strip()) for i in [3, 4, 5, 6, 7, 9])
    for label in ['Internal Link URL:', 'External Link URL:', 'HTML Content:', 'Prev/Next Chapter:']:
        expect(panel(page)).to_contain_text(label)
    text = definition_text(page)
    assert title in text
    assert re.search(r'Prev/Next Chapter:\s*' + re.escape(str(numbers[4])) + r'(?:\s|$)', text)
    return title, numbers, text


def witnesses(page):
    chosen = {}
    for rid, title in inventory(page):
        text = snapshot(page, rid)[2]
        external = text.split('External Link URL:', 1)[1].split('HTML Content:', 1)[0].strip()
        internal = text.split('Internal Link URL:', 1)[1].split('External Link URL:', 1)[0].strip()
        body = text.split('HTML Content:', 1)[1].strip()
        if external and external != '--none--':
            chosen.setdefault('external', rid)
        if internal and internal != '--none--':
            chosen.setdefault('internal', rid)
        if body and not body.startswith('Status Change:'):
            chosen.setdefault('content', rid)
        if len(chosen) == 3:
            return chosen
    raise RuntimeError('Infrastructure: nonempty content/internal/external inspection witnesses unavailable')


def assert_old_entry(page, kind):
    if kind == 'create':
        expect(page.get_by_role('button', name='New Page', exact=True), 'Historical New Page entry').to_be_visible()
    elif kind == 'edit':
        expect(rows(page).first.get_by_role('button', name='Edit', exact=True), 'Historical row Edit entry').to_be_visible()
    else:
        select_record(page, first_record(page))
        expect(panel(page).get_by_role('button', name='Delete', exact=True), 'Historical summary Delete entry').to_be_visible()


def no_authoring(page):
    # Check the retired public authoring fields and actions, not unrelated
    # inspection/filter inputs or the representation of operational forms.
    content = page.locator('.container-fluid').filter(has=page.locator('h1').filter(has_text='EZ-Pages'))
    expect(content).to_have_count(1)
    for name in ['New Page', 'Edit', 'Delete', 'Insert', 'Update']:
        expect(content.get_by_role('button', name=name, exact=True)).to_have_count(0)
        expect(content.get_by_role('link', name=name, exact=True)).to_have_count(0)
    retired = content.locator('input[name^="pages_title["], textarea[name^="pages_html_text["], input[name=alt_url], input[name=alt_url_external], input[name=header_sort_order], input[name=sidebox_sort_order], input[name=footer_sort_order], input[name=mobile_sort_order], input[name=toc_sort_order], input[name=toc_chapter]')
    expect(retired.filter(visible=True) if False else content.locator('input[name^="pages_title["]:visible, textarea[name^="pages_html_text["]:visible, input[name=alt_url]:visible, input[name=alt_url_external]:visible, input[name=header_sort_order]:visible, input[name=sidebox_sort_order]:visible, input[name=footer_sort_order]:visible, input[name=mobile_sort_order]:visible, input[name=toc_sort_order]:visible, input[name=toc_chapter]:visible')).to_have_count(0)


def restored_route_snapshot(page, rid, before, suffix):
    go(page, 'admin/index.php?cmd=ezpages' + suffix)
    page.locator('h1').filter(has_text='EZ-Pages').wait_for(state='visible')
    # Baseline forms are not submitted. Return to the list on either state.
    assert snapshot(page, rid) == before
