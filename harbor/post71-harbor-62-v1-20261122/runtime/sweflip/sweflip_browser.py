"""Stable verifier helper; source and databases are absent from this container."""
from contextlib import contextmanager
import json
import base64
import os
from pathlib import Path
import uuid
from playwright.sync_api import sync_playwright

BASE_URL = 'http://127.0.0.1:13200'


def assert_visible_meaning(scope, requirement, context=None):
    """Defer only a visible-language obligation to the trusted host evaluator.

    No model credentials or inference network are present in this browser.
    A provisional pytest pass is not final until the controller judges evidence.
    """
    test = os.environ.get('PYTEST_CURRENT_TEST', '').split(' (', 1)[0]
    if not test.startswith('tests/test_sweflip_'):
        raise RuntimeError('Semantic assertion outside a named trusted probe')
    folder = Path('/results/semantic-assertions')
    folder.mkdir(exist_ok=True)
    text = scope.locator('body').inner_text() if hasattr(scope, 'url') else scope.inner_text()
    if len(text) > 80000:
        raise RuntimeError('Semantic evidence too large; refusing truncated evidence')
    screenshot=scope.screenshot(type='jpeg', quality=75, animations='disabled')
    (folder / (uuid.uuid4().hex + '.json')).write_text(json.dumps(dict(test=test,
        requirement=requirement, visible_text=text, context=context,
        screenshot_base64=base64.b64encode(screenshot).decode()), ensure_ascii=False))


@contextmanager
def browser_page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path='/usr/bin/chromium', headless=True,
            args=['--no-sandbox', '--disable-dev-shm-usage'])
        context = browser.new_context(viewport={"width": 1920, "height": 1200})
        page = context.new_page()
        page.set_default_timeout(15000)
        try:
            yield page
        finally:
            context.close()
            browser.close()
