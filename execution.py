from __future__ import annotations
"""Исходный план и вручную подтверждённое выполнение."""

from datetime import date
from typing import NamedTuple
from math import isfinite
from date_picker import parse, display


class Record(NamedTuple):
    baseline: date
    deadline: date
    start: date | None
    finish: date | None
    progress: int
    spent: float | None
    reason: str

    def details(self, a, b, hours, today):
        lines = [
            "Исходный план",
            f"{display(self.baseline)} — {display(self.deadline)}",
            "Текущий план",
            f"{display(a)} — {display(b)}",
            f"Факт • готовность {self.progress}%",
            f"{fmt(self.start)} — {fmt(self.finish)}",
            "Отклонения от исходного плана",
        ]
        if self.start:
            lines.append(f"Начало  {(self.start-self.baseline).days:+} кал. дн.")
        if self.finish:
            lines.append(f"Окончание  {(self.finish-self.deadline).days:+} кал. дн.")
        elif today > self.deadline:
            lines.append(f"Просрочка  {(today-self.deadline).days} кал. дн.")
        else:
            lines.append("В работе" if self.start else "Не начата")
        spent = "—" if self.spent is None else f"{self.spent:g}"
        if hours is not None:
            lines.append(f"Часы • план {hours:g} / факт {spent}")
        else:
            lines.append(f"Факт по этой строке  {spent} ч")
        return "\n".join(lines + ["Комментарий", self.reason or "—"])


def fmt(day):
    return display(day) if day else "—"


def read(db):
    return {
        k: Record(
            date.fromisoformat(a),
            date.fromisoformat(b),
            s and date.fromisoformat(s),
            e and date.fromisoformat(e),
            p,
            h,
            r,
        )
        for k, a, b, s, e, p, h, r in db.execute("SELECT * FROM execution")
    }


def values(v, today):
    start, finish = [parse(v[k]) if v[k].strip() else None for k in ("start", "finish")]
    if finish and (not start or finish < start):
        raise ValueError("Укажите начало работы не позже окончания.")
    if (finish or start or today) > today:
        raise ValueError("Фактические даты не могут быть в будущем.")
    try:
        pct = int(v["progress"])
        hours = float(v["spent"].replace(",", ".")) if v["spent"].strip() else None
    except ValueError:
        raise ValueError("Введите целый процент и число часов.") from None
    if hours is not None and (not isfinite(hours) or hours < 0):
        raise ValueError("Часы должны быть неотрицательным числом.")
    if not start and (hours or pct):
        raise ValueError("Укажите фактическое начало выполнения.")
    if not 0 <= pct <= 100 or (pct == 100 and not finish):
        raise ValueError("Укажите готовность от 0 до 99% или дату окончания для 100%.")
    return (start, finish, 100 if finish else pct, hours, v["reason"].strip())


def edit(app, key):
    rec = app.records[key]

    def save(v):
        data = values(v, date.today())
        with app.db:
            app.db.execute("BEGIN IMMEDIATE")
            if (
                read(app.db).get(key) != rec
                or app.db.execute("SELECT * FROM tasks WHERE id=?", (key,)).fetchone()
                != task
            ):
                raise ValueError("Задача изменилась в другом окне. Обновите данные.")
            app.db.execute(
                "UPDATE execution SET started=?,ended=?,progress=?,spent=?,reason=? WHERE task=?",
                (*(str(x) if isinstance(x, date) else x for x in data), key),
            )

    task = next(t for t in app.rows[1] if t[0] == key)
    app.dialog(
        "Выполнение • " + task[1],
        [
            (
                "start",
                "Фактическое начало",
                display(rec.start) if rec.start else "",
                None,
            ),
            (
                "finish",
                "Окончание (ставит 100%)",
                display(rec.finish) if rec.finish else "",
                None,
            ),
            ("progress", "Готовность, %", rec.progress, None),
            (
                "spent",
                "Затрачено всего, ч",
                rec.spent if rec.spent is not None else "",
                None,
            ),
            ("reason", "Причина отклонения", rec.reason, None),
        ],
        save,
    )
