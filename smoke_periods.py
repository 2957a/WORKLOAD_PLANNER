import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from web_frontend import DesktopAPI

with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    api=DesktopAPI(Path(folder)/'planner.sqlite3',None,'test')
    api.save_employee(None,'Анна','40');api.save_employee(None,'Иван','40')
    api.save_task(None,'Работа',1,None,'2026-12-01','2026-12-02','20')
    browser=pw.chromium.launch();page=browser.new_page();errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.expose_function('load',lambda:json.loads(json.dumps(api.load())))
    page.expose_function('save_periods',api.save_periods)
    page.expose_function('save_period_fact',api.save_period_fact)
    page.goto((Path(__file__).parent/'webui/planner.html').resolve().as_uri())
    page.evaluate('async()=>{window.pywebview={api:{load,save_periods,save_period_fact}};page=2;await refreshDatabase();sel=0;draw()}')
    page.get_by_role('button',name='Периоды и исполнители').click()
    page.locator('[data-add]').first.click()
    page.locator('.period-person').nth(1).locator('input').fill('10')
    page.locator('#period-add').click()
    page.locator('[data-start]').nth(1).fill('2026-12-07')
    page.locator('[data-finish]').nth(1).fill('2026-12-08')
    page.locator('[data-fact]').first.click()
    page.locator('#period-fact').wait_for(state='visible')
    page.locator('#period-fact button').get_by_text('Отмена',exact=True).click()
    page.wait_for_function("!document.querySelector('dialog').open")
    saved=api.load()['task_periods'][1]
    assert len(saved)==2 and len(saved[0]['assignments'])==2
    result=page.evaluate("()=>({a:dayHours(Date.parse('2026-12-01')),gap:dayHours(Date.parse('2026-12-04')),b:dayHours(Date.parse('2026-12-07'))})")
    assert result=={'a':[4,2],'gap':[0,0],'b':[4,0]},result
    report=page.evaluate("()=>reportData('2026-12-01','2026-12-08',[0,1],0)")
    assert report['total'][0]==20, report['total']
    assert sum(row[3] for row in report['taskRows'])==20, report['taskRows']
    assert page.evaluate('annualNeed(2026).plan')==20
    page.evaluate("page=3;sel=0;foldedLines.clear();closed=[];anchorDate=Date.parse('2026-12-01');draw()")
    assert page.locator('.track[data-row="0"] .bar').count()==2, page.evaluate("({tasks,rowIds,filter,selectedLine,productLibrary,projectLines,folded:[...foldedLines],tree:lineTree()})")
    assert 'Анна, Иван' in page.locator('tbody tr .gridname').first.inner_text()
    page.get_by_text('Изменить',exact=True).first.click()
    page.get_by_role('button',name='Периоды и исполнители').click()
    page.locator('[data-fact]').first.click()
    page.locator('#period-fact [name=start]').fill('2026-12-01')
    page.locator('#period-fact [name=finish]').fill('2026-12-03')
    page.locator('#period-fact [name=progress]').fill('100')
    page.locator('#period-fact [name=spent]').fill('20')
    assert 'позже плана' in page.locator('.period-warning').inner_text()
    page.locator('#period-fact .primary').click()
    page.wait_for_function("!document.querySelector('dialog').open")
    assert api.load()['task_periods'][1][0]['assignments'][0]['actual_hours']==20
    assert api.load()['execution'][1]['finish'] is None
    assert not errors,errors
    browser.close();print('Multiple periods and workload OK')
