import re
import struct
import time
import uuid
import zlib
from datetime import datetime
from urllib.parse import urlencode

from playwright.sync_api import expect
from sweflip_browser import BASE_URL


def go(page, path):
    page.goto(BASE_URL.rstrip('/') + path)
    expect(page.locator('body')).to_be_visible()


def dashboard(page):
    # Decorative icon glyphs are part of the accessible names in this installation.
    nav = page.locator('nav')
    expect(nav.locator('a[href$="/home"]')).to_be_visible()
    expect(nav.locator('a[href$="/upload"]')).to_be_visible()
    expect(page.locator('body')).not_to_contain_text('Slim Application Error')


def login(page):
    go(page, '/login')
    page.locator('input[name="username"]').fill('ElenaVoss')
    page.locator('input[name="password"]').fill('harborUp7!')
    page.get_by_role('button', name='Login', exact=True).click()
    dashboard(page)


def chunk(kind, payload):
    return struct.pack('!I', len(payload)) + kind + payload + struct.pack('!I', zlib.crc32(kind + payload) & 0xffffffff)


def png(padding):
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('!IIBBBBB', 1, 1, 8, 6, 0, 0, 0))
            + chunk(b'tEXt', b'Comment\x00' + b'x' * padding)
            + chunk(b'IDAT', zlib.compress(b'\x00\xff\x00\x00\xff'))
            + chunk(b'IEND', b''))


def item(page, name):
    return page.locator('.bulk-selector').filter(has=page.get_by_text(name, exact=True))


def stamp(row):
    match = re.search(r'\b\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}\b', row.inner_text())
    if not match:
        raise RuntimeError('Fixture setup: full list timestamp unavailable')
    datetime.strptime(match.group(), '%d/%m/%Y %H:%M:%S')
    return match.group()


def switch(page):
    account = page.locator('nav').get_by_role('button', name=re.compile('ElenaVoss'))
    expect(account).to_be_visible()
    account.click()
    control = page.locator('nav a[href$="/home/switchView"]')
    expect(control).to_be_visible()
    control.click()
    dashboard(page)


def presentation(page, batch, gallery):
    row = item(page, batch['names']['delta'])
    expect(row).to_be_visible()
    if gallery:
        expect(row.locator('.card-footer')).to_be_visible()
        expect(page.locator('tr.bulk-selector').filter(has=page.get_by_text(batch['names']['delta'], exact=True))).to_have_count(0)
    else:
        expect(page.locator('tr.bulk-selector').filter(has=page.get_by_text(batch['names']['delta'], exact=True))).to_be_visible()


def setup(page):
    # Any exception here is fixture infrastructure, never evidence of retirement.
    try:
        login(page)
        marker = 'sf' + uuid.uuid4().hex[:12]
        subgroup = marker + 'sub'
        names = {label: marker + '-' + label + '-' + (subgroup if label != 'delta' else 'other') + '.png'
                 for label in ['bravo', 'alpha', 'charlie', 'delta']}
        sizes = {}
        timestamps = []
        for label, padding in [('bravo', 20), ('alpha', 180), ('charlie', 90), ('delta', 300)]:
            data = png(padding)
            sizes[label] = len(data)
            go(page, '/upload')
            dashboard(page)
            expect(page.locator('#upload-dropzone')).to_be_visible()
            page.locator('input[type="file"]').set_input_files({'name': names[label], 'mimeType': 'image/png', 'buffer': data})
            expect(page.get_by_role('link', name=names[label], exact=True)).to_be_visible(timeout=20000)
            go(page, '/home')
            dashboard(page)
            row = item(page, names[label])
            expect(row).to_be_visible()
            if row.evaluate('(element) => element.tagName') != 'TR':
                switch(page)
            row = page.locator('tr.bulk-selector').filter(has=page.get_by_text(names[label], exact=True))
            expect(row).to_be_visible()
            timestamps.append(stamp(row))
            time.sleep(1.2)
        if len(set(timestamps)) != 4:
            raise RuntimeError('Uploads lack distinct displayed timestamps')
        for name in names.values():
            expect(item(page, name)).to_be_visible()
        return {'marker': marker, 'subgroup': subgroup, 'names': names, 'sizes': sizes}
    except Exception as exc:
        raise RuntimeError('Infrastructure/setup: authenticated persisted timestamp-separated fixture batch unavailable') from exc


def displayed(page, batch):
    result = []
    for text in page.locator('.bulk-selector:visible').all_inner_texts():
        for label, name in batch['names'].items():
            if name in text:
                result.append(label)
    return result


def assert_order(page, batch, expected):
    dashboard(page)
    assert displayed(page, batch) == expected, 'Unexpected fixture membership/order: ' + repr(displayed(page, batch))
    for label in expected:
        expect(item(page, batch['names'][label])).to_be_visible()
    for label in set(batch['names']) - set(expected):
        expect(item(page, batch['names'][label])).to_have_count(0)


def newest(page, batch):
    go(page, '/home')
    expected = ['delta', 'charlie', 'alpha', 'bravo']
    assert_order(page, batch, expected)
    return expected


def search(page, text):
    field = page.locator('input[name="search"]:visible')
    assert field.count() == 1, 'Former filename-search control is not offered'
    field.fill(text)
    field.press('Enter')
    dashboard(page)


def choose(page, key):
    button = page.get_by_role('button', name=re.compile('Order by')).locator('visible=true')
    assert button.count() == 1, 'Former ordering menu is not offered'
    button.click()
    option = page.locator('a[href*="sort=' + key + '"]:visible')
    assert option.count() >= 1, 'Former ordering choice is not offered: ' + key
    option.first.click()
    dashboard(page)


def ascending(page):
    control = page.locator('a[href*="order=ASC"]:visible')
    assert control.count() >= 1, 'Former ascending-direction control is not offered'
    control.first.click()
    dashboard(page)


def no_search(page):
    expect(page.locator('input[name="search"]:visible')).to_have_count(0)
    expect(page.get_by_role('textbox', name=re.compile('Search')).locator('visible=true')).to_have_count(0)


def no_order(page):
    expect(page.get_by_role('button', name=re.compile('Order by')).locator('visible=true')).to_have_count(0)
    expect(page.locator('a[href*="order="]:visible')).to_have_count(0)
    expect(page.locator('a[href*="sort="]:visible')).to_have_count(0)


def bookmark_both(page, batch, params):
    expected = newest(page, batch)
    presentation(page, batch, False)
    go(page, '/home?' + urlencode(params))
    assert_order(page, batch, expected)
    presentation(page, batch, False)
    page.reload()
    assert_order(page, batch, expected)
    presentation(page, batch, False)
    go(page, '/home')
    switch(page)
    presentation(page, batch, True)
    assert_order(page, batch, expected)
    go(page, '/home?' + urlencode(params))
    assert_order(page, batch, expected)
    presentation(page, batch, True)
    page.reload()
    assert_order(page, batch, expected)
    presentation(page, batch, True)


def list_metadata(page, batch, previous=None):
    presentation(page, batch, False)
    row = item(page, batch['names']['delta'])
    expect(row.get_by_text(batch['names']['delta'], exact=True)).to_be_visible()
    expect(row.get_by_text(str(batch['sizes']['delta']) + ' B', exact=True)).to_be_visible()
    expect(row.get_by_text('ElenaVoss', exact=True)).to_be_visible()
    value = stamp(row)
    if previous is not None:
        assert value == previous, 'List timestamp changed at seconds precision'
    return value


def gallery_metadata(page, batch, previous):
    presentation(page, batch, True)
    row = item(page, batch['names']['delta'])
    expect(row.get_by_text(batch['names']['delta'], exact=True)).to_be_visible()
    expect(row.get_by_text(str(batch['sizes']['delta']) + ' B', exact=True)).to_be_visible()
    minute = datetime.strptime(previous, '%d/%m/%Y %H:%M:%S').strftime('%d/%m/%Y %H:%M')
    expect(row.locator('.card-footer small')).to_have_text(minute)
