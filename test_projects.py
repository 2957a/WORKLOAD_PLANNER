import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from web_frontend import DesktopAPI
import templates
import planner


class Projects(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "planner.sqlite3"
        self.api = DesktopAPI(self.path, None, "test")
        self.assertIsNone(self.api.save_employee(None, "Инженер", "40"))
        for title in ["ТЗ", "Профиль", "Эскиз"]:
            self.assertIsNone(
                self.api.save_template(
                    None, title, "Проект", "2", templates.DAYS, "25", "", "#336699"
                )
            )
        self.data = self.api.load()

    def create(self):
        return self.api.create_project(
            "Размер", 1, "2027-01-02", [1, 3], self.data["catalog"]
        )

    def test_product_lines(self):
        self.assertIsNone(self.api.save_line(None, "Зима"))
        self.assertTrue(self.api.save_line(None, "зима"))
        line = self.api.load()["lines"][0][0]
        root = self.api.create_project(
            "Размер", 1, "2027-01-02", [1], self.data["catalog"], line=line
        )["id"]
        self.assertTrue(self.api.save_line(line, None))
        self.assertIsNone(self.api.save_line(line, "Лето"))
        data = self.api.load()
        self.assertEqual(data["assignments"], {root: line})
        self.assertEqual(data["lines"][0][1], "Лето")
        self.assertIn(
            "error",
            self.api.create_project(
                "Размер", 1, "2027-01-02", [1], self.data["catalog"], line=999
            ),
        )
        self.assertEqual(self.api.load()["tasks"], data["tasks"])
        self.assertTrue(
            self.api.save_task(
                *data["tasks"][0][:6], str(data["tasks"][0][6]),
                options={
                    "expected": [list(t) for t in data["tasks"]],
                    "line": None,
                    "color": "#2177df",
                }
            )
        )
        self.assertEqual(self.api.load()["assignments"], {root: line})
        self.assertIsNone(self.api.remove_task(root))
        self.assertIsNone(self.api.save_line(line, None))

    def test_common_task(self):
        details = {"owner": 1, "start": "2027-01-01"}
        self.assertIsNone(self.api.save_line(None, "Зима", details))
        data = self.api.load()
        line = data["lines"][0][0]
        self.assertEqual(data["lineSettings"][line], (1, "2027-01-01"))
        options = {"line": line, "common": True, "expected": [], "color": "#2177df"}
        self.assertIsNone(self.api.save_task(
            None, "Концепция", 1, None, "2027-01-04", "2027-01-08", "40", options=options
        ))
        data = self.api.load()
        key, = data["common"]
        self.assertEqual(data["assignments"][key], line)
        self.assertIsNone(self.api.save_task(
            None, "Эскиз", 1, key, "2027-01-04", "2027-01-05", "20"
        ))
        self.assertEqual([r[4] for r in self.api.load()["rows"]], [0, 20])
        self.assertIsNone(self.api.remove_task(key))
        self.assertEqual(self.api.load()["common"], [])
        self.assertIsNone(self.api.save_line(line, None))

    def test_roundtrip(self):
        self.assertEqual(self.data["projects"][0]["ids"], [1, 2, 3])
        self.assertIsNone(self.api.save_project_template(None, "Комплект", [1, 3]))
        key = self.api.load()["projects"][-1]["id"]
        self.assertIsNone(self.api.save_project_template(key, "Другой", [1, 3]))
        self.assertEqual(
            DesktopAPI(self.path, None, None).load()["projects"][-1]["name"], "Другой"
        )
        self.assertIn("id", self.create())
        self.assertIsNone(self.api.save_project_template(key, "", None))
        root, first, last = self.api.load()["tasks"]
        self.assertEqual(first[4:6], ("2027-01-04", "2027-01-05"))
        self.assertEqual(last[4:6], ("2027-01-06", "2027-01-07"))
        self.assertEqual(root[5], last[5])
        self.assertIsNone(self.api.remove_template(3))
        with closing(planner.connect(self.path)) as db:
            self.assertEqual(templates.norm(db, last[0]).name, "Эскиз")
            self.assertEqual(templates.task_color(db, last[0]), "#336699")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_rollback(self):
        with closing(planner.connect(self.path)) as db, db:
            db.execute(
                "CREATE TRIGGER reject_step BEFORE INSERT ON tasks WHEN NEW.name='Эскиз' BEGIN SELECT RAISE(ABORT,'stop'); END"
            )
        self.assertIn("error", self.create())
        self.assertEqual(self.api.load()["tasks"], [])
        self.assertIsNotNone(self.api.save_project_template(None, "Тест", []))
        self.api.remove_template(3)
        self.assertIn("error", self.create())

    def test_manual_and_shift(self):
        self.create()
        tasks = self.api.load()["tasks"]
        options = dict(expected=[list(t) for t in tasks], color="#2266ff", shift=True)
        self.assertIsNone(
            self.api.save_task(
                1, "Размер", 1, None, "2027-01-09", "2027-01-14", "0", None, options
            )
        )
        self.assertEqual(self.api.load()["tasks"][1][4], "2027-01-11")
        self.assertIsNotNone(
            self.api.save_task(
                1, "Старое", 1, None, "2027-01-09", "2027-01-14", "0", None, options
            )
        )
        options.update(
            expected=[list(t) for t in self.api.load()["tasks"]],
            template=self.data["catalog"][0],
        )
        self.assertIsNone(
            self.api.save_task(
                None, "Работа", 1, 1, "2027-01-11", "2027-01-11", "12,5", 1, options
            )
        )
        row = self.api.load()["tasks"][-1]
        self.assertEqual(row[5:], ("2027-01-11", 12.5))
        with closing(planner.connect(self.path)) as db:
            self.assertEqual(templates.norm(db, row[0]).hours, 25)
