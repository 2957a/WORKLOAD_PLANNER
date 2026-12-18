import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from planner import connect
from web_frontend import DesktopAPI
import data_exchange as exchange


def demo(path):
    api = DesktopAPI(path, None, 'demo')
    for name, role, team, hours, color in [('Анна Примерова','Конструктор','КБ',40,'#3072dc'),('Иван Тестов','Технолог','Технологи',30,'#159b91'),('Ольга Образцова','Руководитель','КБ',20,'#8167cf')]:
        assert api.save_employee(None,name,hours,role,team,color,'Вымышленный сотрудник для проверки',0) is None
    assert api.save_template(None,'Разработка чертежей','КД',5,'Рабочие дни','20','Демонстрационный норматив','#3072dc') is None
    assert api.save_task(None,'Демонстрационный проект',1,None,'2026-12-14','2026-12-18','0') is None
    root=api.load()['tasks'][0][0]
    assert api.save_task(None,'Разработка чертежей',1,root,'2026-12-14','2026-12-18','20') is None
    task=api.load()['tasks'][1][0]
    assert api.save_execution(task,dict(start='2026-12-14',finish='',progress="25",spent="4",reason='Тестовый пример')) is None
    exchange.prepare(path)
    with closing(connect(path)) as db, db:
        db.execute("INSERT INTO product_lines(name) VALUES ('Учебная линейка')")
        db.execute('INSERT INTO project_lines VALUES (?,1)',(root,))
        db.execute('INSERT INTO annual_staffing VALUES (2027,1972,160,40,0.5)')
        db.execute("INSERT INTO routine_activities VALUES (2027,0,'Планёрка',15,30,1,0)")
    return api


class ExchangeTests(unittest.TestCase):
    def test_roundtrip_all_and_protect_existing(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder);source=folder/'source.sqlite3';target=folder/'target.sqlite3';export=folder/'all.json'
            demo(source)
            exchange.export_data(source,export,list(exchange.GROUPS))
            exchange.import_data(target,export)
            again=folder/'again.json';exchange.export_data(target,again,list(exchange.GROUPS))
            self.assertEqual(exchange.read_data(export)['tables'],exchange.read_data(again)['tables'])
            with self.assertRaises(ValueError):exchange.import_data(target,export)

    def test_selective_and_rollback(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder);source=folder/'source.sqlite3';export=folder/'part.json'
            demo(source)
            exchange.export_data(source,export,['employees'])
            self.assertEqual(set(exchange.read_data(export)['tables']),{'employees','employee_profiles'})
            target=folder/'new.sqlite3';exchange.import_data(target,export)
            self.assertEqual(len(DesktopAPI(target,None,None).load()['employees']),3)
            exchange.export_data(source,export,['tasks'])
            doc=exchange.read_data(export)
            self.assertNotIn('execution',doc['tables'])
            target2=folder/'tasks.sqlite3';exchange.import_data(target2,export)
            self.assertEqual(len(DesktopAPI(target2,None,None).load()['tasks']),2)
            doc['tables']['tasks']['rows'][0][2]=9999
            export.write_text(json.dumps(doc),encoding='utf-8')
            broken=folder/'broken.sqlite3'
            with self.assertRaises(ValueError):exchange.import_data(broken,export)
            self.assertEqual(DesktopAPI(broken,None,None).load()['employees'],[])


if __name__=='__main__':unittest.main()
