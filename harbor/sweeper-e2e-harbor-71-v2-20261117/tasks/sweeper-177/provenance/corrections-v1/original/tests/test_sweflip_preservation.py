import uuid
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_legacy import OLD, ready, new_editor, create, edit, save, reopen, reveal, inspect_password


def test_p_manual_passphrase():
    with browser_page() as page:
        ready(page)
        value = 'copper-lantern-meadow-orbit'
        label = create(page, value)
        reopen(page, label)
        reveal(page, value)


def test_p_random_generator_save():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        label = 'Flip ' + uuid.uuid4().hex
        page.locator('#form-item-label').fill(label)
        expect(page.locator('#item-button-password-generate')).to_be_visible()
        page.locator('#item-button-password-generate').click()
        expect(page.locator('#form-item-password')).not_to_have_value('', timeout=20000)
        value = inspect_password(page)
        assert value
        save(page, label)
        reopen(page, label)
        reveal(page, value)


def test_p_editor_show_mask():
    with browser_page() as page:
        ready(page)
        label = create(page)
        edit(page, label)
        assert inspect_password(page) == OLD
        expect(page.locator('#form-item-password')).to_have_attribute('type', 'password')
        expect(page.locator('#form-item-password')).to_have_value(OLD)


def test_p_cancel_password_change():
    with browser_page() as page:
        ready(page)
        label = create(page)
        edit(page, label)
        page.locator('#form-item-password').fill('OsierGate3')
        page.get_by_role('button', name='Cancel', exact=True).click()
        expect(page.locator('#form-item')).not_to_be_visible()
        reopen(page, label)
        reveal(page, OLD)
