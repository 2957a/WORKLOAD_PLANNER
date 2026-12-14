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
    for key, index in [(2, 1), (3, 2), (5, 4), (6, 3), (8, 5), (10, 2), (11, 4)]:
        p.tpl.set_color(db, key, p.tl.PALETTE[index])
    for key, category, days in [
        (2, "Анализ", 8),
        (3, "Конструирование", 12),
        (5, "Контроль", 5),
        (6, "Согласование", 10),
    ]:
        name = db.execute("SELECT name FROM tasks WHERE id=?", (key,)).fetchone()[0]
        color = p.tpl.task_color(db, key)
        item = p.tpl.Template(key, name, category, days, p.tpl.DAYS, 40, "", color)
        db.execute("INSERT INTO task_templates VALUES(?,?,?,?,?,?,?,?)", item)
        p.tpl.assign(db, key, item)
    db.executemany(
        "UPDATE execution SET started=?,ended=?,progress=?,spent=?,reason=? WHERE task=?",
        [
            ("2026-10-01", "2026-10-12", 100, 64, "", 2),
            ("2026-10-14", "2026-11-04", 100, 120, "Изменение размеров детали", 3),
            ("2026-10-29", "2026-11-20", 100, 132, "", 4),
            ("2026-11-23", "2026-12-03", 100, 72, "Дополнительная проверка", 5),
            ("2026-12-04", None, 60, 48, "", 6),
        ],
    )
    db.commit()
    a = p.App(db)
    a.title(f"ДЕМОНСТРАЦИЯ • изменения не сохраняются • Workload Planner {p.VERSION}")
    a.anchor = p.D(2026, 12, 14)
    a.year.set("2026")
    a.chart.compare.set(True)
    a.tt.selection_set("3")
    a.chart.show_card.set(True)
    a.toggle(1)
    a.toggle(9)
    try:
        a.mainloop()
    finally:
        db.close()
