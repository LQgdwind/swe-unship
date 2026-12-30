import re
import uuid
from urllib.parse import urljoin
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL

NOTICE = 'Site variables are read-only.'
ROOT = BASE_URL.rstrip('/') + '/index.php/admin/extend/variables'


def login(page):
    page.goto(BASE_URL.rstrip('/') + '/index.php/admin/login')
    page.get_by_placeholder('Username').fill('petra.shaw')
    page.get_by_placeholder('Password').fill('limeGrove6!')
    page.get_by_role('button', name='Login', exact=True).click()
    expect(page.get_by_role('link', name='Logout', exact=True)).to_be_visible()


def listing(page):
    page.goto(ROOT)
    expect(page.get_by_role('heading', name='Site Variables', exact=True)).to_be_visible()


def rows(page):
    return page.locator('a[href*="/extend/variables/edit/"]')


def row(page, name):
    return rows(page).filter(has=page.locator('strong', has_text=re.compile('^' + re.escape(name) + '$')))


def visible_entries(page):
    # Enumerate links, not nonempty names: an accidentally inserted empty-name
    # entry must participate, and duplicate entries must not be deduplicated.
    expect(page.get_by_role('heading', name='Site Variables', exact=True)).to_be_visible()
    entries = []
    links = rows(page)
    for i in range(links.count()):
        link = links.nth(i)
        expect(link).to_be_visible()
        entries.append((link.locator('strong').inner_text(), link.locator('p').inner_text()))
    return sorted(entries)


def assert_entries_unchanged(page, before):
    after = visible_entries(page)
    assert len(after) == len(before), 'Variable entry count changed'
    assert after == before, 'Variable names, values, or multiplicity changed'


def fresh_name(page):
    listing(page)
    name = 'flip' + uuid.uuid4().hex[:16]
    if row(page, name).count():
        raise RuntimeError('Infrastructure: generated fixture name is already occupied')
    return name


def existing(page):
    listing(page)
    if not rows(page).count():
        raise RuntimeError('Infrastructure: no existing variable inspection fixture')
    link = rows(page).first
    name = link.locator('strong').inner_text()
    href = urljoin(page.url, link.get_attribute('href'))
    link.click()
    expect(page.locator('input[name="key"]')).to_have_value(name)
    value = page.locator('textarea[name="value"]').input_value()
    return name, value, href


def open_add(page):
    listing(page)
    page.get_by_role('link', name='Create a new variable', exact=True).click()
    expect(page).to_have_url(ROOT + '/add')
    expect(page.locator('input[name="key"]')).to_be_visible()
    expect(page.locator('textarea[name="value"]')).to_be_visible()


def submit_create(page, name, value):
    open_add(page)
    page.locator('input[name="key"]').fill(name)
    page.locator('textarea[name="value"]').fill(value)
    page.get_by_role('button', name='Save', exact=True).click()


def delete_current(page, accept=True):
    events = []
    def handle(dialog):
        events.append(dialog.message)
        if accept:
            dialog.accept()
        else:
            dialog.dismiss()
    page.on('dialog', handle)
    try:
        page.get_by_role('link', name='Delete', exact=True).click()
    finally:
        page.remove_listener('dialog', handle)
    return events


def remove_if_present(page, name):
    listing(page)
    if row(page, name).count():
        row(page, name).click()
        delete_current(page)
        listing(page)
        if row(page, name).count():
            raise RuntimeError('Fixture cleanup could not remove a created disposable variable')


def restore_value(page, href, original):
    page.goto(href)
    expect(page.locator('textarea[name="value"]')).to_be_visible()
    if page.locator('textarea[name="value"]').input_value() != original:
        page.locator('textarea[name="value"]').fill(original)
        page.get_by_role('button', name='Update', exact=True).click()
        page.goto(href)
        if page.locator('textarea[name="value"]').input_value() != original:
            raise RuntimeError('Fixture cleanup could not restore original value')


def deletion_fixture(page):
    # Avoid destructive baseline use of fixtures needed by original workflows.
    # On the frozen state, use the already-existing inspection fixture instead.
    fallback = existing(page)
    name = fresh_name(page)
    submit_create(page, name, 'Disposable deletion fixture')
    readonly = page.get_by_text(NOTICE, exact=True).count() > 0
    listing(page)
    if row(page, name).count():
        row(page, name).click()
        return (name, page.locator('textarea[name="value"]').input_value(), page.url), True
    if not readonly:
        raise RuntimeError('Infrastructure: could not establish deletion fixture or explicit freeze')
    page.goto(fallback[2])
    expect(page.locator('textarea[name="value"]')).to_have_value(fallback[1])
    return fallback, False


def cleanup_deletion_fixture(page, fixture, disposable):
    if not disposable:
        return
    name, value, href = fixture
    listing(page)
    if not row(page, name).count():
        submit_create(page, name, value)
        listing(page)
        if not row(page, name).count():
            raise RuntimeError('Fixture restoration failed after baseline deletion')
    remove_if_present(page, name)


def assert_list_notice(page):
    expect(page).to_have_url(ROOT)
    expect(page.get_by_role('heading', name='Site Variables', exact=True)).to_be_visible()
    expect(page.get_by_text(NOTICE, exact=True)).to_be_visible()


def test_h1_create_persists():
    with browser_page() as page:
        login(page)
        name = fresh_name(page)
        try:
            submit_create(page, name, 'Historical creation')
            listing(page)
            expect(row(page, name)).to_have_count(1)
            expect(row(page, name)).to_contain_text('Historical creation')
        finally:
            remove_if_present(page, name)


def test_h2_missing_name_validation():
    with browser_page() as page:
        login(page)
        submit_create(page, '', 'Missing name candidate')
        expect(page.get_by_text('Please enter a unique name', exact=True)).to_be_visible()


def test_h3_duplicate_name_validation():
    with browser_page() as page:
        login(page)
        name, value, href = existing(page)
        submit_create(page, name, 'Duplicate candidate')
        expect(page.get_by_text('Name is already in use', exact=True)).to_be_visible()


def test_h4_update_persists():
    with browser_page() as page:
        login(page)
        name, original, href = existing(page)
        replacement = 'Updated ' + uuid.uuid4().hex
        try:
            page.locator('textarea[name="value"]').fill(replacement)
            page.get_by_role('button', name='Update', exact=True).click()
            page.goto(href)
            expect(page.locator('input[name="key"]')).to_have_value(name)
            expect(page.locator('textarea[name="value"]')).to_have_value(replacement)
        finally:
            restore_value(page, href, original)


def test_h5_cancel_delete_confirmation():
    with browser_page() as page:
        login(page)
        name, original, href = existing(page)
        events = delete_current(page, accept=False)
        assert events, 'Historical deletion confirmation must occur'
        expect(page).to_have_url(href)
        expect(page.locator('textarea[name="value"]')).to_have_value(original)
        page.reload()
        expect(page.locator('textarea[name="value"]')).to_have_value(original)


def test_h6_confirmed_delete_persists():
    with browser_page() as page:
        login(page)
        fixture, disposable = deletion_fixture(page)
        try:
            delete_current(page)
            expect(page).to_have_url(ROOT)
            expect(row(page, fixture[0])).to_have_count(0)
            page.reload()
            expect(page.get_by_role('heading', name='Site Variables', exact=True)).to_be_visible()
            expect(row(page, fixture[0])).to_have_count(0)
        finally:
            cleanup_deletion_fixture(page, fixture, disposable)
