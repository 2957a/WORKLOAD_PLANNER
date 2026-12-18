"""Exercise employee HTML forms with the real SQLite API on temporary data."""
import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from web_frontend import DesktopAPI

with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    api = DesktopAPI(Path(folder) / 'test.sqlite3', None, 'test')
    browser = pw.chromium.launch()
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    for name in ('save_employee', 'archive_employee'):
        page.expose_function(name, getattr(api, name))
    page.expose_function('load', lambda: json.loads(json.dumps(api.load())))
    page.goto((Path(__file__).parent / 'webui/planner.html').resolve().as_uri())
    page.evaluate('''async()=>{
      window.pywebview={api:{load,save_employee,archive_employee}};
      page=0;
      await refreshDatabase();
      employeeAction('+ Добавить');
    }''')
    page.locator('#employeeName').fill('Тест HTML')
    page.locator('#employeeRole').fill('Конструктор')
    page.locator('#employeeTeam').fill('КБ')
    page.locator('#employeeCapacity').fill('20')
    page.locator('#employeeColor').fill('#ab1234')
    page.locator('#employeeNote').fill('Примечание')
    page.locator('dialog .primary').click()
    page.wait_for_function("!document.querySelector('dialog').open")
    page.locator('tr').filter(has_text='Тест HTML').dblclick()
    assert page.locator('#employeeTeam').input_value() == 'КБ'
    page.get_by_role('button', name='Отмена', exact=True).click()
    page.evaluate("employeeAction('Архив / вернуть')")
    page.locator('dialog .primary').click()
    page.wait_for_function("!document.querySelector('dialog').open")
    assert api.load()['employee_profiles'][1]['archived'] == 1
    page.evaluate("sel=0;employeeAction('Архив / вернуть')")
    page.locator('dialog .primary').click()
    page.wait_for_function("!document.querySelector('dialog').open")
    assert api.load()['employee_profiles'][1]['archived'] == 0
    assert not errors, errors
    browser.close()
    print('Employee HTML smoke OK')
