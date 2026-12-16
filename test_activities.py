import tempfile
import unittest
from pathlib import Path
from web_frontend import DesktopAPI


class Activities(unittest.TestCase):
    def test_yearly_override(self):
        with tempfile.TemporaryDirectory() as folder:
            api = DesktopAPI(Path(folder) / "planner.sqlite3", None, "test")
            self.assertEqual(api.load()["activities"], {})
            self.assertIsNone(api.save_fund(2027, 1972, 192, 80, 1))
            rows = [["Работа", 30, 60, 2, i] for i in range(4)]
            self.assertIsNone(api.save_activities(2027, [], rows))
            self.assertTrue(api.save_activities(2027, [], []))
            self.assertTrue(api.save_activities(2027, rows, [["Долго", 600, 600, 1, 0]]))
            self.assertIsNone(api.save_fund(2027, 1970, 192, 80, 0))
            data = api.load()
            self.assertEqual(data["activities"][2027], rows)
            self.assertAlmostEqual(data["funds"][2027]["routine"], 1.88125)
            self.assertIsNone(api.save_activities(2027, rows, []))
            self.assertEqual(api.load()["funds"][2027]["routine"], 1)
