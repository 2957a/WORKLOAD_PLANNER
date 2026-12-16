"""Шаблоны проектов в общей базе. Действующие проекты хранят снимки нормативов."""

import templates


def ensure(db):
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='project_templates'"
    ).fetchone():
        return
    db.execute(
        "CREATE TABLE project_templates(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, dynamic INTEGER NOT NULL DEFAULT 0)"
    )
    db.execute("""CREATE TABLE project_steps(
       project INTEGER NOT NULL REFERENCES project_templates ON DELETE CASCADE,
       template INTEGER NOT NULL REFERENCES task_templates ON DELETE CASCADE,
       PRIMARY KEY(project,template))""")
    db.execute("INSERT INTO project_templates(name,dynamic) VALUES('Базовый проект',1)")


def listing(db, catalog):
    result = []
    for key, name, dynamic in db.execute("SELECT * FROM project_templates ORDER BY id"):
        ids = (
            [t.id for t in catalog]
            if dynamic
            else [
                r[0]
                for r in db.execute(
                    "SELECT template FROM project_steps WHERE project=? ORDER BY template",
                    (key,),
                )
            ]
        )
        result.append(dict(id=key, name=name, ids=ids, dynamic=bool(dynamic)))
    return result


def steps(db, ids):
    selected = set(ids)
    items = [t for t in templates.catalog(db) if t.id in selected]
    if not items or [t.id for t in items] != ids:
        raise ValueError(
            "Выберите этапы по порядку номеров. Если справочник изменился, обновите данные."
        )
    return items


def save(db, key, name, ids):
    ensure(db)
    if ids is None:
        if not db.execute("DELETE FROM project_templates WHERE id=?", (key,)).rowcount:
            raise ValueError("Шаблон уже удалён.")
        return
    name = name.strip()
    if not name:
        raise ValueError("Введите название шаблона.")
    if any(
        n.casefold() == name.casefold() and i != key
        for i, n in db.execute("SELECT id,name FROM project_templates")
    ):
        raise ValueError("Это название уже занято.")
    items = steps(db, ids)
    if key is None:
        key = db.execute(
            "INSERT INTO project_templates(name) VALUES(?)", (name,)
        ).lastrowid
    else:
        if not db.execute(
            "UPDATE project_templates SET name=?,dynamic=0 WHERE id=?", (name, key)
        ).rowcount:
            raise ValueError("Шаблон уже удалён.")
        db.execute("DELETE FROM project_steps WHERE project=?", (key,))
    db.executemany(
        "INSERT INTO project_steps VALUES(?,?)", [(key, t.id) for t in items]
    )


def create(db, name, employee, start, ids):
    plan = templates.schedule(start, steps(db, ids))
    if not name.strip():
        raise ValueError("Введите название проекта.")
    insert = (
        "INSERT INTO tasks(name,employee,parent,start,finish,hours) VALUES(?,?,?,?,?,?)"
    )
    root = db.execute(
        insert, (name.strip(), employee, None, str(start), str(plan[-1][2]), 0)
    ).lastrowid
    for t, a, b in plan:
        child = db.execute(
            insert, (t.name, employee, root, str(a), str(b), t.hours)
        ).lastrowid
        templates.assign(db, child, t)
        templates.set_color(db, child, t.color)
    return root
