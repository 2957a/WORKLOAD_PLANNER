import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch, Mock
import catalog_io
import planner
import templates
from web_frontend import DesktopAPI


class Exchange(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.file = self.home / "Defaults/templates.json"
        self.file.parent.mkdir()
        self.path = self.home / "user" / "planner.sqlite3"
        self.api = DesktopAPI(self.home / "source.sqlite3", None, None)
        self.api.save_employee(None, "Private", "40")
        self.api.save_task(
            None, "Confidential", 1, None, "2026-01-05", "2026-01-06", "15"
        )
        for title in ["ТЗ", "Проверка", "Модель"]:
            self.api.save_template(
                None, title, "Проект", "2", templates.DAYS, "20", "", "#2177df"
            )
        self.api.save_project_template(None, "Краткий", [1, 3])
        with closing(planner.connect(self.api._path)) as db:
            catalog_io.export_catalog(db, self.file)

    def test_isolated(self):
        raw = self.file.read_text(encoding="utf-8")
        self.assertNotIn("Private", raw)
        self.assertNotIn("Confidential", raw)
        for path in [self.path, self.home / "other.sqlite3"]:
            self.assertIsNone(catalog_io.initialize(path, self.home))
            view = DesktopAPI(path, None, None).load()
            self.assertEqual(view["projects"][1]["ids"], [1, 3])
            self.assertEqual(view["tasks"], [])
            self.assertEqual(view["employees"], [])
            self.assertEqual(len(view["catalog"]), 3)
        api = DesktopAPI(self.path, None, None)
        api.remove_template(1)
        catalog_io.initialize(self.path, self.home)
        self.assertEqual(len(api.load()["catalog"]), 2)
        self.assertEqual(
            len(DesktopAPI(self.home / "other.sqlite3", None, None).load()["catalog"]),
            3,
        )

    def test_invalid(self):
        data = json.loads(self.file.read_bytes())
        data["projects"][1]["ids"] = [999]
        self.file.write_text(json.dumps(data))
        self.assertTrue(catalog_io.initialize(self.path, self.home))
        self.assertFalse(self.path.exists())

    def test_manual(self):
        api = DesktopAPI(self.path, None, None)
        api.save_employee(None, "Локальный", "30")
        api.save_template(None, "Другое", "", "1", templates.DAYS, "15", "", "#2177df")
        dialog = Mock()
        copy = self.home / "copy.sqlite3"
        out = self.home / "export.json"
        dialog.create_file_dialog.side_effect = [
            [str(self.file)],
            [str(self.file)],
            str(copy),
            str(out),
        ]
        with patch.dict("sys.modules", webview=Mock(windows=[dialog])):
            for action in ["import", "import", "database", "export"]:
                self.assertTrue(
                    api.manage_data(action).startswith(("Добавлено", "Сохранено"))
                )
        self.assertEqual(len(list((self.path.parent / "Backups").glob("*.sqlite3"))), 2)
        self.assertEqual(len(catalog_io.read_catalog(out)[0]), 4)
        self.assertEqual(DesktopAPI(copy, None, None).load(), api.load())
        self.assertEqual(api.load()["projects"][1]["ids"], [2, 4])

    def test_conflict_rolls_back(self):
        api = DesktopAPI(self.path, None, None)
        api.save_template(None, "Модель", "", "1", templates.DAYS, "5", "", "#2177df")
        with closing(planner.connect(self.path)) as db:
            with self.assertRaises(ValueError):
                catalog_io.merge(db, catalog_io.read_catalog(self.file))
        self.assertEqual(len(api.load()["catalog"]), 1)
