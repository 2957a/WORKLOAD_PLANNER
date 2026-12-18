import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from web_frontend import DesktopAPI

with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    api=DesktopAPI(Path(folder)/'test.sqlite3',None,'test')
    for i in range(5):
        api.save_employee(None,f'Employee {i}','40')
        api.save_template(None,f'Template {i}','Test','1','Рабочие дни','10','','#3072dc')
        api.save_task(None,f'Task {i}',i+1,None,'2026-12-14','2026-12-18','10')
    browser=pw.chromium.launch()
    p=browser.new_page();errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.expose_function('load',lambda:json.loads(json.dumps(api.load())))
    p.goto((Path(__file__).parent/'webui/planner.html').resolve().as_uri())
    p.evaluate('async()=>{window.pywebview={api:{load}};page=0;await refreshDatabase()}')
    p.evaluate('''()=>{
      projectLibrary=Array.from({length:5},(_,i)=>({id:i+1,name:'Project '+i,ids:[],dynamic:false}));
      activityYear=2027;activityYears[2027]=Array.from({length:5},(_,i)=>['Activity '+i,10,20,1,0]);
    }''')
    for tab in (0,1,2,3,5,6):
        p.evaluate(f'page={tab};sel=-1;draw()')
        rows=p.locator('main tbody tr')
        rows.nth(0).locator('td').first.click()
        rows.nth(2).locator('td').first.click(modifiers=['Control'])
        assert p.locator('main tr.multi-selected').count()==2
        rows.nth(4).locator('td').first.click(modifiers=['Shift'])
        assert p.locator('main tr.multi-selected').count()==3
        rows.nth(3).locator('td').first.click(modifiers=['Control'])
        assert p.locator('main tr.multi-selected').count()==2
        rows.nth(1).locator('td').first.click()
        assert p.locator('main tr.multi-selected').count()==1
    assert not errors,errors
    browser.close()
    print('Ctrl/Shift selection OK: six table tabs')
