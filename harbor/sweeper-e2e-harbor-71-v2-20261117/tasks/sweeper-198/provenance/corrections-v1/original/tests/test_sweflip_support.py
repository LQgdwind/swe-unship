import re
from urllib.parse import urlencode, urlsplit, parse_qs
from playwright.sync_api import expect
from sweflip_browser import browser_page, BASE_URL

ADMIN = BASE_URL.rstrip('/') + '/admin/'
RETIRED = {'search', 'search_in', 'search_protocol', 'search_slashes'}


def navigate(page, route='', **params):
    page.goto(ADMIN + route + ('?' + urlencode(params) if params else ''))
    if page.locator('#username').is_visible():
        raise RuntimeError('Infrastructure: authenticated session was lost')
    page.locator('#main_table').wait_for(state='visible')


def data_rows(page):
    return page.locator('#main_table tbody tr').filter(has=page.locator('td.keyword'))


def records(page):
    result = {}
    for row in data_rows(page).all():
        key = row.locator('td.keyword').inner_text().strip()
        result[key] = {
            'url': row.locator('td.url small a').inner_text().strip(),
            'clicks': int(row.locator('td.clicks').inner_text().strip().replace(',', '')),
        }
    return result


def setup(page):
    page.goto(ADMIN)
    if page.locator('#username').is_visible():
        page.get_by_label('Username', exact=True).fill('rowan-phelps')
        page.get_by_label('Password', exact=True).fill('quietBay17!')
        page.locator('input[type=submit]').click()
    try:
        page.locator('#main_table').wait_for(state='visible')
        navigate(page, perpage=10000, sort_by='keyword', sort_order='asc')
        data = records(page)
        if not {'ozh', 'yourls', 'yourlsblog'} <= set(data):
            raise ValueError('required records missing')
        if data['ozh']['clicks'] != 0 or data['yourls']['clicks'] != 0 or data['yourlsblog']['clicks'] <= 1:
            raise ValueError('click fixture roles unavailable')
        if 'yourlsblog' in data['yourlsblog']['url'].lower():
            raise ValueError('scope fixture does not discriminate')
        if not ('yo' in 'yourlsblog' and 'blog' in 'yourlsblog' and 'yoblog' not in 'yourlsblog'):
            raise ValueError('wildcard fixture does not discriminate')
        if len(data) >= 10000:
            raise ValueError('complete list exceeds fixture capacity')
        return data
    except Exception as exc:
        raise RuntimeError('Infrastructure: login/list fixture establishment failed') from exc


def old_controls(page):
    expect(page.locator('#filter_form input[name=search]'), 'Historical Search for control exists').to_be_visible()
    expect(page.locator('#filter_form select[name=search_in]'), 'Historical Search in control exists').to_be_visible()


def submit_old(page, text, scope='keyword', limit='', direction='less', perpage=10000):
    old_controls(page)
    page.locator('input[name=search]').fill(text)
    page.locator('#search_in').select_option(scope)
    page.locator('#click_filter').select_option(direction)
    page.locator('input[name=click_limit]').fill(str(limit))
    page.locator('#sort_by').select_option('keyword')
    page.locator('#sort_order').select_option('asc')
    page.locator('input[name=perpage]').fill(str(perpage))
    page.locator('#submit-sort').click()
    page.locator('#main_table').wait_for(state='visible')


def sentence(page):
    return page.locator('p').filter(has_text=re.compile(r'^Searching for '))


def summary(page, first, last, total, clicks=None):
    text = f'Display {first} to {last} of {total} URLs'
    if clicks is not None:
        text += ', counting ' + format(clicks, ',') + (' click' if clicks == 1 else ' clicks')
    text += '.'
    expect(page.locator('p').filter(has_text=re.compile(r'^Display '))).to_have_text(text)


def membership(page, expected):
    assert set(records(page)) == set(expected), 'Complete list membership must match the selected contract'
    expect(data_rows(page), 'Data-row count must match membership without duplicate rows').to_have_count(len(expected))


def clean_url(url):
    assert not (RETIRED & set(parse_qs(urlsplit(url).query, keep_blank_values=True))), 'Retired search keys must not propagate'


def active_search(page):
    old_controls(page)
    expect(sentence(page), 'Historical active-search presentation exists').to_be_visible()
