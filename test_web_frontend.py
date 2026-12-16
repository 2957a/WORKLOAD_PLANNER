import tempfile
import unittest
from pathlib import Path

from web_frontend import DesktopAPI


class DesktopEmployeeTests(unittest.TestCase):
    def test_create_task_from_catalog(self):
        import sqlite3
        from contextlib import closing

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "planner.sqlite3"
            api = DesktopAPI(path, None, None)
            self.assertIsNone(api.save_employee(None, "Иванова", "40"))
            owner = api.load()["employees"][0][0]
            self.assertIsNone(api.save_template(None, "Проверка", "КД", "3", "Рабочие дни", "20", "", "#2177df"))
            item = api.load()["catalog"][0]
            self.assertEqual(item["total"], 12)
            self.assertIsNone(api.save_task(None, item["name"], owner, None, "2026-12-18", "2026-12-18", "20", item["id"]))
            task = api.load()["tasks"][0]
            self.assertEqual(task[5:], ("2026-12-22", 20))
            self.assertIsNone(api.save_task(None, "Следующий этап", owner, None, "2026-12-23", "2026-12-23", "20"))
            successor = api.load()["tasks"][1][0]
            self.assertIsNone(api.save_links(successor, [task[0]]))
            self.assertIsNotNone(api.save_links(task[0], [successor]))
            self.assertEqual(api.load()["links"], [(task[0], successor)])
            self.assertIsNone(api.save_execution(task[0], {
                "start": "2020-01-02", "finish": "", "progress": "50",
                "spent": "2,5", "reason": "Проверка",
            }))
            record = DesktopAPI(path, None, None).load()["execution"][task[0]]
            self.assertEqual((record["start"], record["progress"], record["spent"]), ("2020-01-02", 50, 2.5))
            self.assertIsNone(api.remove_template(item["id"]))
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT source_id FROM task_norms").fetchone(), (item["id"],))

    def test_employee_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "planner.sqlite3"
            api = DesktopAPI(path, None, None)
            self.assertEqual(api.load()["employees"], [])
            self.assertIsNone(api.save_employee(None, "Иванова", "37,5"))
            key, name, capacity = api.load()["employees"][0]
            self.assertEqual((name, capacity), ("Иванова", 37.5))
            self.assertIsNone(api.save_employee(key, "Иванова А.", "40"))
            restarted = DesktopAPI(path, None, None)
            self.assertEqual(restarted.load()["employees"], [(key, "Иванова А.", 40)])
            self.assertIsNotNone(restarted.save_employee(key, "Иванова А.", "0"))
            self.assertIsNone(restarted.remove_employee(key))
            self.assertEqual(api.load()["employees"], [])
