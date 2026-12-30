import uuid
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_support import NAME, EDITOR, url, open_page, create, authored_lines, discover, rename, embed_case


def test_preserve_markdown_embed():
    embed_case(False)


def test_preserve_rename_body():
    with browser_page() as page:
        token = 'Body' + uuid.uuid4().hex[:12]
        old, new = token + 'Old', token + 'New'
        marker = token + 'UNCHANGED_BODY'
        create(page, old, marker + '\n', marker)
        rename(page, old, new, marker)
        open_page(page, new)
        expect(page.locator(NAME)).to_have_value(new)
        expect(page).to_have_url(url(new))
        expect(page.locator(EDITOR)).to_contain_text(marker)


def test_preserve_unrelated_wiki_navigation():
    with browser_page() as page:
        token = 'Nav' + uuid.uuid4().hex[:12]
        old, new, other, holder = token + 'Old', token + 'New', token + 'Other', token + 'Holder'
        marker, othermarker = token + 'BODY', token + 'OTHERBODY'
        create(page, old, marker + '\n', marker)
        create(page, other, othermarker + '\n', othermarker)
        original = ['[Managed separately](' + old + ')', '[[' + other + ']]', 'TAIL']
        create(page, holder, '\n\n'.join(original) + '\n', 'Managed separately')
        authored_lines(page, original, setup=True)
        discover(page, old, holder, marker)
        rename(page, old, new, marker)
        open_page(page, holder)
        page.locator(EDITOR).click()
        page.locator(EDITOR).press('Control+End')
        page.locator(NAME).click()
        link = page.get_by_role('link', name=other, exact=True)
        expect(link).to_be_visible(timeout=15000)
        expect(link).to_have_attribute('href', other)
        link.click()
        expect(page).to_have_url(url(other), timeout=15000)
        expect(page.locator(EDITOR)).to_contain_text(othermarker, timeout=15000)
