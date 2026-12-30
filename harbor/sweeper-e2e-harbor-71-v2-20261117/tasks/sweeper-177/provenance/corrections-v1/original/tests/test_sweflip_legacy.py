import re
import uuid
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL

ITEMS = BASE_URL.rstrip('/') + '/index.php?page=items'
OLD = 'CedarLatch1'


def ready(page):
    try:
        page.goto(BASE_URL)
        expect(page.locator('#login')).to_be_visible()
        page.locator('#login').fill('nollKerr')
        page.locator('#pw').fill('Sedge8wick')
        page.locator('#but_identify_user').click()
        expect(page.locator('#login')).not_to_be_visible(timeout=20000)
        folder(page)
    except Exception as exc:
        raise RuntimeError('Infrastructure/setup: official login or writable folder unavailable') from exc


def folder(page):
    page.goto(ITEMS)
    page.get_by_role('treeitem', name=re.compile('Lockbox')).click()
    expect(page.locator('#btn-new-item')).to_be_visible(timeout=20000)
    expect(page.locator('#teampass_items_list .tp-skeleton-row')).to_have_count(0, timeout=20000)


def new_editor(page):
    try:
        page.locator('#btn-new-item').click()
        expect(page.locator('#form-item-password')).to_be_visible(timeout=20000)
        expect(page.locator('#card-item-minimum-complexity')).to_have_text('Weak', timeout=20000)
    except Exception as exc:
        raise RuntimeError('Infrastructure/setup: Weak-folder editor did not load') from exc


def save(page, label):
    page.locator('#form-item-button-save').click()
    expect(page.locator('#form-item')).not_to_be_visible(timeout=20000)
    expect(page.locator('#card-item-label')).to_have_text(label, timeout=20000)


def create(page, password=OLD):
    label = 'Flip ' + uuid.uuid4().hex
    try:
        new_editor(page)
        page.locator('#form-item-label').fill(label)
        page.locator('#form-item-password').fill(password)
        page.locator('#form-item-login').click()
        save(page, label)
        expect(page.locator('#card-item-attachments-badge')).not_to_have_text('', timeout=20000)
    except Exception as exc:
        raise RuntimeError('Infrastructure/setup: independent manual item creation failed') from exc
    return label


def edit(page, label, password=OLD):
    try:
        page.get_by_role('link', name='Edit', exact=True).click()
        expect(page.locator('#form-item-label')).to_have_value(label, timeout=20000)
        expect(page.locator('#form-item-password')).to_have_value(password, timeout=20000)
        expect(page.locator('#form-item-password-loader')).not_to_be_visible(timeout=20000)
    except Exception as exc:
        raise RuntimeError('Infrastructure/setup: saved-item editor/password did not load') from exc


def reopen(page, label):
    folder(page)
    page.locator('#find_items').fill(label)
    page.locator('#find_items_button').click()
    row = page.locator('.list-item-row-description').filter(has_text=label)
    expect(row).to_have_count(1, timeout=20000)
    expect(row).to_have_text(label)
    row.click()
    expect(page.locator('#card-item-label')).to_have_text(label, timeout=20000)
    expect(page.locator('#card-item-attachments-badge')).not_to_have_text('', timeout=20000)


def reveal(page, password):
    expect(page.locator('#card-item-pwd-toggle-button')).to_be_visible()
    page.locator('#card-item-pwd-toggle-button').click()
    expect(page.locator('#card-item-pwd')).to_be_visible()
    expect(page.locator('#card-item-pwd')).to_have_text(password, timeout=10000)


def available(page, options=False):
    expect(page.locator('#item-button-passphrase-generate'), 'Historical passphrase generation action exists').to_be_visible()
    if options:
        expect(page.locator('#item-button-passphrase-showOptions'), 'Historical passphrase options action exists').to_be_visible()


def options(page):
    available(page, True)
    page.locator('#item-button-passphrase-showOptions').click()
    expect(page.locator('#passphrase-word-count')).to_be_visible()
    expect(page.locator('#passphrase-separator')).to_be_visible()
    expect(page.locator('#passphrase-capitalize').locator('..')).to_be_visible()


def inspect_password(page):
    control = page.locator('#item-button-password-show')
    expect(control).to_be_visible()
    control.hover()
    page.mouse.down()
    try:
        expect(page.locator('#form-item-password')).to_have_attribute('type', 'text')
        return page.locator('#form-item-password').input_value()
    finally:
        page.mouse.up()


def generate(page):
    available(page)
    page.locator('#item-button-passphrase-generate').click()
    return inspect_password(page)


def test_h1_options_disclosure():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        options(page)
        page.locator('#item-button-passphrase-showOptions').click()
        expect(page.locator('#form-item-passphrase-options')).not_to_be_visible()


def test_h2_default_replaces_manual_password():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        page.locator('#form-item-password').fill(OLD)
        value = generate(page)
        assert value != OLD
        assert re.fullmatch(r'[a-z]+-[a-z]+-[a-z]+', value), 'Historical Weak-folder default passphrase'


def test_h3_custom_word_count():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        options(page)
        page.locator('#passphrase-word-count').select_option('6')
        assert re.fullmatch(r'[a-z]+(?:-[a-z]+){5}', generate(page)), 'Historical six-word customization'


def test_h4_custom_capitalization():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        options(page)
        checkbox = page.locator('#passphrase-capitalize')
        if not checkbox.is_checked():
            checkbox.locator('..').click()
        expect(checkbox).to_be_checked()
        assert re.fullmatch(r'[A-Z][a-z]+(?:-[A-Z][a-z]+){2}', generate(page)), 'Historical capitalization customization'


def test_h5_space_separator():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        options(page)
        count = int(page.locator('#passphrase-word-count').input_value())
        page.locator('#passphrase-separator').select_option(' ')
        value = generate(page)
        assert len(value.split(' ')) == count
        assert re.fullmatch(r'[a-z]+(?: [a-z]+)+', value), 'Historical space separator customization'


def test_h6_separator_survives_navigation():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        options(page)
        page.locator('#passphrase-separator').select_option('_')
        folder(page)
        new_editor(page)
        options(page)
        expect(page.locator('#passphrase-separator')).to_have_value('_')
        assert re.fullmatch(r'[a-z]+(?:_[a-z]+){2}', generate(page)), 'Historical restored separator affects generation'


def test_h7_generated_secret_save_integration():
    with browser_page() as page:
        ready(page)
        label = create(page)
        edit(page, label)
        value = generate(page)
        assert value
        save(page, label)
        reopen(page, label)
        reveal(page, value)
