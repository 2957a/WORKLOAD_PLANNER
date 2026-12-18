"""Verify the creation picker routes to the existing forms without changing data."""
import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from web_frontend import DesktopAPI

with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    api = DesktopAPI(Path(folder) / 'test.sqlite3', None, 'test')
    api.save_employee(None, 'Тест', '40')
    browser = pw.chromium.launch()
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.expose_function('load', lambda: json.loads(json.dumps(api.load())))
    page.goto((Path(__file__).parent / 'webui/planner.html').resolve().as_uri())
    page.evaluate('async()=>{window.pywebview={api:{load}};page=2;await refreshDatabase()}')
    page.get_by_role('button', name='Создать', exact=True).click()
    assert page.locator('[data-create-kind="common"]').is_disabled()
    page.locator('[data-create-cancel]').click()
    assert not page.locator('dialog').is_visible()
    api.save_line(None, 'Линейка')
    page.evaluate('refreshDatabase()')
    for kind in ('line', 'project', 'common', 'task'):
        page.get_by_role('button', name='Создать', exact=True).click()
        page.locator(f'[data-create-kind="{kind}"]').click()
        assert page.locator('#planForm').is_visible(), kind
        page.locator('#planForm button').get_by_text('Отмена', exact=True).click()
    assert not errors, errors
    browser.close()
    print('Create picker OK')
