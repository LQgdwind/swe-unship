import re
import time
import uuid
from collections import Counter
from urllib.parse import quote, unquote, urlsplit
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL

NAME = '#sb-current-page input.sb-input'
EDITOR = '.cm-content[role=textbox]'


def url(name):
    return BASE_URL.rstrip('/') + '/' + quote(name, safe='/')


def open_page(page, name):
    page.goto(url(name), wait_until='domcontentloaded')
    for attempt in range(3):
        try:
            expect(page.locator(NAME)).to_have_value(name, timeout=15000)
            expect(page.locator(EDITOR)).to_be_visible(timeout=15000)
            return
        except AssertionError as exc:
            if attempt == 2:
                raise RuntimeError('Infrastructure: editor failed to load ' + name) from exc
            page.reload(wait_until='domcontentloaded')


def saved_body(page, marker):
    try:
        expect(page.locator(EDITOR)).to_contain_text(marker, timeout=15000)
    except AssertionError as exc:
        raise RuntimeError('Fixture/load failure: saved body missing ' + marker) from exc


def create(page, name, text, marker):
    open_page(page, name)
    page.locator(EDITOR).fill(text)
    page.locator(EDITOR).press('Control+End')
    page.wait_for_timeout(2500)
    open_page(page, name)
    saved_body(page, marker)


def lines(text):
    return [line for line in text.splitlines() if line.strip()]


def authored_lines(page, expected, setup=False):
    # Compare one complete selected-editor rendering, never assembled fragments.
    ed = page.locator(EDITOR)
    actual = []
    for attempt in range(5):
        ed.click()
        ed.press('Control+Home')
        ed.press('Control+Shift+End')
        page.wait_for_timeout(200)
        actual = lines(ed.inner_text())
        if actual == expected and Counter(actual) == Counter(expected):
            return
        page.wait_for_timeout(200)
    message = 'Complete reopened authored lines differ: expected ' + repr(expected) + ', observed ' + repr(actual)
    if setup:
        raise RuntimeError('Fixture source not established: ' + message)
    assert actual == expected, message
    assert Counter(actual) == Counter(expected), message


def incoming_positions(page, holder):
    # Count distinct visible public holder destinations, not duplicated anchors,
    # global mention counts, or fixed source offsets.
    positions = set()
    anchors = page.locator('a')
    for i in range(anchors.count()):
        anchor = anchors.nth(i)
        href = anchor.get_attribute('href')
        if not href or not anchor.is_visible():
            continue
        path = unquote(urlsplit(href).path).lstrip('/')
        base_path = unquote(urlsplit(BASE_URL).path).strip('/')
        if base_path and path.startswith(base_path + '/'):
            path = path[len(base_path) + 1:]
        match = re.fullmatch(re.escape(holder) + r'@(\d+)', path)
        if match:
            positions.add(int(match.group(1)))
    return positions


def discover(page, target, holder, marker, reference_count=1):
    open_page(page, target)
    saved_body(page, marker)
    try:
        expect(page.get_by_text('Linked Mentions', exact=True)).to_be_visible(timeout=20000)
    except AssertionError as exc:
        raise RuntimeError('Fixture: Linked Mentions not ready') from exc
    deadline = time.monotonic() + 30
    stable_since = None
    previous = None
    observed = set()
    while time.monotonic() < deadline:
        observed = incoming_positions(page, holder)
        body_ready = marker in page.locator(EDITOR).inner_text()
        name_ready = page.locator(NAME).input_value() == target
        if len(observed) == reference_count and body_ready and name_ready:
            if observed != previous:
                stable_since = time.monotonic()
            elif stable_since is not None and time.monotonic() - stable_since >= 1.5:
                # Leave the fully loaded target untouched until rename.
                return
        else:
            stable_since = None
        previous = observed
        page.wait_for_timeout(250)
    raise RuntimeError('Fixture: expected ' + str(reference_count) + ' distinct visible incoming references from ' + holder + ', observed ' + repr(sorted(observed)) + '; UI: ' + page.locator('body').inner_text())


def rename(page, old, new, marker):
    expect(page.locator(NAME)).to_be_visible()
    expect(page.locator(NAME)).to_have_value(old)
    saved_body(page, marker)
    page.locator(NAME).click()
    page.locator(NAME).fill(new)
    page.locator(NAME).press('Enter')
    try:
        # Rename waits for the public index queue before navigating. A bounded
        # longer wait permits that work; no failed rename is retried or accepted.
        expect(page).to_have_url(url(new), timeout=60000)
        expect(page.locator(NAME)).to_have_value(new, timeout=15000)
        expect(page.locator(EDITOR)).to_contain_text(marker, timeout=15000)
    except AssertionError as exc:
        raise RuntimeError('Rename prerequisite failed; not a destination-retirement result. URL=' + page.url + '; visible UI=' + page.locator('body').inner_text()) from exc


def ordinary_case(kind, historical):
    with browser_page() as page:
        token = 'Flip' + uuid.uuid4().hex[:12]
        old = token + (' Old Page' if kind == 'spaces' else 'Old')
        new = token + (' Replacement Page' if kind == 'spaces' else 'MuchLongerReplacement')
        holder = token + ('Folder/Holder' if kind == 'relative' else 'Holder')
        marker = token + 'BODY'
        create(page, old, '# Section\n\n' + marker + '\n\nSufficient text for the numeric position.\n', marker)
        other = token + 'Other'
        if kind == 'multiple':
            create(page, other, token + 'OTHERBODY\n', token + 'OTHERBODY')
        def references(target):
            if kind == 'relative':
                return ['[Relative label](../' + target + ')']
            if kind == 'absolute':
                return ['[Absolute label](/' + target + ')']
            if kind == 'spaces':
                return ['[Space label](<' + target + '>)']
            if kind == 'header':
                return ['[Header label](' + target + '#Section)']
            if kind == 'position':
                return ['[Position label](' + target + '@12)']
            return ['BEFORE [First](' + target + ') BETWEEN [Second](' + target + ') AFTER', 'UNRELATED [[' + other + ']] END']
        original = references(old)
        markers = {'relative': 'Relative label', 'absolute': 'Absolute label', 'spaces': 'Space label', 'header': 'Header label', 'position': 'Position label', 'multiple': 'BEFORE'}
        create(page, holder, '\n\n'.join(original) + '\n', markers[kind])
        authored_lines(page, original, setup=True)
        discover(page, old, holder, marker, reference_count=2 if kind == 'multiple' else 1)
        rename(page, old, new, marker)
        open_page(page, holder)
        authored_lines(page, references(new) if historical else original)


def embed_case(check_ordinary):
    with browser_page() as page:
        token = 'Embed' + uuid.uuid4().hex[:12]
        old, new, holder = token + 'Old', token + 'New', token + 'Holder'
        marker = token + 'BODY'
        create(page, old, marker + '\n', marker)
        ordinary = '[Ordinary label](' + old + ')'
        embed = '![Embed label](' + old + ')'
        create(page, holder, ordinary + '\n\n' + embed + '\n\nTAIL\n', 'Ordinary label')
        authored_lines(page, [ordinary, embed, 'TAIL'], setup=True)
        page.locator(EDITOR).press('Control+End')
        page.locator(NAME).click()
        saved_body(page, marker)
        discover(page, old, holder, marker, reference_count=2)
        rename(page, old, new, marker)
        open_page(page, holder)
        if check_ordinary:
            authored_lines(page, [ordinary, '![Embed label](' + new + ')', 'TAIL'])
        else:
            ed = page.locator(EDITOR)
            ed.click()
            ed.press('Control+Home')
            ed.press('Control+Shift+End')
            page.wait_for_timeout(300)
            actual = lines(ed.inner_text())
            allowed = [[ordinary, '![Embed label](' + new + ')', 'TAIL'], ['[Ordinary label](' + new + ')', '![Embed label](' + new + ')', 'TAIL']]
            assert actual in allowed, 'Embed destination/label or fixture integrity changed: ' + repr(actual)
        page.locator(EDITOR).press('Control+End')
        page.locator(NAME).click()
        expect(page.locator(EDITOR)).to_contain_text(marker, timeout=15000)
