"""Desktop shell for the visual Workload Planner mockup.

The HTML/CSS layout is kept as the source of truth for the released desktop
screen so the Windows build and localhost preview use the same visual system.
"""
from pathlib import Path
from datetime import date
import json, re, sqlite3, tempfile
import sys


def _data(db_path):
    db = sqlite3.connect(db_path)
    employees = db.execute("SELECT id,name,capacity FROM employees ORDER BY name,id").fetchall()
    tasks = db.execute("SELECT id,name,employee,parent,start,finish,hours FROM tasks ORDER BY id").fetchall()
    db.close()
    names = {row[0]: (i, row[1], row[2]) for i, row in enumerate(employees)}
    origin = date(2026, 12, 1)
    rows, roots = [], []
    children = {}
    for t in tasks:
        children.setdefault(t[3], []).append(t)
    def offset(value):
        return (date.fromisoformat(value) - origin).days + 1
    for t in tasks:
        if t[3] is not None:
            continue
        roots.append(len(rows))
        group = children.get(t[0], [])
        members = [t] + group
        rows.append([t[1], names.get(t[2], (0, "", 40))[0], min(offset(x[4]) for x in members), max(offset(x[5]) for x in members), 0])
        for child in group:
            rows.append([child[1], names.get(child[2], (0, "", 40))[0], offset(child[4]), offset(child[5]), float(child[6])])
    return {"names": [e[1] for e in employees], "rows": rows, "roots": roots}


def start(db_path, ready=None, version=None):
    import webview

    root = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "webui"
    html = (root / "planner.html").read_text(encoding="utf-8")
    data = _data(db_path)
    html = html.replace("<script>", "<script>window.__WP_DATA__=" + json.dumps(data, ensure_ascii=False) + ";", 1)
    html = re.sub(r"const rows=\[.*?const roots=\[0,6,10\]", "const rows=window.__WP_DATA__.rows;const roots=window.__WP_DATA__.roots", html, count=1, flags=re.S)
    html = re.sub(r"project\('225/60 R18.*?const hoursByDay=new Map\(\)", "const hoursByDay=new Map()", html, count=1, flags=re.S)
    page = Path(tempfile.gettempdir()) / "WorkloadPlanner" / "planner.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(html, encoding="utf-8")
    if ready and version:
        ready.write_text(version, encoding="utf-8")
    webview.create_window(
        "Workload Planner",
        page.as_uri(),
        width=1524,
        height=960,
        min_size=(1000, 650),
        text_select=True,
    )
    webview.start(gui="edgechromium", debug=False)
