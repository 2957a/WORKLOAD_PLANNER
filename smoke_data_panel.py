from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page()
    errors=[];calls=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.expose_function('exchange_data',lambda action,sections:calls.append((action,sections)) or 'Тест экспорта завершён')
    page.goto((Path(__file__).parent/'webui/planner.html').resolve().as_uri())
    page.evaluate('window.pywebview={api:{exchange_data}};dataPanel()')
    assert page.locator('[name=exportSection]:checked').count()==6
    page.locator('#exportAll').uncheck()
    assert page.locator('[data-exchange=export]').is_disabled()
    page.locator('[value=employees]').check()
    page.locator('[data-exchange=export]').click()
    page.get_by_role('status').filter(has_text='Тест экспорта завершён').wait_for()
    assert calls==[('export',['employees'])]
    page.locator('[value=execution]').check()
    assert page.locator('[value=tasks]').is_checked()
    assert page.locator('[value=catalog]').is_checked()
    assert page.locator('[value=lines]').is_disabled()
    assert page.locator('[data-action=backup]').count()==1
    assert not errors,errors
    browser.close()
    print('Data panel smoke OK')
