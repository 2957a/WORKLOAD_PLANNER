import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch
import planner as p


class PlannerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "проверка.sqlite3"
        self.db = p.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.executescript("""
        INSERT INTO employees VALUES(1,'Тест',40);
        INSERT INTO tasks VALUES(1,'А',1,NULL,'2025-12-29','2026-01-02',40);
        INSERT INTO tasks VALUES(2,'Б',1,1,'2025-12-29','2026-01-02',40);
        INSERT INTO tasks VALUES(3,'В',1,2,'2025-12-29','2026-01-02',40);
        """)
        messages = patch.object(p, "messagebox")
        self.box = messages.start()
        self.addCleanup(messages.stop)
        self.box.askyesno.return_value = True
        self.app = Mock(db=self.db)
        self.app.year.get.return_value = "2026"
        self.app.apply_change = lambda action, parent: p.App.apply_change(
            self.app, action, parent
        )
        self.app.refresh.side_effect = self.refresh
        self.refresh()

    def refresh(self):
        self.app.rows = p.snapshot(self.db)

    def form(self, method, i):
        method(self.app, i)
        _, fields, save = self.app.dialog.call_args.args
        defaults = {k: str(v) for k, _, v, _ in fields}
        return lambda **changes: save({**defaults, **changes})

    def move(self):
        self.form(p.App.edit_task, 1)(start="05.01.2026", finish="09.01.2026")

    def test_move_and_reopen(self):
        self.move()
        with closing(p.connect(self.path)) as db:
            self.assertEqual([t[4] for t in p.snapshot(db)[1]], ["2026-01-05"] * 3)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_declined_shift(self):
        self.box.askyesno.return_value = False
        self.move()
        self.assertEqual(p.snapshot(self.db)[1][1:], self.app.rows[1][1:])

    def test_overflow_then_save(self):
        self.db.execute("UPDATE tasks SET finish='9999-12-31' WHERE id=3")
        self.db.commit()
        self.refresh()
        with self.assertRaisesRegex(ValueError, "Перенос"):
            self.move()
        self.assertFalse(self.db.in_transaction)
        self.form(p.App.edit_employee, 1)(capacity="37,5")
        es, ts = p.snapshot(self.db)
        self.assertEqual(es[0][2], 37.5)
        self.assertEqual(ts, self.app.rows[1])

    def test_mid_write_failure(self):
        self.db.executescript("""CREATE TRIGGER fail BEFORE UPDATE ON tasks
          WHEN OLD.id=3 BEGIN SELECT RAISE(ABORT,'test'); END;""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.move()
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(p.snapshot(self.db), self.app.rows)

    def test_concurrent_cycle(self):
        self.db.execute("UPDATE tasks SET parent=NULL WHERE id=2")
        self.db.commit()
        self.refresh()
        save = self.form(p.App.edit_task, 1)
        with closing(p.connect(self.path)) as other:
            other.execute("UPDATE tasks SET parent=1 WHERE id=2")
            other.commit()
        with self.assertRaises(p.Conflict):
            save(parent="2 — Б")
        self.assertEqual(len(p.ordered_tasks(p.snapshot(self.db)[1])), 3)

    def test_cycle_rollback(self):
        with self.assertRaisesRegex(ValueError, "Цикл"):
            with p.write(self.db, self.app.rows):
                self.db.execute("UPDATE tasks SET parent=3 WHERE id=1")
        self.assertEqual(p.snapshot(self.db), self.app.rows)

    def test_delete(self):
        p.App.delete_employee(self.app, 1)
        self.box.showwarning.assert_called_once()
        p.App.delete_task(self.app, 2)
        self.assertIn("снова", self.box.askyesno.call_args.args[1])
        self.assertEqual(len(self.app.rows[1]), 1)
        p.App.delete_task(self.app, 1)
        p.App.delete_employee(self.app, 1)
        self.assertEqual(p.snapshot(self.db), ([], []))

    def test_input(self):
        save = self.form(p.App.edit_task, 3)
        for changes in [
            dict(hours="nan"),
            dict(hours="-1"),
            dict(hours="1,2,3"),
            dict(start="29.02.2025"),
            dict(finish="28.12.2025"),
        ]:
            with self.assertRaises(ValueError):
                save(**changes)
        save(hours="20,5")
        self.assertEqual(p.snapshot(self.db)[1][-1][6], 20.5)

    def test_calendar(self):
        self.assertEqual([len(p.weeks_for(y)) for y in (2025, 2026)], [52, 53])
        week = p.weeks_for(2026)[-1]
        for start, end, hours in [
            ("2026-12-28", "2027-01-01", 40),
            ("2026-12-30", "2027-01-01", 24),
            ("2027-01-02", "2027-01-03", 0),
        ]:
            self.assertEqual(p.weekly((1, "", 1, None, start, end, 40), week), hours)

    def test_colors(self):
        for pct, color, label in [
            (0, "#f1f5f9", "0%"),
            (80, "#8bc8a5", "80%"),
            (80.1, "#e6b44a", ">80%"),
            (100, "#e6b44a", "100%"),
            (100.25, "#c03939", ">100%"),
        ]:
            self.assertEqual(p.load_cell(pct), (color, label))

    def test_group_load(self):
        self.app.et.get_children.return_value = ()
        self.app.tt.get_children.return_value = ()
        p.App.refresh(self.app)
        labels = [c.kwargs["text"] for c in self.app.load.create_text.call_args_list]
        self.assertEqual(labels.count("100%"), 2)
        self.assertEqual(labels.count("0%"), 104)

    def test_suggest(self):
        rows = self.app.rows[1]
        self.assertEqual(p.suggested_start(3, rows), p.D(2025, 12, 29))
        self.assertEqual(p.suggested_start(1, rows), p.D(2026, 1, 5))
        for end in ("2026-01-03", "2026-01-04", "2026-01-02"):
            self.assertEqual(
                p.suggested_start(1, rows + [(4, "Г", 1, 1, "2026-01-01", end, 10)]),
                p.D(2026, 1, 5),
            )

    def test_dates(self):
        self.assertEqual(p.display(p.parse("1.3.2027")), "01.03.2027")
        self.assertEqual(
            p.duration(p.parse("14.12.2026"), p.parse("25.12.2026")), (12, 10)
        )
        self.assertEqual(p.parse("29.02.2024"), p.D(2024, 2, 29))

    def test_segments(self):
        first = p.D(2026, 1, 5)
        last = p.D(2026, 1, 12)
        bounds = (p.D(2026, 1, 7), p.D(2026, 1, 9))
        self.assertEqual(
            list(p.segments(first, last, bounds, first, last)),
            [(0, 2, True), (2, 5, False), (5, 7, True)],
        )
        self.assertEqual(
            list(p.segments(first, first, bounds, first, last)), [(0, 1, True)]
        )

    def test_confirm_bounds(self):
        save = self.form(p.App.edit_task, 3)
        self.box.askyesno.return_value = False
        self.assertFalse(save(finish="5.1.2026"))
        self.assertEqual(p.snapshot(self.db), self.app.rows)
        self.box.askyesno.return_value = True
        save(finish="5.1.2026")
        rows = p.snapshot(self.db)[1]
        self.assertEqual(rows[1], self.app.rows[1][1])
        self.assertEqual(rows[2][5], "2026-01-05")
