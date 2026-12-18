import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from web_frontend import DesktopAPI

with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    api=DesktopAPI(Path(folder)/'planner.sqlite3',None,'test')
    api.save_employee(None,'Инженер','40')
    api.save_task(None,'Проект',1,None,'2026-12-01','2026-12-30','0')
    api.save_task(None,'Этап',1,1,'2026-12-02','2026-12-10','10')
    browser=pw.chromium.launch();page=browser.new_page(viewport={'width':1500,'height':900});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.expose_function('load',lambda:json.loads(json.dumps(api.load())))
    page.goto((Path(__file__).parent/'webui/planner.html').resolve().as_uri())
    page.evaluate('async()=>{window.pywebview={api:{load}};page=3;await refreshDatabase()}')
    assert page.get_by_role('button',name='Удалить',exact=True).is_disabled()
    assert page.locator('summary').get_by_text('Изменить').get_attribute('aria-disabled')=='true'
    page.get_by_text('＋ Создать',exact=True).click()
    assert page.get_by_role('button',name='+ Задача',exact=True).is_visible()
    assert page.get_by_role('button',name='+ Проект',exact=True).is_visible()
    page.get_by_text('＋ Создать',exact=True).click()
    page.evaluate('sel=0;draw()')
    page.get_by_text('Изменить',exact=True).first.click()
    assert page.get_by_role('button',name='Изменить',exact=True).is_visible()
    assert page.get_by_role('button',name='Периоды и исполнители').count()==0
    page.evaluate('sel=1;draw()')
    page.get_by_text('Изменить',exact=True).first.click()
    assert page.get_by_role('button',name='Периоды и исполнители').is_visible()
    page.evaluate('sel=-1;draw()')
    page.get_by_text('Вид',exact=True).click()
    assert page.get_by_role('button',name='Только проекты').is_visible()
    assert page.get_by_role('button',name='Сбросить фильтры').is_disabled()
    assert not errors,errors
    browser.close();print('Gantt toolbar OK')
