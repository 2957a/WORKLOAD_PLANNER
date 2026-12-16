"""Средняя внепроектная занятость на сотрудника по методике таблицы."""

import math

DAYS = (1, 5, 20, 240)


def read(db):
    db.execute("""CREATE TABLE IF NOT EXISTS routine_activities(
        year INTEGER, position INTEGER, title TEXT NOT NULL, low REAL, high REAL,
        frequency REAL, period INTEGER, PRIMARY KEY(year,position))""")
    result = {}
    for year, *item in db.execute(
        "SELECT year,title,low,high,frequency,period FROM routine_activities ORDER BY year,position"
    ):
        result.setdefault(year, []).append(item)
    return result


def total(items):
    hours = 0
    for name, low, high, count, period in items:
        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name) > 300
            or type(period) is not int
            or not 0 <= period < len(DAYS)
            or not all(math.isfinite(x) for x in (low, high, count))
            or not 0 <= low <= high
            or high <= 0
            or count <= 0
        ):
            raise ValueError
        hours += (low + high) * count / (120 * DAYS[period])
    return hours


def fund(db, year):
    return db.execute(
        "SELECT gross,vacation,sick,routine FROM annual_staffing WHERE year=?", (year,)
    ).fetchone() or (None, 0, 0, 0)
