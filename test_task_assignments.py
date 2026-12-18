import sqlite3
import unittest
import task_assignments


class AssignmentValidationTests(unittest.TestCase):
    def test_api_roundtrip_periods_fact_and_export(self):
        import tempfile
        from pathlib import Path
        from web_frontend import DesktopAPI
        import data_exchange
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'a.sqlite3'; api=DesktopAPI(path,None,'test')
            self.assertIsNone(api.save_employee(None,'Один','40'))
            self.assertIsNone(api.save_employee(None,'Два','40'))
            self.assertIsNone(api.save_task(None,'Этап',1,None,'2026-12-01','2026-12-04','20'))
            periods=[{'start':'2026-12-01','finish':'2026-12-02','assignments':[{'employee':1,'weekly_hours':20},{'employee':2,'weekly_hours':10}]}, {'start':'2026-12-07','finish':'2026-12-08','assignments':[{'employee':1,'weekly_hours':30}]}]
            self.assertIsNone(api.save_periods(1,periods))
            saved=api.load()['task_periods'][1]
            self.assertEqual(len(saved),2)
            self.assertIsNone(api.save_period_fact(saved[0]['id'],1,{'start':'2026-12-01','finish':'2026-12-02','progress':'100','spent':'4','reason':''}))
            self.assertIsNone(api.load()['execution'][1]['finish'])
            f=Path(folder)/'export.json';data_exchange.export_data(path,f,list(data_exchange.GROUPS))
            dest=Path(folder)/'b.sqlite3';data_exchange.import_data(dest,f)
            imported=DesktopAPI(dest,None,'test').load()['task_periods'][1]
            self.assertEqual(imported[0]['assignments'][0]['actual_hours'],4)
            self.assertEqual(len(imported[0]['assignments']),2)
    def test_adjacent_periods_and_personal_hours(self):
        periods = [
            {'start':'2027-06-01', 'finish':'2027-06-02', 'assignments':[{'employee':1,'weekly_hours':'20'},{'employee':2,'weekly_hours':'10,5'}]},
            {'start':'2027-06-03', 'finish':'2027-06-04', 'assignments':[{'employee':1,'weekly_hours':'30'}]},
        ]
        self.assertEqual(len(task_assignments.validate(periods)), 2)
        periods[1]['start'] = '2027-06-02'
        with self.assertRaises(ValueError):
            task_assignments.validate(periods)

    def test_assignment_foreign_key_protects_employee(self):
        db = sqlite3.connect(':memory:')
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('CREATE TABLE tasks(id INTEGER PRIMARY KEY)')
        db.execute('CREATE TABLE employees(id INTEGER PRIMARY KEY)')
        task_assignments.ensure(db)
        db.execute('INSERT INTO tasks VALUES (1)')
        db.execute('INSERT INTO employees VALUES (1)')
        db.execute("INSERT INTO task_periods VALUES (1,1,'2027-06-01','2027-06-04')")
        db.execute('INSERT INTO period_assignments(period,employee,weekly_hours) VALUES (1,1,20)')
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute('DELETE FROM employees WHERE id=1')
        db.close()
