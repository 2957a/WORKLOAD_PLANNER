"""Desktop shell for the visual Workload Planner mockup.

The HTML/CSS layout is kept as the source of truth for the released desktop
screen so the Windows build and localhost preview use the same visual system.
"""

from calendar import monthrange
from pathlib import Path
import base64
import ctypes
import logging
import re
from datetime import date
import math
import sqlite3
import templates
import product_lines
import activities
import project_templates as projects
import catalog_io
import execution
import sys
from contextlib import closing
from tempfile import NamedTemporaryFile
from threading import Event


def _data(db_path):
    from planner import connect, snapshot

    with closing(connect(db_path)) as db, db:
        db.execute("BEGIN")
        projects.ensure(db)
        product_lines.ensure(db)
        db.execute(
            """CREATE TABLE IF NOT EXISTS annual_staffing(
            year INTEGER PRIMARY KEY, gross REAL, vacation REAL, sick REAL, routine REAL)"""
        )
        funds = {
            y: dict(gross=g, vacation=v, sick=s, routine=r)
            for y, g, v, s, r in db.execute(
                "SELECT year,gross,vacation,sick,routine FROM annual_staffing"
            )
        }
        routines = activities.read(db)
        for y, items in routines.items():
            funds.setdefault(y, dict(gross=None, vacation=0, sick=0))["routine"] = (
                activities.total(items)
            )
        lines = sorted(
            db.execute("SELECT id,name FROM product_lines"),
            key=lambda r: r[1].casefold(),
        )
        settings_by_line = {i: (owner, start) for i, owner, start in
                            db.execute("SELECT line,owner,start FROM line_settings")}
        common = [r[0] for r in db.execute("SELECT task FROM common_tasks")]
        assignments = dict(db.execute("SELECT project,line FROM project_lines"))
        employees, tasks = snapshot(db)
        import task_assignments
        task_periods = task_assignments.read(db)
        profiles = {r[0]: dict(zip(("role", "team", "color", "note", "archived"), r[1:])) for r in db.execute("SELECT employee,role,team,color,note,archived FROM employee_profiles")}
        from planner import ordered_tasks

        ordered_tasks(tasks)
        sources = dict(db.execute("SELECT task, source_id FROM task_norms"))
        task_colors = dict(db.execute("SELECT * FROM task_colors"))
        catalog = templates.catalog(db)
        records = execution.read(db)
        library = projects.listing(db, catalog)
        links = (
            db.execute("SELECT predecessor, successor FROM task_links").fetchall()
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='task_links'"
            ).fetchone()
            else []
        )
    names = {row[0]: (i, row[1], row[2]) for i, row in enumerate(employees)}
    for key, periods in task_periods.items():
        period_people = [a for p in periods for a in p['assignments']]
        if period_people and key in records:
            record = records[key]
            starts = [date.fromisoformat(a['actual_start']) for a in period_people if a['actual_start']]
            finishes = [date.fromisoformat(a['actual_finish']) for a in period_people if a['actual_finish']]
            spent = [a['actual_hours'] for a in period_people if a['actual_hours'] is not None]
            records[key] = record._replace(start=min(starts) if starts else None,
                finish=max(finishes) if len(finishes) == len(period_people) else None,
                progress=round(sum(a['progress'] for a in period_people) / len(period_people)),
                spent=sum(spent) if spent else None)
    origin = date(2026, 12, 1)
    rows, roots, row_ids = [], [], []
    children = {}
    for t in tasks:
        children.setdefault(t[3], []).append(t)

    def offset(value):
        return (date.fromisoformat(value) - origin).days + 1

    for t in tasks:
        if t[3] is not None:
            continue
        roots.append(len(rows))
        row_ids.append(t[0])
        group = children.get(t[0], [])
        members = [t] + group
        rows.append(
            [
                t[1],
                names[t[2]][0],
                min(offset(x[4]) for x in members),
                max(offset(x[5]) for x in members),
                0 if group else t[6],
            ]
        )
        pending = list(reversed(group))
        while pending:
            child = pending.pop()
            row_ids.append(child[0])
            descendants = children.get(child[0], [])
            rows.append(
                [
                    child[1],
                    names[child[2]][0],
                    offset(child[4]),
                    offset(child[5]),
                    0 if descendants else child[6],
                ]
            )
            pending.extend(reversed(descendants))
    return {
        "projects": library,
        "funds": funds,
        "activities": routines,
        "lines": lines,
        "lineSettings": settings_by_line,
        "common": common,
        "assignments": assignments,
        "colors": task_colors,
        "sources": sources,
        "names": [e[1] for e in employees],
        "rows": rows,
        "roots": roots,
        "capacities": [e[2] for e in employees],
        "employees": employees,
        "task_periods": task_periods,
        "employee_profiles": profiles,
        "tasks": tasks,
        "row_ids": row_ids,
        "links": links,
        "catalog": [dict(item._asdict(), total=item.total) for item in catalog],
        "execution": {
            key: {
                field: value.isoformat() if isinstance(value, date) else value
                for field, value in record._asdict().items()
            }
            for key, record in records.items()
        },
    }


class DesktopAPI:
    def __init__(self, path, ready, version):
        self._path = path
        self._ready = ready
        self._version = version
        self._routine_flag = Path(path).with_suffix(".include-routine")
        self._initialized = Event()
        self._notice = None

    def set_routine_mode(self, enabled):
        try:
            if enabled:
                self._routine_flag.touch()
            else:
                self._routine_flag.unlink(missing_ok=True)
        except OSError:
            return "Не удалось сохранить режим загрузки в папке базы."

    def load(self):
        result = dict(_data(self._path), version=self._version, notice=self._notice)
        self._notice = None
        result["includeRoutine"] = self._routine_flag.is_file()
        return result

    def exchange_data(self, action, sections=None, replace=False):
        import webview
        import data_exchange
        try:
            if action not in ('import', 'export'):
                return 'Неизвестная операция.'
            if action == 'export':
                data_exchange.selection(sections)
            params = dict(file_types=('JSON (*.json)',))
            if action == 'export':
                params['save_filename'] = 'workload-data.json'
            paths = webview.windows[0].create_file_dialog(webview.OPEN_DIALOG if action == 'import' else webview.SAVE_DIALOG, **params)
            if not paths:
                return None
            target = Path(paths if isinstance(paths, str) else paths[0])
            if target.suffix.lower() != '.json':
                return 'Выберите файл .json.'
            if action == 'export':
                data_exchange.export_data(self._path, target, sections)
                return 'Экспорт сохранён — ' + str(target)
            data_exchange.read_data(target)
            if self._path.exists():
                catalog_io.backup(self._path)
            count = data_exchange.import_data(self._path, target, replace=replace)
            return f'Данные импортированы. Записей: {count}.'
        except (ValueError, OSError, sqlite3.Error) as error:
            return str(error)

    def manage_data(self, action):
        import os
        import webview
        from planner import connect
        from updater import snapshot, Problem

        try:
            if action == "folder":
                os.startfile(str(self._path.parent))
                return None
            if action == "backup":
                return "Создана копия базы — " + str(catalog_io.backup(self._path))
            if action not in ("import", "export", "database"):
                raise ValueError("Неизвестная операция.")
            full = action == "database"
            params = dict(
                file_types=("SQLite (*.sqlite3)",) if full else ("JSON (*.json)",)
            )
            if action != "import":
                params["save_filename"] = (
                    "planner-copy.sqlite3" if full else "templates.json"
                )
            paths = webview.windows[0].create_file_dialog(
                webview.OPEN_DIALOG if action == "import" else webview.SAVE_DIALOG,
                **params,
            )
            if not paths:
                return None
            target = Path(paths if isinstance(paths, str) else paths[0])
            if action == "import":
                content = catalog_io.read_catalog(target)
                catalog_io.backup(self._path)
                with closing(connect(self._path)) as db:
                    return catalog_io.merge(db, content)
            if target.suffix.lower() != (".sqlite3" if full else ".json"):
                raise ValueError("Укажите правильное расширение файла.")
            if target.exists() and target.samefile(self._path):
                raise ValueError("Выберите отдельный файл для копии.")
            with NamedTemporaryFile(dir=target.parent, delete=False) as out:
                temp = Path(out.name)
            try:
                if full:
                    snapshot(self._path, temp)
                else:
                    with closing(connect(self._path)) as db:
                        catalog_io.export_catalog(db, temp)
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
            return "Сохранено — " + str(target)
        except (ValueError, Problem) as exc:
            return str(exc)
        except (OSError, sqlite3.Error):
            return "Ошибка чтения или записи. Проверьте доступ к файлу."

    def save_project_template(self, key, name, ids):
        from planner import connect

        try:
            with closing(connect(self._path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                projects.save(db, key, name, ids)
        except ValueError as exc:
            return str(exc)
        except sqlite3.Error:
            return "Не удалось записать шаблон. Обновите справочник."

    def save_activities(self, year, expected, items):
        return self._save_annual(year, expected, items, None)

    def save_fund(self, year, gross, vacation, sick, routine):
        return self._save_annual(year, None, None, (gross, vacation, sick, routine))

    def _save_annual(self, year, expected, items, values):
        from planner import connect

        try:
            if type(year) is not int or not 2000 <= year <= 2100:
                return "Проверьте год."
            with closing(connect(self._path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                current = activities.read(db).get(year, [])
                if values is None:
                    if current != expected:
                        return "Таблица изменилась. Обновите данные."
                    gross, vacation, sick, manual = activities.fund(db, year)
                    routine = activities.total(items) if items else manual
                else:
                    gross, vacation, sick, routine = values
                    manual = routine
                    if current:
                        manual = activities.fund(db, year)[3]
                        routine = activities.total(current)
                days = sum(
                    date(year, m, d).weekday() < 5
                    for m in range(1, 13)
                    for d in range(1, monthrange(year, m)[1] + 1)
                )
                hours = days * 8 if gross is None else gross
                if (
                    not all(
                        math.isfinite(x) and x >= 0
                        for x in (hours, vacation, sick, routine)
                    )
                    or hours <= vacation + sick + days * routine
                ):
                    return "Проверьте годовой фонд и вычеты."
                if values is None:
                    db.execute("DELETE FROM routine_activities WHERE year=?", (year,))
                    db.executemany(
                        "INSERT INTO routine_activities VALUES (?,?,?,?,?,?,?)",
                        [(year, i, *row) for i, row in enumerate(items)],
                    )
                else:
                    db.execute(
                        "INSERT OR REPLACE INTO annual_staffing(year,gross,vacation,sick,routine) VALUES (?,?,?,?,?)",
                        (year, gross, vacation, sick, manual),
                    )
        except (ValueError, TypeError, OverflowError):
            return "Проверьте название, длительность и периодичность."
        except sqlite3.Error:
            return "Не удалось сохранить данные."

    def save_line(self, key, name, details=None):
        from planner import connect

        try:
            with closing(connect(self._path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if details and details.get("start"):
                    from datetime import date
                    try:
                        date.fromisoformat(details["start"])
                    except ValueError:
                        return "Проверьте дату начала."
                error = product_lines.save(db, key, name)
                if error or name is None or details is None:
                    return error
                if key is None:
                    key = db.execute("SELECT last_insert_rowid()").fetchone()[0]
                db.execute("INSERT OR REPLACE INTO line_settings VALUES (?,?,?)",
                           (key, details.get("owner"), details.get("start")))
        except sqlite3.Error:
            return "Не удалось изменить линейку. Обновите данные."

    def create_project(
        self, name, employee, start, ids, expected, color="#129b85", line=None
    ):
        from planner import connect

        try:
            with closing(connect(self._path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                current = [
                    dict(t._asdict(), total=t.total) for t in templates.catalog(db)
                ]
                if current != expected:
                    return {"error": "Справочник изменился. Обновите данные."}
                from timeline import valid_color

                key = projects.create(
                    db, name, employee, date.fromisoformat(start), ids
                )
                templates.set_color(db, key, valid_color(color))
                product_lines.assign(db, key, line)
                return {"id": key}
        except ValueError as exc:
            return {"error": str(exc)}
        except sqlite3.Error:
            return {
                "error": "Проект не сохранён. Проверьте исполнителя и доступ к базе."
            }

    def preview_project(self, start, ids):
        from planner import connect

        try:
            with closing(connect(self._path)) as db:
                catalog = {item.id: item for item in templates.catalog(db)}
                steps = templates.schedule(
                    date.fromisoformat(start), [catalog[key] for key in ids]
                )
            return {
                "steps": [
                    [item.name, first.isoformat(), last.isoformat(), item.total]
                    for item, first, last in steps
                ]
            }
        except (ValueError, KeyError) as error:
            return {
                "error": (
                    str(error)
                    if isinstance(error, ValueError)
                    else "Шаблон больше недоступен."
                )
            }

    def template_from_task(self, key):
        from planner import connect, duration

        with closing(connect(self._path)) as db:
            task = db.execute(
                "SELECT name,start,finish,hours FROM tasks WHERE id=?", (key,)
            ).fetchone()
            if task is None:
                return None
            name, start, finish, hours = task
            days = duration(date.fromisoformat(start), date.fromisoformat(finish))[1]
            return dict(
                name=name,
                category="",
                count=max(1, days),
                unit=templates.DAYS,
                hours=hours,
                note="",
                color=templates.task_color(db, key),
            )

    def check_updates(self):
        import settings

        try:
            settings.launch("Launcher.exe", "--check")
        except OSError:
            return "Не удалось открыть лаунчер. Проверьте, что Launcher.exe находится рядом с папкой App."
        return None

    def update_requested(self):
        request = self._path.parent / "shutdown.request"
        try:
            request.unlink()
        except FileNotFoundError:
            return False
        return True

    def close_for_update(self):
        import webview

        webview.windows[0].destroy()

    def save_report(self, filename, content):
        import webview

        if not re.fullmatch(
            r"Workload_\d{4}-\d{2}-\d{2}_\d{4}-\d{2}-\d{2}\.(pdf|xlsx)", filename
        ):
            raise ValueError("Недопустимое имя файла.")
        if len(content) > 40_000_000:
            raise ValueError("Отчёт слишком большой.")
        payload = base64.b64decode(content, validate=True)
        pdf = filename.endswith(".pdf")
        if not payload.startswith(b"%PDF-" if pdf else b"PK\x03\x04"):
            raise ValueError("Некорректный формат отчёта.")
        paths = webview.windows[0].create_file_dialog(
            webview.SAVE_DIALOG,
            save_filename=filename,
            file_types=("PDF (*.pdf)",) if pdf else ("Excel (*.xlsx)",),
        )
        if not paths:
            return None
        path = Path(paths if isinstance(paths, str) else paths[0])
        path.write_bytes(payload)
        return path.name

    def save_links(self, successor, predecessors):
        from planner import connect

        try:
            with closing(connect(self._path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("""CREATE TABLE IF NOT EXISTS task_links(
                    predecessor INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                    successor INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                    PRIMARY KEY(predecessor, successor),
                    CHECK(predecessor <> successor))""")
                db.execute("DELETE FROM task_links WHERE successor=?", (successor,))
                for predecessor in set(predecessors):
                    cycle = db.execute(
                        """WITH RECURSIVE downstream(id) AS (
                        SELECT ? UNION
                        SELECT successor FROM task_links JOIN downstream
                        ON predecessor=downstream.id
                    ) SELECT 1 FROM downstream WHERE id=?""",
                        (successor, predecessor),
                    ).fetchone()
                    if cycle:
                        raise ValueError("Эта связь образует цикл.")
                    db.execute(
                        "INSERT INTO task_links VALUES (?,?)", (predecessor, successor)
                    )
        except ValueError as error:
            return str(error)
        except sqlite3.Error:
            return "Не удалось сохранить зависимости. Обновите список задач."
        return None

    def save_execution(self, key, fields):
        from planner import connect
        from date_picker import display

        try:
            data = dict(fields)
            for field in ("start", "finish"):
                if data[field]:
                    data[field] = display(date.fromisoformat(data[field]))
            values = execution.values(data, date.today())
            with closing(connect(self._path)) as db, db:
                updated = db.execute(
                    "UPDATE execution SET started=?,ended=?,progress=?,spent=?,reason=? WHERE task=?",
                    (
                        *(v.isoformat() if isinstance(v, date) else v for v in values),
                        key,
                    ),
                )
                if not updated.rowcount:
                    return "Задача уже удалена."
        except ValueError as error:
            return str(error)
        except sqlite3.Error:
            return "Не удалось сохранить выполнение."
        return None

    def save_periods(self, key, periods):
        from planner import connect
        import task_assignments
        try:
            with closing(connect(self._path)) as db, db:
                db.execute('BEGIN IMMEDIATE')
                if not db.execute('SELECT 1 FROM tasks WHERE id=?', (key,)).fetchone():
                    return 'Задача уже удалена.'
                if db.execute('SELECT 1 FROM tasks WHERE parent=? LIMIT 1', (key,)).fetchone():
                    return 'Периоды исполнителей задаются для конечных задач без подзадач.'
                previous = db.execute('SELECT employee FROM tasks WHERE id=?', (key,)).fetchone()[0]
                existing = db.execute('SELECT 1 FROM task_periods WHERE task=? LIMIT 1', (key,)).fetchone()
                fact = db.execute('SELECT started,ended,spent,progress,reason FROM execution WHERE task=?', (key,)).fetchone()
                if not existing and fact and (fact[0] is not None or fact[2] is not None or fact[3]):
                    return 'Для задачи уже введён общий факт. Сначала сохраните его отдельно: перенос общего факта на конкретный период пока не поддерживается.'
                task_assignments.replace(db, key, periods)
        except (ValueError, KeyError, TypeError, sqlite3.Error) as error:
            return str(error) or 'Не удалось сохранить периоды.'
        return None

    def save_period_fact(self, period, employee, fields):
        from planner import connect
        from date_picker import display
        try:
            data = dict(fields)
            for field in ('start', 'finish'):
                if data[field]: data[field] = display(date.fromisoformat(data[field]))
            start, finish, progress, spent, reason = execution.values(data, date.today())
            with closing(connect(self._path)) as db, db:
                result=db.execute('UPDATE period_assignments SET actual_start=?,actual_finish=?,progress=?,actual_hours=?,reason=? WHERE period=? AND employee=?',
                    (start.isoformat() if start else None, finish.isoformat() if finish else None, progress, spent, reason, period, employee))
                if not result.rowcount: return 'Назначение уже изменено. Обновите данные.'
        except (ValueError, KeyError, sqlite3.Error) as error:
            return str(error) or 'Не удалось сохранить факт.'
        return None

    def save_employee(self, key, name, capacity, role='', team='', color='#3072dc', note='', archived=0):
        from planner import connect
        import employee_data
        try:
            fields = employee_data.values(name, capacity, role, team, color, note, archived)
            with closing(connect(self._path)) as db, db:
                employee_data.save(db, key, fields)
        except (ValueError, TypeError, sqlite3.Error) as error:
            return str(error)
        return None

    def remove_employee(self, key):
        """Compatibility entry point: archive without deleting history."""
        return self.archive_employee(key, 1)

    def delete_employee(self, key):
        from planner import connect
        try:
            with closing(connect(self._path)) as db, db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('SELECT 1 FROM tasks WHERE employee=? LIMIT 1', (key,)).fetchone():
                    return 'Сотрудник назначен на задачи. Сначала переназначьте их или используйте архив.'
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='line_settings'").fetchone():
                    if db.execute('SELECT 1 FROM line_settings WHERE owner=? LIMIT 1', (key,)).fetchone():
                        return 'Сотрудник отвечает за линейку. Сначала смените ответственного или используйте архив.'
                if not db.execute('DELETE FROM employees WHERE id=?', (key,)).rowcount:
                    return 'Сотрудник уже удалён.'
        except sqlite3.Error:
            return 'Не удалось удалить сотрудника.'
        return None

    def archive_employee(self, key, archived):
        from planner import connect
        try:
            if archived not in (0, 1):
                return 'Некорректный статус.'
            with closing(connect(self._path)) as db, db:
                db.execute('INSERT INTO employee_profiles(employee,archived) VALUES (?,?) ON CONFLICT(employee) DO UPDATE SET archived=excluded.archived', (key, archived))
        except sqlite3.Error:
            return 'Не удалось изменить статус сотрудника.'
        return None

    def employee_csv(self, action):
        from planner import connect
        import employee_data
        import webview
        try:
            if action not in ('import', 'export'):
                return 'Неизвестная операция.'
            params = dict(file_types=('CSV (*.csv)',))
            if action == 'export':
                params['save_filename'] = 'employees.csv'
            paths = webview.windows[0].create_file_dialog(webview.OPEN_DIALOG if action == 'import' else webview.SAVE_DIALOG, **params)
            if not paths:
                return None
            path = Path(paths if isinstance(paths, str) else paths[0])
            if path.suffix.lower() != '.csv':
                return 'Выберите файл с расширением .csv.'
            with closing(connect(self._path)) as db:
                if action == 'export':
                    employee_data.export_csv(db, path)
                    return 'Список сотрудников экспортирован.'
                count = employee_data.import_csv(db, path)
                return f'Импортировано сотрудников: {count}.'
        except (OSError, UnicodeError, ValueError, sqlite3.Error) as error:
            return str(error)

    def save_task(
        self,
        key,
        name,
        employee,
        parent,
        start,
        finish,
        hours,
        template_id=None,
        options=None,
    ):
        from planner import (
            connect,
            number,
            ordered_tasks,
            snapshot,
            descendants,
            shifted,
        )
        from timeline import valid_color

        try:
            start, finish = date.fromisoformat(start), date.fromisoformat(finish)
            hours = number(hours)
            name = name.strip()
            if (
                not name
                or start > finish
                or not math.isfinite(hours)
                or not 0 <= hours <= 1000
            ):
                return "Проверьте название, даты и часы."
            values = (
                name,
                employee,
                parent,
                start.isoformat(),
                finish.isoformat(),
                hours,
            )
            with closing(connect(self._path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                rows = snapshot(db)[1]
                if key is not None and db.execute('SELECT 1 FROM task_periods WHERE task=? LIMIT 1', (key,)).fetchone():
                    previous = next((t for t in rows if t[0] == key), None)
                    if previous and ((start.isoformat(), finish.isoformat()) != (previous[4], previous[5]) or employee != previous[2] or hours != previous[6]):
                        return 'Сроки и исполнители этой задачи задаются в окне «Периоды и исполнители».'
                if options and options.get("expected") != [list(t) for t in rows]:
                    return "Задачи изменились. Обновите данные."
                product_lines.ensure(db)
                assigned = db.execute("SELECT line FROM project_lines WHERE project=?", (key,)).fetchone()
                if assigned and (parent is not None or (options or {}).get("line", assigned[0]) != assigned[0]):
                    return "Нельзя изменить принадлежность к линейке."
                task_id = key
                if key is None:
                    if template_id is not None:
                        item = next(
                            (
                                item
                                for item in templates.catalog(db)
                                if item.id == template_id
                            ),
                            None,
                        )
                        if item is None:
                            return "Шаблон уже удалён."
                        if options and options.get("template") != dict(
                            item._asdict(), total=item.total
                        ):
                            return "Норматив изменился. Обновите справочник."
                        if not options:
                            start = templates.finish(start, 1)
                            finish = templates.finish(start, item.days)
                            values = (
                                item.name,
                                employee,
                                parent,
                                start.isoformat(),
                                finish.isoformat(),
                                item.hours,
                            )
                    task_id = db.execute(
                        "INSERT INTO tasks(name,employee,parent,start,finish,hours) VALUES (?,?,?,?,?,?)",
                        values,
                    ).lastrowid
                    if template_id is not None:
                        templates.assign(db, task_id, item)
                        templates.set_color(db, task_id, item.color)
                elif not db.execute(
                    "UPDATE tasks SET name=?,employee=?,parent=?,start=?,finish=?,hours=? WHERE id=?",
                    (*values, key),
                ).rowcount:
                    return "Задача уже удалена."
                if not assigned and options and options.get("line") and parent is None:
                    product_lines.assign(
                        db, task_id, options["line"]
                    )
                    if options.get("common"):
                        db.execute("INSERT INTO common_tasks VALUES (?)", (task_id,))
                if options:
                    if key is not None and options.get("shift"):
                        old = next(t for t in rows if t[0] == key)
                        moves = shifted(
                            descendants(key, rows), start - date.fromisoformat(old[4])
                        )
                        db.executemany(
                            "UPDATE tasks SET start=?,finish=? WHERE id=?", moves
                        )
                    templates.set_color(db, task_id, valid_color(options["color"]))
                ordered_tasks(snapshot(db)[1])
        except (ValueError, sqlite3.Error):
            return "Проверьте даты, часы, исполнителя и родительскую задачу."
        return None

    def move_task(self, key, delta):
        from planner import connect
        from datetime import date, timedelta
        try:
            delta = int(delta)
            if not -3650 <= delta <= 3650 or not delta:
                return 'Укажите смещение от 1 до 3650 дней.'
            with closing(connect(self._path)) as db, db:
                rows = db.execute('SELECT id,parent,start,finish FROM tasks').fetchall()
                by_parent = {}
                for row in rows: by_parent.setdefault(row[1], []).append(row)
                root = next((r for r in rows if r[0] == int(key)), None)
                if not root: return 'Задача уже удалена.'
                ids=[]; pending=[root]
                while pending:
                    row=pending.pop(); ids.append(row[0]); pending.extend(by_parent.get(row[0], []))
                for task_id in ids:
                    row=db.execute('SELECT start,finish FROM tasks WHERE id=?',(task_id,)).fetchone()
                    start=date.fromisoformat(row[0])+timedelta(days=delta)
                    finish=date.fromisoformat(row[1])+timedelta(days=delta)
                    db.execute('UPDATE tasks SET start=?,finish=? WHERE id=?',(start.isoformat(),finish.isoformat(),task_id))
                    db.execute('UPDATE task_periods SET start=date(start, ?),finish=date(finish, ?) WHERE task=?', (f'{delta:+d} days', f'{delta:+d} days', task_id))
                db.execute('UPDATE execution SET baseline_start=date(baseline_start, ?), baseline_finish=date(baseline_finish, ?) WHERE task IN (%s)' % ','.join('?'*len(ids)), (f'{delta:+d} days', f'{delta:+d} days', *ids))
        except (ValueError, sqlite3.Error):
            return 'Не удалось сдвинуть сроки задачи.'
        return None

    def save_template(self, key, name, category, count, unit, hours, note, color):
        from planner import connect, number
        from timeline import valid_color

        try:
            templates.workdays(count, unit)
            hours = number(hours)
            if not name.strip() or not 0 <= hours <= 1000:
                return "Проверьте название и норму часов."
            values = (
                name.strip(),
                category.strip(),
                int(count),
                unit,
                hours,
                note.strip(),
                valid_color(color),
            )
            with closing(connect(self._path)) as db, db:
                if key is None:
                    db.execute(
                        "INSERT INTO task_templates(name,category,amount,unit,hours,note,color) VALUES (?,?,?,?,?,?,?)",
                        values,
                    )
                elif not db.execute(
                    "UPDATE task_templates SET name=?,category=?,amount=?,unit=?,hours=?,note=?,color=? WHERE id=?",
                    (*values, key),
                ).rowcount:
                    return "Шаблон уже удалён."
        except (ValueError, sqlite3.Error):
            return "Проверьте длительность, часы и доступ к базе."
        return None

    def remove_template(self, key):
        from planner import connect

        try:
            with closing(connect(self._path)) as db, db:
                db.execute("DELETE FROM task_templates WHERE id=?", (key,))
        except sqlite3.Error:
            return "Не удалось удалить шаблон."
        return None

    def remove_task(self, key):
        from planner import connect

        try:
            with closing(connect(self._path)) as db, db:
                db.execute("DELETE FROM tasks WHERE id=?", (key,))
        except sqlite3.Error:
            return "Не удалось удалить задачу."
        return None

    def ready(self):
        logging.getLogger("pywebview").info("HTML interface ready: version=%s", self._version)
        if self._ready is not None:
            temporary = self._ready.with_suffix(".tmp")
            temporary.write_text(self._version, encoding="utf-8")
            temporary.replace(self._ready)
            self._ready = None
        self._initialized.set()


def start(db_path, ready=None, version=None):
    import settings

    log_path = settings.LOCAL / "webview-start.log"
    logger = logging.getLogger("pywebview")
    handler = None
    stage = "подготовка профиля"
    try:
        profile = settings.LOCAL / "WebView2"
        profile.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.info(
            "Startup: frozen=%s updated=%s profile=%s",
            settings.FROZEN,
            ready is not None,
            profile,
        )
        with NamedTemporaryFile(dir=profile):
            pass

        stage = "загрузка pywebview"
        import webview
        from webview.http import BottleServer

        class ProfileAssetServer(BottleServer):
            @classmethod
            def start_server(cls, urls, http_port, **kwargs):
                # Persistent profiles otherwise share pywebview's default port.
                return super().start_server(urls, None, **kwargs)

        root = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "webui"
        api = DesktopAPI(db_path, ready, version)
        api._notice = catalog_io.initialize(db_path, settings.HOME)
        window = webview.create_window(
            "Workload Planner",
            str(root / "planner.html"),
            js_api=api,
            width=1524,
            height=960,
            min_size=(1000, 650),
            text_select=True,
        )
        closed = Event()
        window.events.closed += closed.set

        def verify_start():
            if api._initialized.wait(20) or closed.is_set():
                return
            logger.error(
                "Startup timed out: Edge controller or HTML/SQLite bridge did not report readiness"
            )
            window.destroy()

        stage = "создание окна WebView2 и подключение SQLite"
        webview.start(
            verify_start,
            gui="edgechromium",
            debug=False,
            private_mode=False,
            storage_path=str(profile),
            server=ProfileAssetServer,
        )
        if not api._initialized.is_set():
            raise RuntimeError("Интерфейс не подтвердил готовность.")
    except Exception as error:
        logger.exception(
            "Startup failed at %s (HRESULT=%s)", stage, getattr(error, "HResult", None)
        )
        if ready is None:
            ctypes.windll.user32.MessageBoxW(
                None,
                f"Не удалось открыть Workload Planner. Этап: {stage}.\n"
                f"Проверьте установку Microsoft Edge WebView2 Runtime и доступ на запись к профилю.\n\nЖурнал: {log_path}",
                "Workload Planner",
                0x10,
            )
        raise SystemExit(1) from error
    finally:
        if handler is not None:
            logger.removeHandler(handler)
            handler.close()
