"""Обмен только нормативами и составом проектов. Файл не содержит рабочих назначений."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime

import project_templates
import templates
import updater

FORMAT = "WorkloadPlanner.templates/1"
LIMIT = 16 * 1024 * 1024


def export_catalog(db, path):
    with db:
        db.execute("BEGIN")
        project_templates.ensure(db)
        items = templates.catalog(db)
        projects = project_templates.listing(db, items)
        payload = dict(
            format=FORMAT, tasks=[t._asdict() for t in items], projects=projects
        )
    data = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False).encode()
    if len(data) > LIMIT:
        raise ValueError("Размер справочников превышает 16 МБ.")
    path.write_bytes(data)


def valid_id(value):
    return type(value) is int and 0 < value < 2**53


def read_catalog(path):
    with path.open("rb") as f:
        data = f.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Размер файла превышает 16 МБ.")
    try:
        doc = json.loads(data.decode("utf-8-sig"))
        if (
            doc["format"] != FORMAT
            or not isinstance(doc["tasks"], list)
            or not isinstance(doc["projects"], list)
        ):
            raise ValueError
        items = [templates.Template(**t) for t in doc["tasks"]]
        ids = [t.id for t in items]
        if ids != sorted(set(ids)):
            raise ValueError
        for t in items:
            if not (
                valid_id(t.id)
                and valid_id(t.count)
                and t.days > 0
                and all(isinstance(s, str) for s in (t.name, t.category, t.note))
                and t.name.strip()
                and type(t.hours) in (float, int)
                and 0 <= t.hours <= 1000
                and re.fullmatch(r"#[a-fA-F0-9]{6}", t.color)
            ):
                raise ValueError
        names = set()
        known = set(ids)
        for p in doc["projects"]:
            name = p["name"].strip().casefold()
            keys = p["ids"]
            if not (
                name
                and name not in names
                and type(p["dynamic"]) is bool
                and isinstance(keys, list)
                and all(valid_id(k) and k in known for k in keys)
                and keys == sorted(set(keys))
                and (not p["dynamic"] or keys == ids)
            ):
                raise ValueError
            names.add(name)
        return items, doc["projects"]
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise ValueError("Проверьте формат файла и ссылки на типовые задачи.") from None


def merge(db, content, *, fresh=False):
    items, projects = content
    with db:
        db.execute("BEGIN IMMEDIATE")
        project_templates.ensure(db)
        existing = templates.catalog(db)
        library = project_templates.listing(db, existing)
        if fresh:
            if existing or db.execute("SELECT 1 FROM tasks").fetchone():
                raise ValueError("База уже используется.")
            db.execute("DELETE FROM project_templates")
            library = []
        names = {p["name"].strip().casefold() for p in library}
        by_name = {t.name.strip().casefold(): t for t in existing}
        mapping = {}
        added = created = 0
        for t in items:
            local = by_name.get(t.name.strip().casefold())
            if local:
                if local[1:] != t[1:]:
                    raise ValueError(
                        f"У задачи «{t.name}» другой норматив. Переименуйте её перед импортом. Изменения отменены."
                    )
                mapping[t.id] = local.id
            else:
                cursor = db.execute(
                    "INSERT INTO task_templates VALUES(?,?,?,?,?,?,?,?)",
                    (t.id if fresh else None, *t[1:]),
                )
                mapping[t.id] = cursor.lastrowid
                added += 1
        for p in projects:
            if p["name"].strip().casefold() in names:
                continue
            dynamic = p["dynamic"] and (fresh or not existing)
            key = db.execute(
                "INSERT INTO project_templates(name,dynamic) VALUES(?,?)",
                (p["name"], dynamic),
            ).lastrowid
            if not dynamic:
                db.executemany(
                    "INSERT INTO project_steps VALUES(?,?)",
                    [(key, mapping[i]) for i in p["ids"]],
                )
            created += 1
        return f"Добавлено задач — {added}, шаблонов проектов — {created}. Пропущено одноимённых шаблонов — {len(projects)-created}."


def initialize(path, home):
    from planner import connect

    source = home / "Defaults" / "templates.json"
    if path.exists() or not source.is_file():
        return None
    try:
        content = read_catalog(source)
        with closing(connect(path)) as db:
            merge(db, content, fresh=True)
    except (OSError, ValueError, sqlite3.Error):
        return "Не удалось загрузить Defaults/templates.json. Проверьте файл и выполните импорт в разделе «Управление данными»."
    return None


def backup(path):
    target = (
        path.parent
        / "Backups"
        / datetime.now().strftime("planner-%Y%m%d-%H%M%S-%f.sqlite3")
    )
    updater.snapshot(path, target)
    return target
