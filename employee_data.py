"""Employee profiles and transactional CSV exchange."""
import csv
import math
import re

HEADERS = ['Имя', 'Часов в неделю', 'Должность', 'Отдел', 'Цвет', 'Комментарий', 'Архив']


def values(name, capacity, role='', team='', color='#3072dc', note='', archived=0):
    capacity = float(str(capacity).replace(',', '.'))
    if not name.strip() or not math.isfinite(capacity) or not 0 < capacity <= 168:
        raise ValueError('Укажите имя и ставку больше 0 и не больше 168 часов.')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
        raise ValueError('Цвет должен иметь формат #RRGGBB.')
    if str(archived) not in ('0', '1'):
        raise ValueError('Архив: допустимы значения 0 и 1.')
    return name.strip(), capacity, role.strip(), team.strip(), color, note.strip(), int(archived)


def save(db, key, fields):
    name, capacity, *profile = fields
    if key is None:
        key = db.execute('INSERT INTO employees(name,capacity) VALUES (?,?)', (name, capacity)).lastrowid
    elif not db.execute('UPDATE employees SET name=?,capacity=? WHERE id=?', (name, capacity, key)).rowcount:
        raise ValueError('Сотрудник не найден.')
    db.execute('INSERT INTO employee_profiles(employee,role,team,color,note,archived) VALUES (?,?,?,?,?,?) ON CONFLICT(employee) DO UPDATE SET role=excluded.role,team=excluded.team,color=excluded.color,note=excluded.note,archived=excluded.archived', (key, *profile))
    return key


def export_csv(db, path):
    rows = db.execute("SELECT e.name,e.capacity,coalesce(p.role,''),coalesce(p.team,''),coalesce(p.color,'#3072dc'),coalesce(p.note,''),coalesce(p.archived,0) FROM employees e LEFT JOIN employee_profiles p ON p.employee=e.id ORDER BY e.name,e.id")
    with open(path, 'w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream, delimiter=';')
        writer.writerow(HEADERS)
        writer.writerows(rows)


def import_csv(db, path):
    with open(path, encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, delimiter=';')
        if not reader.fieldnames or not set(HEADERS).issubset(reader.fieldnames):
            raise ValueError('Используйте CSV, созданный кнопкой «Экспорт».')
        parsed = []
        seen = set()
        for line, row in enumerate(reader, 2):
            try:
                fields = values(*(row[h] for h in HEADERS))
                if fields[0] in seen:
                    raise ValueError('Имя повторяется в файле.')
                seen.add(fields[0])
                matches = db.execute('SELECT id FROM employees WHERE name=?', (fields[0],)).fetchall()
                if len(matches) > 1:
                    raise ValueError('В базе несколько сотрудников с таким именем.')
                parsed.append((matches[0][0] if matches else None, fields))
            except (ValueError, TypeError, AttributeError) as error:
                raise ValueError(f'Строка {line}: {error}') from error
    with db:
        for key, fields in parsed:
            save(db, key, fields)
    return len(parsed)
