import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from web_frontend import DesktopAPI

with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    api=DesktopAPI(Path(folder)/'planner.sqlite3',None,'test')
    assert api.save_employee(None,'Инженер','40') is None
    assert api.save_line(None,'Линейка') is None
    line=api.load()['lines'][0][0]
    assert api.save_task(None,'Проект',1,None,'2026-12-01','2026-12-30','0',options={'line':line,'expected':[],'color':'#3072dc'}) is None
    task=api.load()['tasks'][0][0]
    assert api.save_task(None,'Этап',1,task,'2026-12-02','2026-12-10','10') is None
    browser=pw.chromium.launch()
    p=browser.new_page(); errors=[]
    p.on('pageerror',lambda error:errors.append(str(error)))
    p.expose_function('load',lambda:json.loads(json.dumps(api.load())))
    p.goto((Path(__file__).parent/'webui/planner.html').resolve().as_uri())
    p.evaluate('async()=>{window.pywebview={api:{load}};page=3;card=true;await refreshDatabase()}')
    p.evaluate(f'selectedTimelineLine={line};sel=-1;draw()')
    assert 'Проект' in p.locator('aside .card-timeline').inner_text()
    p.evaluate('selectedTimelineLine=null;sel=0;draw()')
    assert 'Этап' in p.locator('aside .card-timeline').inner_text()
    p.evaluate('sel=1;draw()')
    assert '02.12.2026' in p.locator('aside .timeline-plan').inner_text()
    assert 'Не указано' in p.locator('aside .timeline-planned').inner_text()
    assert p.locator('aside .timeline-columns').inner_text().split() == ['План', 'Факт']
    assert not errors,errors
    browser.close()
    print('Task, project and line timelines OK')
