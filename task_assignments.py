"""Per-period assignments and actuals for work split across people and dates."""
import math
from datetime import date


def ensure(db):
    db.execute('''CREATE TABLE IF NOT EXISTS task_periods (
        id INTEGER PRIMARY KEY, task INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        start TEXT NOT NULL, finish TEXT NOT NULL, CHECK(start <= finish))''')
    db.execute('''CREATE TABLE IF NOT EXISTS period_assignments (
        period INTEGER NOT NULL REFERENCES task_periods(id) ON DELETE CASCADE,
        employee INTEGER NOT NULL REFERENCES employees(id), weekly_hours REAL NOT NULL CHECK(weekly_hours >= 0),
        actual_start TEXT, actual_finish TEXT, actual_hours REAL, progress INTEGER NOT NULL DEFAULT 0,
        reason TEXT NOT NULL DEFAULT '', PRIMARY KEY(period, employee),
        CHECK(progress BETWEEN 0 AND 100), CHECK(actual_hours IS NULL OR actual_hours >= 0))''')


def validate(periods):
    if not isinstance(periods, list) or not periods:
        raise ValueError('Добавьте хотя бы один период.')
    normalized = []
    for period in periods:
        start = date.fromisoformat(period['start'])
        end = date.fromisoformat(period['finish'])
        if start > end:
            raise ValueError('Окончание периода раньше начала.')
        people = period.get('assignments', [])
        if not people:
            raise ValueError('Выберите исполнителя для каждого периода.')
        seen = set()
        for person in people:
            key = person['employee']
            if type(key) is not int or key <= 0 or key in seen:
                raise ValueError('Проверьте исполнителей периода.')
            seen.add(key)
            hours = float(str(person['weekly_hours']).replace(',', '.'))
            if not math.isfinite(hours) or not 0 <= hours <= 168:
                raise ValueError('Часы на сотрудника должны быть от 0 до 168 в неделю.')
        normalized.append((start, end))
    ordered = sorted(normalized)
    if any(b[0] <= a[1] for a, b in zip(ordered, ordered[1:])):
        raise ValueError('Периоды одной задачи не должны пересекаться.')
    return normalized


def read(db):
    result = {}
    for pid, task, start, finish in db.execute('SELECT id,task,start,finish FROM task_periods ORDER BY start,id'):
        result.setdefault(task, []).append({'id': pid, 'start': start, 'finish': finish, 'assignments': []})
    index = {p['id']: p for values in result.values() for p in values}
    for row in db.execute('SELECT period,employee,weekly_hours,actual_start,actual_finish,actual_hours,progress,reason FROM period_assignments'):
        pid, employee, hours, start, finish, spent, progress, reason = row
        index[pid]['assignments'].append(dict(employee=employee, weekly_hours=hours, actual_start=start, actual_finish=finish, actual_hours=spent, progress=progress, reason=reason))
    return result


def replace(db, key, periods):
    dates = validate(periods)
    existing = {r[0] for r in db.execute('SELECT id FROM task_periods WHERE task=?', (key,))}
    retained = set()
    for period, (start, end) in zip(periods, dates):
        pid = period.get('id')
        if pid is not None:
            if pid not in existing or pid in retained:
                raise ValueError('Периоды изменились. Обновите задачу.')
            db.execute('UPDATE task_periods SET start=?,finish=? WHERE id=?', (start.isoformat(), end.isoformat(), pid))
        else:
            pid = db.execute('INSERT INTO task_periods(task,start,finish) VALUES (?,?,?)', (key, start.isoformat(), end.isoformat())).lastrowid
        retained.add(pid)
        keep = []
        for person in period['assignments']:
            employee = person['employee']; keep.append(employee)
            hours = float(str(person['weekly_hours']).replace(',', '.'))
            db.execute('''INSERT INTO period_assignments(period,employee,weekly_hours) VALUES (?,?,?)
                ON CONFLICT(period,employee) DO UPDATE SET weekly_hours=excluded.weekly_hours''', (pid, employee, hours))
        placeholders = ','.join('?' for _ in keep)
        removed = db.execute(f'SELECT 1 FROM period_assignments WHERE period=? AND employee NOT IN ({placeholders}) AND (actual_start IS NOT NULL OR actual_hours IS NOT NULL OR progress>0) LIMIT 1', (pid, *keep)).fetchone()
        if removed:
            raise ValueError('Нельзя удалить исполнителя с введённым фактом. Сначала сохраните факт отдельно.')
        db.execute(f'DELETE FROM period_assignments WHERE period=? AND employee NOT IN ({placeholders})', (pid, *keep))
    for pid in existing-retained:
        if db.execute('SELECT 1 FROM period_assignments WHERE period=? AND (actual_start IS NOT NULL OR actual_hours IS NOT NULL OR progress>0)', (pid,)).fetchone():
            raise ValueError('Нельзя удалить период с введённым фактом.')
        db.execute('DELETE FROM task_periods WHERE id=?', (pid,))
    earliest = min(a for a, _ in dates).isoformat(); latest = max(b for _, b in dates).isoformat()
    db.execute('UPDATE tasks SET start=?,finish=? WHERE id=?', (earliest, latest, key))
