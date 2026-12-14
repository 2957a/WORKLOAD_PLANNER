"""Нормативы задач и расчёт последовательных этапов проекта."""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from typing import NamedTuple

DEFAULT_COLOR = "#2177df"
DAYS, WEEKS = "Рабочие дни", "Рабочие недели"
MANUAL = "Без норматива"
SAVED = "Норматив при назначении"


def workdays(count, unit):
    try:
        n = int(count)
    except ValueError:
        n = 0
    if n <= 0 or unit not in (DAYS, WEEKS):
        raise ValueError("Укажите положительное целое число рабочих дней или недель.")
    days = n * (5 if unit == WEEKS else 1)
    if days > 2608615:
        raise ValueError("Продолжительность выходит за пределы календаря.")
    return days


def finish(start, days):
    """Начальный будний день входит в продолжительность."""
    try:
        if start.weekday() > 4:
            start += timedelta(days=7 - start.weekday())
        return start + timedelta(
            days=days - 1 + 2 * ((days - 1 + start.weekday()) // 5)
        )
    except OverflowError:
        raise ValueError("Окончание выходит за пределы календаря.") from None


class Template(NamedTuple):
    id: int
    name: str
    category: str
    count: int
    unit: str
    hours: float
    note: str
    color: str = DEFAULT_COLOR

    @property
    def days(self):
        return workdays(self.count, self.unit)

    @property
    def total(self):
        return self.days * self.hours / 5

    @property
    def label(self):
        return f"{self.id} — {self.category+' / ' if self.category else ''}{self.name}"


def schedule(first, steps):
    result = []
    for step in steps:
        if result:
            try:
                first = result[-1][2] + timedelta(days=1)
            except OverflowError:
                raise ValueError("Проект выходит за пределы календаря.") from None
        start = finish(first, 1)
        result.append((step, start, finish(start, step.days)))
    return result


def migrate(db, path, schema):
    with db:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 3:
            return
        if version not in (0, 1, 2):
            raise sqlite3.DatabaseError("Неизвестная версия базы")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
            backup = path.with_name(
                f"{path.stem}-pre-alpha5-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3"
            )
            backup.touch(exist_ok=False)
            with closing(sqlite3.connect(path)) as source, closing(
                sqlite3.connect(backup)
            ) as target:
                source.backup(target)
                if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise sqlite3.DatabaseError("Ошибка проверки копии")
            db.execute("SELECT id,name,capacity FROM employees LIMIT 0")
            db.execute(
                "SELECT id,name,employee,parent,start,finish,hours FROM tasks LIMIT 0"
            )
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise sqlite3.DatabaseError("Нарушена целостность связей")
        if version == 0:
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            fields = """name TEXT NOT NULL, category TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK(amount>0), unit TEXT NOT NULL,
                hours REAL NOT NULL CHECK(hours BETWEEN 0 AND 1000), note TEXT NOT NULL"""
            db.execute(
                f"CREATE TABLE task_templates(id INTEGER PRIMARY KEY AUTOINCREMENT,{fields})"
            )
            # Норматив принадлежит назначению и переживает удаление записи справочника.
            db.execute(
                f"""CREATE TABLE task_norms(task INTEGER PRIMARY KEY REFERENCES tasks(id)
                ON DELETE CASCADE, source_id INTEGER NOT NULL,{fields})"""
            )
        if version < 2:
            for table in ("task_templates", "task_norms"):
                db.execute(
                    f"ALTER TABLE {table} ADD COLUMN color TEXT NOT NULL DEFAULT '{DEFAULT_COLOR}'"
                )
            db.execute("""CREATE TABLE task_colors(
                task INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
                color TEXT NOT NULL)""")
        db.execute("""CREATE TABLE execution(
            task INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
            baseline_start TEXT NOT NULL, baseline_finish TEXT NOT NULL,
            started TEXT, ended TEXT, progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
            spent REAL CHECK(spent>=0), reason TEXT NOT NULL DEFAULT '')""")
        db.execute(
            "INSERT INTO execution(task,baseline_start,baseline_finish) SELECT id,start,finish FROM tasks"
        )
        db.execute("""CREATE TRIGGER capture_plan AFTER INSERT ON tasks BEGIN
            INSERT INTO execution(task,baseline_start,baseline_finish) VALUES(new.id,new.start,new.finish);
            END""")
        db.execute("PRAGMA user_version=3")


def catalog(db):
    return [
        Template(*row)
        for row in db.execute("SELECT * FROM task_templates ORDER BY category,name,id")
    ]


def norm(db, key):
    row = db.execute("SELECT * FROM task_norms WHERE task=?", (key,)).fetchone()
    return Template(*row[1:]) if row else None


def assign(db, key, item):
    db.execute("DELETE FROM task_norms WHERE task=?", (key,))
    if item:
        db.execute("INSERT INTO task_norms VALUES(?,?,?,?,?,?,?,?,?)", (key, *item))


def task_color(db, key):
    row = db.execute("SELECT color FROM task_colors WHERE task=?", (key,)).fetchone()
    return row[0] if row else DEFAULT_COLOR


def set_color(db, key, color):
    if color == DEFAULT_COLOR:
        db.execute("DELETE FROM task_colors WHERE task=?", (key,))
    else:
        db.execute(
            "INSERT OR REPLACE INTO task_colors(task,color) VALUES(?,?)", (key, color)
        )
