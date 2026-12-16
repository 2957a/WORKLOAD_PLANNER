"""Линейки объединяют проекты без изменения иерархии задач."""


def ensure(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS product_lines(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE)"
    )
    db.execute("""CREATE TABLE IF NOT EXISTS project_lines(
        project INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
        line INTEGER NOT NULL REFERENCES product_lines(id) ON DELETE RESTRICT)""")


def assign(db, project, line):
    ensure(db)
    db.execute("DELETE FROM project_lines WHERE project=?", (project,))
    if line is not None:
        db.execute("INSERT INTO project_lines VALUES (?,?)", (project, line))


def save(db, key, name):
    ensure(db)
    if name is None and key is not None:
        if db.execute("SELECT 1 FROM project_lines WHERE line=?", (key,)).fetchone():
            return "Сначала перенесите проекты в другую линейку или снимите привязку."
        db.execute("DELETE FROM product_lines WHERE id=?", (key,))
        return
    name = name.strip()
    if not name or len(name) > 100:
        return "Введите название до 100 символов."
    if any(
        i != key and n.casefold() == name.casefold()
        for i, n in db.execute("SELECT * FROM product_lines")
    ):
        return "Такая линейка уже есть."
    if key is None:
        db.execute("INSERT INTO product_lines(name) VALUES (?)", (name,))
    elif not db.execute(
        "UPDATE product_lines SET name=? WHERE id=?", (name, key)
    ).rowcount:
        return "Линейка удалена. Обновите данные."
