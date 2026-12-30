import uuid
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_variables import ROOT, login, listing, row, fresh_name, existing, open_add


def test_p1_list_navigation():
    with browser_page() as page:
        login(page)
        name, value, href = existing(page)
        listing(page)
        expect(row(page, name)).to_be_visible()
        expect(row(page, name).locator('p')).to_have_text(value)
        row(page, name).click()
        expect(page).to_have_url(href)
        expect(page.locator('input[name="key"]')).to_have_value(name)
        expect(page.locator('textarea[name="value"]')).to_have_value(value)


def test_p2_inspection_form():
    with browser_page() as page:
        login(page)
        name, value, href = existing(page)
        page.goto(href)
        expect(page.locator('input[name="key"]')).to_have_value(name)
        expect(page.locator('textarea[name="value"]')).to_have_value(value)
        expect(page.get_by_text("<?php echo site_meta('" + name + "'); ?>", exact=True)).to_be_visible()
        expect(page.get_by_role('button', name='Update', exact=True)).to_be_visible()
        expect(page.get_by_role('link', name='Cancel', exact=True)).to_be_visible()
        expect(page.get_by_role('link', name='Delete', exact=True)).to_be_visible()


def test_p3_cancel_edit():
    with browser_page() as page:
        login(page)
        name, original, href = existing(page)
        page.locator('textarea[name="value"]').fill('Unsaved ' + uuid.uuid4().hex)
        page.get_by_role('link', name='Cancel', exact=True).click()
        expect(page).to_have_url(ROOT)
        page.goto(href)
        expect(page.locator('textarea[name="value"]')).to_have_value(original)


def test_p4_cancel_creation():
    with browser_page() as page:
        login(page)
        name = fresh_name(page)
        open_add(page)
        expect(page.locator('input[name="key"]')).to_have_value('')
        expect(page.locator('textarea[name="value"]')).to_have_value('')
        expect(page.get_by_role('button', name='Save', exact=True)).to_be_visible()
        expect(page.get_by_role('link', name='Cancel', exact=True)).to_be_visible()
        page.locator('input[name="key"]').fill(name)
        page.locator('textarea[name="value"]').fill('Cancelled creation')
        page.get_by_role('link', name='Cancel', exact=True).click()
        expect(page).to_have_url(ROOT)
        expect(row(page, name)).to_have_count(0)
        page.reload()
        expect(page.get_by_role('heading', name='Site Variables', exact=True)).to_be_visible()
        expect(row(page, name)).to_have_count(0)
