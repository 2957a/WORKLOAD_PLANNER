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

    def test_project_options(self):
        rows = self.app.rows[1] + [(4, "А", 1, None, "2026-01-01", "2026-01-31", 40)]
        choices = p.project_options(rows, None)
        self.assertEqual(list(choices), [p.ROOT_LABEL, "1 — А", "4 — А"])
        self.assertEqual(list(choices["1 — А"].values()), [1, 2, 3])
        self.assertEqual(list(choices["4 — А"].values()), [4])
        self.assertEqual(p.project_options(rows, 2)["1 — А"], {p.DIRECT: 1})
        self.assertNotIn("1 — А", p.project_options(rows, 1))

    def test_move_between_projects(self):
        self.db.execute(
            "INSERT INTO tasks VALUES(4,'Г',1,NULL,'2025-12-29','2026-01-02',40)"
        )
        self.db.commit()
        self.refresh()
        save = self.form(p.App.edit_task, 2)
        with self.assertRaises(ValueError):
            save(project="4 — Г", parent="3 — В")
        save(project="4 — Г", parent=p.DIRECT)
        rows = p.snapshot(self.db)[1]
        self.assertEqual(rows[1][3:], (4, *self.app.rows[1][1][4:]))
        self.assertEqual(rows[2][3], 2)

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
            save(project="2 — Б", parent=p.DIRECT)
        self.assertEqual(len(p.ordered_tasks(p.snapshot(self.db)[1])), 3)

    def test_cycle_rollback(self):
        with self.assertRaisesRegex(ValueError, "Цикл"):
            with p.write(self.db, self.app.rows):
                self.db.execute("UPDATE tasks SET parent=3 WHERE id=1")
        self.assertEqual(p.snapshot(self.db), self.app.rows)

    def test_delete(self):
        p.App.delete_employee(self.app, 1)
        self.assertEqual(self.db.execute('SELECT archived FROM employee_profiles WHERE employee=1').fetchone(), (1,))
        self.assertEqual(len(self.app.rows[1]), 3)
        p.App.delete_task(self.app, 2)
        self.assertIn("снова", self.box.askyesno.call_args.args[1])
        self.assertEqual(len(self.app.rows[1]), 1)
        p.App.delete_task(self.app, 1)
        p.App.delete_employee(self.app, 1)
        self.assertEqual(self.db.execute('SELECT archived FROM employee_profiles WHERE employee=1').fetchone(), (0,))
        self.assertEqual(len(p.snapshot(self.db)[0]), 1)
        self.assertEqual(p.snapshot(self.db)[1], [])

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
        rows = p.load_rows(*self.app.rows, p.weeks_for(2026))
        labels = [label for _, values in rows for _, label in values]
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

    def template(self):
        self.app.catalog = p.tpl.catalog(self.db)
        self.form(p.App.edit_template, None)(
            name="Проверка", category="КД", count="2", hours="37,5"
        )
        self.app.catalog = p.tpl.catalog(self.db)
        return self.app.catalog[0]

    def test_assignment_keeps_norm(self):
        template = self.template()
        self.assertEqual(template.total, 75)
        self.form(p.App.edit_task, None)(
            template=template.label,
            name="Своя проверка",
            hours="20",
            start="1.3.2027",
            finish="2.3.2027",
        )
        self.refresh()
        self.assertEqual(self.app.rows[1][-1][4:], ("2027-03-01", "2027-03-02", 20))
        self.form(p.App.edit_template, template.id)(count="3")
        self.app.catalog = p.tpl.catalog(self.db)
        self.assertEqual(p.tpl.norm(self.db, 4), template)
        p.App.delete_template(self.app, template.id)
        self.assertEqual(p.tpl.catalog(self.db), [])
        self.form(p.App.edit_task, 4)(hours="10")
        self.refresh()
        self.assertEqual(p.tpl.norm(self.db, 4), template)
        p.App.delete_task(self.app, 4)
        self.assertIsNone(p.tpl.norm(self.db, 4))

    def test_catalog_conflict(self):
        template = self.template()
        save = self.form(p.App.edit_task, None)
        self.form(p.App.edit_template, template.id)(count="3")
        with self.assertRaises(p.Conflict):
            save(template=template.label, name="Работа")
        self.assertEqual(p.snapshot(self.db), self.app.rows)

    def test_duration_validation(self):
        for count in ("0", "-3", "2,5", ""):
            with self.assertRaises(ValueError):
                p.tpl.workdays(count, p.tpl.DAYS)
        with self.assertRaises(ValueError):
            p.tpl.finish(p.D.max, 2)
        for offset in range(7):
            start = p.D(2026, 12, 28) + p.dt.timedelta(days=offset)
            for days in range(1, 32):
                end = p.tpl.finish(start, days)
                self.assertLess(end.weekday(), 5)
                self.assertEqual(p.duration(start, end)[1], days)

    def test_project_preview(self):
        t = self.template()
        rows = p.tpl.schedule(p.D(2026, 12, 26), [t, t])
        self.assertEqual(rows[0][1:], (p.D(2026, 12, 28), p.D(2027, 1, 8)))
        self.assertEqual(rows[1][1:], (p.D(2027, 1, 11), p.D(2027, 1, 22)))
        self.assertEqual(p.snapshot(self.db), self.app.rows)

    def test_migrate_alpha41(self):
        oldpath = self.path.with_name("alpha41.sqlite3")
        with closing(sqlite3.connect(oldpath)) as old:
            self.db.backup(old)
            old.executescript(
                "DROP TRIGGER capture_plan; DROP TABLE execution; PRAGMA user_version=2;"
            )
        with closing(p.connect(oldpath)) as db:
            self.assertEqual(p.snapshot(db), self.app.rows)
            db.execute("UPDATE tasks SET finish='2026-02-01' WHERE id=2")
            db.execute(
                "UPDATE execution SET started='2026-01-01', progress=30 WHERE task=2"
            )
            db.commit()
        with closing(p.connect(oldpath)) as db:
            rec = p.execution.read(db)[2]
            self.assertEqual(rec.deadline, p.D(2026, 1, 2))
            self.assertEqual(rec.progress, 30)
            db.execute("DELETE FROM tasks WHERE id=1")
            self.assertFalse(p.execution.read(db))
        self.assertEqual(len(list(oldpath.parent.glob("alpha41-pre-alpha5-*"))), 1)

    def test_execution_dates(self):
        v = dict(start="01.01.2026", finish="", progress="45", spent="3,5", reason="")
        today = p.D(2026, 1, 5)
        self.assertEqual(p.execution.values(v, today)[2:4], (45, 3.5))
        for changes in [
            dict(start=""),
            dict(finish="31.12.2025"),
            dict(finish="06.01.2026"),
            dict(progress="100"),
            dict(spent="nan"),
        ]:
            with self.assertRaises(ValueError):
                p.execution.values({**v, **changes}, today)

    def test_upgrade(self):
        legacy = self.path.with_name("legacy.sqlite3")
        with closing(sqlite3.connect(legacy)) as old:
            self.db.backup(old)
            old.executescript(
                "DROP TRIGGER capture_plan; DROP TABLE execution; DROP TABLE task_colors; DROP TABLE task_norms; DROP TABLE task_templates; PRAGMA user_version=0;"
            )
        for _ in range(2):
            with closing(p.connect(legacy)) as db:
                self.assertEqual(p.snapshot(db), self.app.rows)
                self.assertEqual(p.tpl.catalog(db), [])
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (3,))
        (backup,) = legacy.parent.glob("legacy-pre-alpha5-*.sqlite3")
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(p.snapshot(db), self.app.rows)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (0,))

    def test_rollup(self):
        rows = self.app.rows[1]
        rows[2] = (*rows[2][:5], "2026-01-08", 40)
        ordered = p.ordered_tasks(rows)
        visible, parents, warnings, _ = p.tl.hierarchy(ordered, set())
        self.assertEqual([t[0] for t, _ in visible], [1])
        self.assertEqual(warnings, {1, 2})
        self.assertEqual(len(p.tl.hierarchy(ordered, {1})[0]), 2)
        self.assertEqual(len(p.tl.hierarchy(ordered, parents)[0]), 3)

    def test_scales(self):
        self.assertEqual(
            p.tl.period(p.D(2024, 2, 14), "Месяц"), (p.D(2024, 2, 1), p.D(2024, 3, 1))
        )
        for year in (2025, 2026):
            a, b = p.tl.period(p.D(year, 12, 15), "Год")
            self.assertEqual((b - a).days, len(p.weeks_for(year)) * 7)
        self.assertEqual(p.tl.shift(p.D(2026, 12, 31), 1), p.D(2027, 1, 1))

    def test_task_colors(self):
        item = self.template()
        self.assertEqual(item.color, p.tl.BLUE)
        self.form(p.App.edit_template, item.id)(color="#a78bfa")
        self.app.catalog = p.tpl.catalog(self.db)
        item = self.app.catalog[0]
        self.form(p.App.edit_task, 3)(template=item.label, color=item.color)
        self.refresh()
        self.form(p.App.edit_template, item.id)(color="#65b97a")
        self.assertEqual(p.tpl.task_color(self.db, 3), "#a78bfa")
        self.form(p.App.edit_task, 3)(color="#123456")
        self.assertEqual(p.tpl.norm(self.db, 3).color, "#a78bfa")
        self.assertEqual(p.tpl.task_color(self.db, 3), "#123456")
        self.form(p.App.edit_task, 3)(color=p.tl.BLUE)
        self.assertEqual(p.tpl.task_color(self.db, 3), p.tl.BLUE)

    def test_color_conflict(self):
        save = self.form(p.App.edit_task, 3)
        with self.db:
            p.tpl.set_color(self.db, 3, "#123456")
        with self.assertRaises(p.Conflict):
            save(color="#aabbcc")
        self.assertEqual(p.tpl.task_color(self.db, 3), "#123456")

    def test_color_checks(self):
        self.assertEqual(p.tl.darker("#ffffff"), "#adadad")
        with self.assertRaises(ValueError):
            p.tl.valid_color("blue")
        with self.assertRaises(ValueError):
            self.form(p.App.edit_task, 3)(name="Ошибка", color="#bad")
        self.assertEqual(p.snapshot(self.db), self.app.rows)

    def test_filtered_hierarchy(self):
        rows = p.ordered_tasks(self.app.rows[1])
        self.assertEqual(
            p.tl.filtered(rows, {"color": "#010203"}, {3: "#010203"}, {}), rows
        )
        self.assertFalse(p.tl.filtered(rows, {"late": True}, {}, {}))
