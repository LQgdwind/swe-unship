import re
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL
from test_sweflip_support import fresh, login, form, upload, result, ordinary_field


def test_inventory_separator_category_override():
    with browser_page() as page:
        login(page)
        name, description = fresh('FLIP'), fresh('Description')
        form(page, delimiter=',')
        upload(page, ['name', 'description', 'category'], [name, description, fresh('UnusedCategory')], ',')
        result(page, name)
        expect(page.get_by_text(description, exact=True)).to_be_visible()
        expect(ordinary_field(page, 'Category')).to_have_text(re.compile(r'^\s*SMD Passives\s*$'))
        expect(page.get_by_text(name, exact=True).first).to_be_visible()


def test_review_marking_overrides_file():
    with browser_page() as page:
        login(page)
        name = fresh('FLIP')
        form(page)
        page.locator('#import_part_needs_review').check()
        upload(page, ['name', 'needs_review'], [name, '0'])
        result(page, name)
        expect(page.get_by_text('Needs review', exact=True)).to_be_visible()


def test_ordinary_footprint_creation_boundaries():
    with browser_page() as page:
        login(page)
        name, footprint = fresh('FLIP'), fresh('Footprint')
        form(page)
        upload(page, ['name', 'footprint'], [name, footprint])
        result(page, name)
        expect(ordinary_field(page, 'Footprint')).to_have_text(re.compile(r'^\s*' + re.escape(footprint) + r'\s*$'))
        name, missing = fresh('FLIP'), fresh('MissingFootprint')
        form(page)
        page.locator('#import_create_unknown_datastructures').uncheck()
        upload(page, ['name', 'footprint'], [name, missing])
        result(page, name)
        expect(ordinary_field(page, 'Footprint')).to_have_text(re.compile(r'^\s*-\s*$'))


def test_missing_category_validation():
    with browser_page() as page:
        login(page)
        name = fresh('FLIP')
        form(page, category=False)
        upload(page, ['name'], [name])
        expect(page.get_by_text(re.compile(re.escape(name) + r':.*category:.*Please select a valid category!', re.S))).to_be_visible()
