import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from web_frontend import DesktopAPI

with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    api=DesktopAPI(Path(folder)/'planner.sqlite3',None,'test')
    api.save_employee(None,'Анна','40','','КБ','#3072dc','',0)
    api.save_employee(None,'Борис','20','','КБ','#3072dc','',0)
    api.save_employee(None,'Вера','40','','Другое','#3072dc','',0)
    api.save_task(None,'Работа Анны',1,None,'2026-12-01','2026-12-01','40')
    api.save_task(None,'Работа Бориса',2,None,'2026-12-01','2026-12-01','20')
    browser=pw.chromium.launch();page=browser.new_page();errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.expose_function('load',lambda:json.loads(json.dumps(api.load())))
    page.goto((Path(__file__).parent/'webui/planner.html').resolve().as_uri())
    page.evaluate('async()=>{window.pywebview={api:{load}};page=4;loadMode=1;await refreshDatabase()}')
    select=page.get_by_label('Сотрудник или отдел для годовой загрузки')
    assert select.locator('option[value="all"]').count()==1
    assert select.locator('option[value="team:КБ"]').count()==1
    select.select_option('team:КБ')
    result=page.evaluate("()=>heatmapGroupValue(new Date('2026-12-01T00:00:00Z'),heatmapTargets().find(t=>t.value==='team:КБ').indices)")
    assert result=={'count':12,'capacity':12,'pct':100},result
    page.get_by_role('gridcell',name='1 дек. · 12 ч · 100%').wait_for()
    select.select_option('all')
    result=page.evaluate("()=>heatmapGroupValue(new Date('2026-12-01T00:00:00Z'),heatmapTargets().find(t=>t.value==='all').indices)")
    assert result=={'count':12,'capacity':20,'pct':60},result
    page.get_by_role('gridcell',name='1 дек. · 12 ч · 60%').wait_for()
    select.select_option('employee:2')
    result=page.evaluate("()=>heatmapGroupValue(new Date('2026-12-01T00:00:00Z'),heatmapTargets().find(t=>t.value==='employee:2').indices)")
    assert result=={'count':4,'capacity':4,'pct':100},result
    page.get_by_role('gridcell',name='1 дек. · 4 ч · 100%').wait_for()
    assert not errors,errors
    browser.close();print('Heatmap employee, department and all OK')
