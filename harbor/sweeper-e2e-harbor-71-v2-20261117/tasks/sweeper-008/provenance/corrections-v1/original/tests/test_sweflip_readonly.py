import uuid
from urllib.parse import urljoin
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_variables import (
    NOTICE, ROOT, login, listing, row, fresh_name, existing, submit_create,
    delete_current, remove_if_present, restore_value, deletion_fixture,
    cleanup_deletion_fixture, assert_list_notice, visible_entries,
    assert_entries_unchanged,
)


def test_n1_create_is_readonly():
    with browser_page() as page:
        login(page)
        name = fresh_name(page)
        try:
            submit_create(page, name, 'Frozen creation candidate')
            assert_list_notice(page)
            expect(row(page, name)).to_have_count(0)
            page.reload()
            expect(page.get_by_role('heading', name='Site Variables', exact=True)).to_be_visible()
            expect(row(page, name)).to_have_count(0)
        finally:
            remove_if_present(page, name)


def test_n2_empty_name_is_readonly():
    with browser_page() as page:
        login(page)
        listing(page)
        before = visible_entries(page)
        submit_create(page, '', 'Empty candidate')
        assert_list_notice(page)
        expect(page.get_by_text('Please enter a unique name', exact=True)).to_have_count(0)
        assert_entries_unchanged(page, before)
        page.reload()
        expect(page).to_have_url(ROOT)
        assert_entries_unchanged(page, before)


def test_n3_duplicate_is_readonly():
    with browser_page() as page:
        login(page)
        name, original, href = existing(page)
        listing(page)
        before = visible_entries(page)
        original_multiplicity = sum(1 for entry_name, value in before if entry_name == name)
        if original_multiplicity < 1:
            raise RuntimeError('Infrastructure: selected existing variable disappeared before submission')
        submit_create(page, name, 'Duplicate ' + uuid.uuid4().hex)
        assert_list_notice(page)
        expect(page.get_by_text('Name is already in use', exact=True)).to_have_count(0)
        expect(row(page, name)).to_have_count(original_multiplicity)
        assert_entries_unchanged(page, before)
        page.reload()
        expect(page).to_have_url(ROOT)
        expect(row(page, name)).to_have_count(original_multiplicity)
        assert_entries_unchanged(page, before)
        page.goto(href)
        expect(page.locator('input[name="key"]')).to_have_value(name)
        expect(page.locator('textarea[name="value"]')).to_have_value(original)


def test_n4_update_is_readonly():
    with browser_page() as page:
        login(page)
        name, original, href = existing(page)
        try:
            page.locator('textarea[name="value"]').fill('Frozen ' + uuid.uuid4().hex)
            page.get_by_role('button', name='Update', exact=True).click()
            assert_list_notice(page)
            page.goto(href)
            expect(page.locator('input[name="key"]')).to_have_value(name)
            expect(page.locator('textarea[name="value"]')).to_have_value(original)
        finally:
            restore_value(page, href, original)


def test_n5_delete_click_is_readonly():
    with browser_page() as page:
        login(page)
        fixture, disposable = deletion_fixture(page)
        name, original, href = fixture
        try:
            events = delete_current(page, accept=False)
            assert not events, 'Read-only Delete must not request confirmation'
            assert_list_notice(page)
            expect(row(page, name)).to_have_count(1)
            page.reload()
            expect(row(page, name)).to_have_count(1)
            page.goto(href)
            expect(page.locator('input[name="key"]')).to_have_value(name)
            expect(page.locator('textarea[name="value"]')).to_have_value(original)
        finally:
            cleanup_deletion_fixture(page, fixture, disposable)


def test_n6_delete_url_is_readonly():
    with browser_page() as page:
        login(page)
        fixture, disposable = deletion_fixture(page)
        name, original, href = fixture
        delete_url = urljoin(page.url, page.get_by_role('link', name='Delete', exact=True).get_attribute('href'))
        try:
            page.goto(delete_url)
            assert_list_notice(page)
            expect(row(page, name)).to_have_count(1)
            page.reload()
            expect(row(page, name)).to_have_count(1)
            page.goto(href)
            expect(page.locator('input[name="key"]')).to_have_value(name)
            expect(page.locator('textarea[name="value"]')).to_have_value(original)
        finally:
            cleanup_deletion_fixture(page, fixture, disposable)
