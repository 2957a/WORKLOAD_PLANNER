"""Изолированное демо. Все изменения пропадут при закрытии окна."""

import tempfile
import planner as p
from pathlib import Path

with tempfile.TemporaryDirectory() as d:
    db = p.connect(Path(d) / "demo.sqlite3")
    for i, name in enumerate(
        ["Иванов И.И.", "Петров А.С.", "Сидоров Е.В.", "Кузнецова Н.А.", "Волков Д.М."],
        1,
    ):
        db.execute("INSERT INTO employees VALUES(?,?,40)", (i, name))
    for i, (name, parent, start, end) in enumerate(
        [
            ("Запуск проекта 0", None, "10-01", "12-06"),
            ("Анализ ТЗ", 1, "10-01", "10-12"),
            ("Разработка 3D-модели", 1, "10-13", "10-30"),
            ("Разработка КД", 1, "10-28", "11-23"),
            ("Проверка КД", 1, "11-21", "11-30"),
            ("Согласование", 1, "12-01", "12-19"),
            ("Модернизация стенда", None, "10-26", "12-27"),
            ("Этап", 7, "12-01", "12-29"),
            ("Новое изделие", None, "11-10", "12-31"),
            ("Расчёты", 9, "11-10", "11-23"),
            ("Рабочие чертежи", 9, "11-24", "12-25"),
        ],
        1,
    ):
        db.execute(
            "INSERT INTO tasks VALUES(?,?,?,?,?,?,40)",
            (i, name, (i - 2) % 5 + 1, parent, "2026-" + start, "2026-" + end),
        )
    db.commit()
    a = p.App(db)
    a.title("ДЕМОНСТРАЦИЯ • изменения не сохраняются • Workload Planner Alpha 4")
    a.anchor = p.D(2026, 12, 14)
    a.year.set("2026")
    a.toggle(1)
    a.toggle(9)
    try:
        a.mainloop()
    finally:
        db.close()
