import re
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_legacy import ready, new_editor, create, edit, reopen

# These are user-facing names, not implementation names. Roles include native
# and ARIA controls, and deliberately do not filter out disabled controls.
WORD_SECRET = r'(?:pass[ -]?phrase|word[ -]?based|word[ -]?password|mnemonic)'
GENERATION = re.compile(
    r'(?:(?:generate|create|make|new|random|insert|use)\b.*' + WORD_SECRET +
    r'|' + WORD_SECRET + r'.*\b(?:generat\w*|create|make|insert)\b'
    r'|\bgenerate\b.*\bwords\b|^\s*' + WORD_SECRET + r'\s*$)', re.I)
OPTIONS_ACTION = re.compile(
    r'(?:' + WORD_SECRET + r'.*\b(?:options?|settings?|preferences?|customiz\w*|configur\w*)\b'
    r'|\b(?:options?|settings?|preferences?|customiz\w*|configur\w*)\b.*' + WORD_SECRET + r')', re.I)
OPTION_LABEL = re.compile(
    r'(?:\bword[ -]?count\b|\bnumber of words\b|\bpassphrase words\b'
    r'|\bwords\s*[:(]?\s*$|\bseparator\b|\bcapitali[sz](?:e|ation)\b'
    r'|\bcapitali[sz]e (?:each |first |the )?word\b)', re.I)
ACTION_ROLES = ('button', 'link', 'menuitem', 'option', 'radio', 'checkbox', 'tab')
OPTION_ROLES = ('combobox', 'listbox', 'spinbutton', 'textbox', 'checkbox', 'switch', 'radio', 'slider', 'button')


def absent_named_controls(scope, roles, pattern, message):
    for role in roles:
        expect(scope.get_by_role(role, name=pattern), message + ' (' + role + ')').to_have_count(0)


def absent_generation(page):
    expect(page.locator('#form-item-password')).to_be_visible()
    editor = page.locator('.form-item:visible')
    expect(editor.locator('#item-button-passphrase-generate:visible')).to_have_count(0)
    absent_named_controls(editor, ACTION_ROLES, GENERATION, 'No accessible word-generation action, including disabled controls')
    expect(editor.locator('button:visible, a:visible, [role]:visible').filter(has_text=GENERATION)).to_have_count(0)
    expect(editor.get_by_title(GENERATION).filter(visible=True)).to_have_count(0)


def absent_options(page):
    expect(page.locator('#form-item-password')).to_be_visible()
    editor = page.locator('.form-item:visible')
    expect(editor.locator('#item-button-passphrase-showOptions:visible, #form-item-passphrase-options:visible, #passphrase-word-count:visible, #passphrase-separator:visible, #passphrase-capitalize:visible')).to_have_count(0)
    # Bootstrap checkbox styling may conceal the input while offering its label.
    expect(editor.locator('label:visible').filter(has=page.locator('#passphrase-capitalize'))).to_have_count(0)
    absent_named_controls(editor, ACTION_ROLES, OPTIONS_ACTION, 'No accessible dedicated passphrase-options action')
    absent_named_controls(editor, OPTION_ROLES, OPTION_LABEL, 'No accessible word-count, separator or capitalization control')
    expect(editor.get_by_title(OPTIONS_ACTION).filter(visible=True)).to_have_count(0)
    expect(editor.locator('button:visible, a:visible, [role]:visible').filter(has_text=OPTIONS_ACTION)).to_have_count(0)
    # Cover renamed panels and ordinary visible labels, including labels around
    # visually concealed checkbox inputs. Do not reject hidden inactive markup.
    expect(editor.locator('label:visible, .input-group-text:visible, legend:visible').filter(has_text=OPTION_LABEL)).to_have_count(0)
    expect(editor.get_by_label(OPTION_LABEL).filter(visible=True)).to_have_count(0)
    for role in ('group', 'toolbar', 'region'):
        expect(editor.get_by_role(role, name=OPTIONS_ACTION)).to_have_count(0)


def test_n1_new_generation_retired():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        absent_generation(page)


def test_n2_new_options_retired():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        absent_options(page)


def test_n3_saved_generation_retired():
    with browser_page() as page:
        ready(page)
        label = create(page)
        edit(page, label)
        absent_generation(page)


def test_n4_saved_options_retired():
    with browser_page() as page:
        ready(page)
        label = create(page)
        edit(page, label)
        absent_options(page)


def test_n5_cancel_reopen_retired():
    with browser_page() as page:
        ready(page)
        new_editor(page)
        page.get_by_role('button', name='Cancel', exact=True).click()
        new_editor(page)
        absent_generation(page)
        absent_options(page)


def test_n6_navigation_preference_retired():
    with browser_page() as page:
        ready(page)
        label = create(page)
        edit(page, label)
        if page.locator('#item-button-passphrase-showOptions').is_visible():
            page.locator('#item-button-passphrase-showOptions').click()
            expect(page.locator('#passphrase-separator')).to_be_visible()
            page.locator('#passphrase-separator').select_option('_')
        page.get_by_role('button', name='Cancel', exact=True).click()
        reopen(page, label)
        edit(page, label)
        absent_generation(page)
        absent_options(page)
