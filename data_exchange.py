"""Selective portable JSON export and atomic import into a fresh database."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

FORMAT = 'WorkloadPlanner.data/1'
GROUPS = {
    'employees': ('employees', 'employee_profiles'),
    'catalog': ('task_templates', 'project_templates', 'project_steps'),
    'lines': ('product_lines', 'line_settings'),
    'tasks': ('tasks', 'task_norms', 'task_colors', 'task_links', 'project_lines', 'common_tasks', 'task_periods', 'period_assignments'),
    'execution': ('execution',),
    'annual': ('annual_staffing', 'routine_activities'),
}
LIMIT = 64 * 1024 * 1024


def selection(groups):
    if not isinstance(groups, list) or not groups or any(g not in GROUPS for g in groups):
        raise ValueError('Выберите хотя бы один раздел экспорта.')
    result = set(groups)
    if 'execution' in result:
        result.add('tasks')
    if 'tasks' in result:
        result.update(('employees', 'catalog', 'lines'))
    return [g for g in GROUPS if g in result]


def prepare(path):
    from web_frontend import _data
    from planner import connect
    _data(path)
    with closing(connect(path)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS task_links(predecessor INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE, successor INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE, PRIMARY KEY(predecessor,successor), CHECK(predecessor<>successor))')


def export_data(path, target, groups):
    from planner import connect
    from version import VERSION
    chosen = selection(groups)
    prepare(path)
    tables = {}
    with closing(connect(path)) as db, db:
        db.execute('BEGIN')
        for group in chosen:
            for table in GROUPS[group]:
                cursor = db.execute(f'SELECT * FROM {table}')
                rows = cursor.fetchall()
                if table == 'period_assignments' and 'execution' not in chosen:
                    rows = [(p,e,h,None,None,None,0,'') for p,e,h,*_ in rows]
                tables[table] = dict(columns=[c[0] for c in cursor.description], rows=rows)
    doc = dict(format=FORMAT, version=VERSION, created=datetime.now(timezone.utc).isoformat(), sections=chosen, tables=tables)
    data = json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
    if len(data) > LIMIT:
        raise ValueError('Экспорт превышает 64 МБ.')
    if Path(target).resolve() == Path(path).resolve():
        raise ValueError('Выберите отдельный JSON-файл.')
    with NamedTemporaryFile(dir=Path(target).parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(data)
    try:
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return chosen


def read_data(path):
    with Path(path).open('rb') as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError('Файл превышает 64 МБ.')
    try:
        doc = json.loads(data.decode('utf-8-sig'))
        chosen = selection(doc['sections'])
        expected = {t for g in chosen for t in GROUPS[g]}
        legacy = {'task_periods':['id','task','start','finish'], 'period_assignments':['period','employee','weekly_hours','actual_start','actual_finish','actual_hours','progress','reason'], 'line_settings':['line','owner','start'], 'common_tasks':['task']}
        for table, columns in legacy.items():
            if table in expected and table not in doc['tables']:
                doc['tables'][table] = {'columns':columns, 'rows':[]}
        if doc['format'] != FORMAT or set(doc['sections']) != set(chosen) or set(doc['tables']) != expected:
            raise ValueError()
        for content in doc['tables'].values():
            if not isinstance(content['columns'], list) or not isinstance(content['rows'], list):
                raise ValueError()
            for row in content['rows']:
                if not isinstance(row, list) or len(row) != len(content['columns']):
                    raise ValueError()
        return doc
    except (ValueError, KeyError, TypeError, AttributeError, UnicodeError) as error:
        raise ValueError('Некорректный файл общего экспорта.') from error


def import_data(path, source, replace=False):
    from planner import connect, ordered_tasks, snapshot
    doc = read_data(source)
    prepare(path)
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        # A fresh installation has one automatically created dynamic base project.
        for table in (t for group in GROUPS.values() for t in group):
            if table == 'project_templates':
                rows = db.execute('SELECT name,dynamic FROM project_templates').fetchall()
                if rows not in ([], [('Базовый проект', 1)]):
                    if not replace:
                        raise ValueError('Текущая база не пуста. Повторите импорт с подтверждением замены.')
            elif db.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone():
                if not replace:
                    raise ValueError('Текущая база не пуста. Повторите импорт с подтверждением замены.')
        if replace:
            for table in ('period_assignments','task_periods','common_tasks','task_links','project_lines','execution','task_norms','task_colors','tasks','project_steps','project_templates','task_templates','line_settings','employee_profiles','employees','product_lines','annual_staffing','routine_activities'):
                db.execute(f'DELETE FROM {table}')
        db.execute('PRAGMA defer_foreign_keys=ON')
        if 'catalog' in doc['sections']:
            db.execute('DELETE FROM project_templates')
        for group in doc['sections']:
            for table in GROUPS[group]:
                content = doc['tables'][table]
                columns = [r[1] for r in db.execute(f'PRAGMA table_info({table})')]
                if content['columns'] != columns:
                    raise ValueError('Структура файла не соответствует версии приложения.')
                placeholders = ','.join('?' for _ in columns)
                if table == 'execution':
                    db.execute('DELETE FROM execution')
                db.executemany(f'INSERT INTO {table} VALUES ({placeholders})', content['rows'])
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('В файле нарушены связи между данными.')
        ordered_tasks(snapshot(db)[1])
        if 'tasks' in doc['sections'] and 'execution' not in doc['sections']:
            db.execute('INSERT OR IGNORE INTO execution(task,baseline_start,baseline_finish) SELECT id,start,finish FROM tasks')
    return sum(len(t['rows']) for t in doc['tables'].values())
