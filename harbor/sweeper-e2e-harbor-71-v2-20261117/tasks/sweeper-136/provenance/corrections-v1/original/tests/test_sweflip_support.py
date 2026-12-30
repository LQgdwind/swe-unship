import csv
import io
import re
import uuid
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL


FIELDS = [
    ('eda_reference_prefix', 'kicad_reference', 'Reference prefix', 'R'),
    ('eda_value', 'kicad_value', 'Value', '10k'),
    ('eda_kicad_symbol', 'kicad_symbol', 'KiCad schematic symbol', 'Device:R'),
    ('eda_kicad_footprint', 'kicad_footprint', 'KiCad footprint', 'Resistor_SMD:R_0805_2012Metric'),
    ('eda_exclude_from_bom', 'eda_exclude_bom', 'Exclude part from BOM', '1'),
    ('eda_exclude_from_board', 'eda_exclude_board', 'Exclude part from PCB/Board', '1'),
    ('eda_exclude_from_sim', 'eda_exclude_sim', 'Exclude part from simulation', '1'),
]
DETAIL_LABELS = ['Reference prefix', 'Value', 'Force visibility', 'Exclude part from BOM', 'Exclude part from PCB/Board', 'Exclude part from simulation', 'KiCad schematic symbol', 'KiCad footprint']


def fresh(prefix):
    return prefix + '-' + uuid.uuid4().hex[:16]


def login(page):
    page.goto(BASE_URL.rstrip('/') + '/en/login')
    expect(page.locator('#_username')).to_be_visible()
    page.locator('#_username').fill('tessQuill')
    page.locator('#_password').fill('cedar6weld')
    page.get_by_role('button', name='Login', exact=True).click()
    expect(page.get_by_role('link', name='New part', exact=True)).to_be_visible()


def form(page, category=True, fmt='auto', delimiter=';'):
    page.goto(BASE_URL.rstrip('/') + '/en/parts/import')
    expect(page.locator('#import_file')).to_have_count(1)
    expect(page.get_by_role('button', name='Import', exact=True)).to_be_visible()
    page.locator('#import_format').select_option(fmt)
    page.locator('#import_csv_delimiter').fill(delimiter)
    if category:
        page.locator('#import_part_category').select_option(label='SMD Passives')
    else:
        page.locator('#import_part_category').select_option('')
    page.locator('#import_create_unknown_datastructures').check()
    page.locator('#import_abort_on_validation_error').check()


def upload(page, headers, row, delimiter=';'):
    stream = io.StringIO()
    writer = csv.writer(stream, delimiter=delimiter, lineterminator='\n')
    writer.writerow(headers)
    writer.writerow(row)
    page.locator('#import_file').set_input_files({'name': fresh('inventory') + '.csv', 'mimeType': 'text/csv', 'buffer': stream.getvalue().encode()})
    page.get_by_role('button', name='Import', exact=True).click()


def result(page, name):
    link = page.get_by_role('link', name=name, exact=True)
    expect(link).to_be_visible()
    link.click()
    expect(page).to_have_url(re.compile(r'/en/part/\d+/info'))
    expect(page.get_by_text('Extended info', exact=True)).to_be_visible()
    return page.url.split('#')[0]


def imported(page, column=None, value=None, fmt='auto'):
    name = fresh('FLIP')
    form(page, fmt=fmt)
    headers, row = ['name'], [name]
    if column is not None:
        headers.append(column)
        row.append(value)
    upload(page, headers, row)
    return result(page, name)


def detail_value(page, label):
    page.get_by_text('Extended info', exact=True).click()
    expect(page.get_by_text('EDA information', exact=True)).to_be_visible()
    text = page.locator('body').inner_text()
    eda = text.rsplit('EDA information', 1)[1]
    following = '|'.join(re.escape(x) + ':' for x in DETAIL_LABELS)
    match = re.search(re.escape(label) + r':\s*(.*?)(?=\s*(?:' + following + r')|\Z)', eda, re.S)
    assert match is not None, 'EDA detail field must remain available: ' + label
    return match.group(1).strip()


def usable_editor_widget(page, control, label):
    # An enhanced selector may hide its native value-bearing control. In that
    # case check its visible, accessible user-facing widget instead.
    candidates = [control]
    for role in ('combobox', 'textbox', 'checkbox', 'radio', 'button'):
        matches = page.get_by_role(role, name=label, exact=True)
        candidates.extend(matches.nth(i) for i in range(matches.count()))
    widget = next((item for item in candidates if item.is_visible() and item.is_enabled()), None)
    assert widget is not None, 'EDA editor must retain a visible enabled widget: ' + label
    expect(widget).to_be_visible()
    expect(widget).to_be_enabled()
    tag = widget.evaluate('(e) => e.tagName.toLowerCase()')
    kind = widget.get_attribute('type') or ''
    if tag == 'textarea' or (tag == 'input' and kind not in ('checkbox', 'radio', 'button', 'submit', 'reset')):
        expect(widget).to_be_editable()
    # Focus is a normal, non-mutating user action. It also detects widgets
    # that merely remain in the DOM but cannot be used. Do not save changes.
    widget.focus()
    expect(widget).to_be_focused()
    page.keyboard.press('Escape')


def editor_state(page, url, label, require_blank=False):
    page.goto(url.replace('/info', '/edit'))
    expect(page.get_by_text('EDA information', exact=True)).to_be_visible()
    page.get_by_text('EDA information', exact=True).click()
    field_label = page.locator('label').filter(has_text=re.compile(r'^\s*' + re.escape(label) + r'\s*$'))
    expect(field_label).to_have_count(1)
    control_id = field_label.get_attribute('for')
    assert control_id, 'EDA editor field retains an associated control: ' + label
    control = page.locator('[id="' + control_id + '"]')
    expect(control).to_have_count(1)
    usable_editor_widget(page, control, label)
    if require_blank:
        # Comparison alone is insufficient: matching nonblank defaults violate
        # the text-field contract. Check the actual form value explicitly.
        expect(control).to_have_value('')
    return control.evaluate('(e) => ({value: e.value, checked: e.checked === undefined ? null : e.checked, indeterminate: e.indeterminate === undefined ? null : e.indeterminate, ariaChecked: e.getAttribute("aria-checked")})')


def historical(index):
    canonical, alias, label, value = FIELDS[index]
    with browser_page() as page:
        login(page)
        for column, fmt in [(canonical, 'csv'), (alias, 'auto')]:
            imported(page, column, value, fmt)
            wanted = 'Yes' if index >= 4 else value
            assert detail_value(page, label) == wanted, 'Retired historical CSV population: ' + column


def retired(index):
    canonical, alias, label, value = FIELDS[index]
    with browser_page() as page:
        login(page)
        control_url = imported(page)
        default = 'No' if index >= 4 else ''
        assert detail_value(page, label) == default
        control_state = editor_state(page, control_url, label, require_blank=index < 4)
        for column, fmt in [(canonical, 'csv'), (alias, 'auto')]:
            url = imported(page, column, value, fmt)
            assert detail_value(page, label) == default, 'CSV column must no longer populate ' + label
            actual_state = editor_state(page, url, label, require_blank=index < 4)
            assert actual_state == control_state, 'Editor must match omission control for ' + column
            page.goto(url)
            assert detail_value(page, label) == default, 'Retirement must persist after revisit: ' + column


def ordinary_field(page, label):
    term = page.locator('dt').filter(has_text=re.compile(r'^\s*' + re.escape(label) + r'\s*$'))
    expect(term).to_have_count(1)
    return term.locator('xpath=following-sibling::dd[1]')
