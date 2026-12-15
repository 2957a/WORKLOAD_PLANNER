import unittest
from datetime import date
import planner as p
from display_options import select_rows
from templates import Template, DAYS, WEEKS


class DisplayTests(unittest.TestCase):
    def test_numeric_order_and_combined_filters(self):
        a = Template(1, "Длинная\nзадача", "Расчёт", 1, WEEKS, 40, "")
        b = Template(2, "Другая", "Расчёт", 2, DAYS, 10, "профиль", "#e5c568")
        c = Template(3, "Третья", "Анализ", 12, DAYS, 20, "")
        self.assertEqual(
            select_rows([a, b, c], "", None, None, "duration", False), [b, a, c]
        )
        self.assertEqual(
            select_rows([a, b, c], "ПРОФИЛЬ", "Расчёт", b.color, "total", True), [b]
        )
        self.assertEqual(
            select_rows([a, b, c], "длинная задача", None, None, None, False), [a]
        )
        self.assertEqual(
            select_rows([a, b, c], "", "Расчёт", c.color, "total", True), [a]
        )

    def test_week_details_agree_with_cells(self):
        es = [(1, "А", 40), (2, "Б", 20)]
        week = date(2026, 1, 26)
        ts = [
            (1, "Проект", 1, None, "2026-01-26", "2026-02-04", 40),
            (2, "Этап", 1, 1, "2026-01-26", "2026-02-04", 40),
            (3, "Профиль", 1, 2, "2026-01-26", "2026-01-30", 40),
            (4, "Чертёж", 1, 1, "2026-01-29", "2026-02-02", 15),
            (5, "Проверка", 2, None, "2026-01-30", "2026-02-02", 20),
            (6, "Выходной", 2, None, "2026-01-31", "2026-02-01", 25),
        ]
        self.assertEqual(list(p.load_rows(es, ts, [week]))[0][1][0][1], "115%")
        self.assertEqual(p.week_details(es, ts, week, 1)[0][2], "Проект")
        for (name, cap, values), key, hours in zip(
            p.planned_hours(es, ts, [week]), [1, 2, None], [46, 4, 50]
        ):
            self.assertEqual(
                sum(r[-1] for r in p.week_details(es, ts, week, key)), hours
            )
            self.assertEqual(values[0], hours)
        self.assertEqual(p.week_details(es, ts, date(2027, 1, 4), None), [])
