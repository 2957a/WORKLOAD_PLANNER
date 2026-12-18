import display_options as ui
import execution
import settings
from version import VERSION
import timeline as tl
import re
import templates as tpl
import task_picker
from date_picker import display, parse, popup
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from contextlib import contextmanager, closing
from collections import defaultdict
import sqlite3, os, datetime as dt, csv
from pathlib import Path

D = dt.date
ROOT = settings.data()


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=2)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        tpl.migrate(
            db,
            path,
            """CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY,name TEXT NOT NULL,capacity REAL NOT NULL CHECK(capacity>0)); CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,name TEXT NOT NULL,employee INTEGER NOT NULL REFERENCES employees(id),parent INTEGER REFERENCES tasks(id) ON DELETE CASCADE,start TEXT NOT NULL,finish TEXT NOT NULL,hours REAL NOT NULL CHECK(hours>=0)); CREATE TABLE IF NOT EXISTS employee_profiles(employee INTEGER PRIMARY KEY REFERENCES employees(id) ON DELETE CASCADE,role TEXT NOT NULL DEFAULT '',team TEXT NOT NULL DEFAULT '',color TEXT NOT NULL DEFAULT '#3072dc',note TEXT NOT NULL DEFAULT '',archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)));""",
        )
        db.execute("CREATE TABLE IF NOT EXISTS employee_profiles(employee INTEGER PRIMARY KEY REFERENCES employees(id) ON DELETE CASCADE,role TEXT NOT NULL DEFAULT '',team TEXT NOT NULL DEFAULT '',color TEXT NOT NULL DEFAULT '#3072dc',note TEXT NOT NULL DEFAULT '',archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)))")
        import task_assignments
        task_assignments.ensure(db)
        db.commit()
        return db
    except Exception:
        db.close()
        raise


def snapshot(db):
    es = db.execute(
        "SELECT id,name,capacity FROM employees ORDER BY name,id"
    ).fetchall()
    ts = db.execute(
        "SELECT id,name,employee,parent,start,finish,hours FROM tasks ORDER BY id"
    ).fetchall()
    return es, ts


class Conflict(ValueError):
    pass


@contextmanager
def write(db, expected):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if snapshot(db) != expected:
            raise Conflict(
                "Данные изменились в другом окне. Проверьте обновлённый список и повторите операцию."
            )
        yield
        ordered_tasks(snapshot(db)[1])


def ordered_tasks(rows):
    children = defaultdict(list)
    for row in rows:
        children[row[3]].append(row)
    stack = [(t, 0) for t in reversed(children[None])]
    result = []
    while stack:
        t, depth = stack.pop()
        result.append((t, depth))
        stack.extend((child, depth + 1) for child in reversed(children[t[0]]))
    if len(result) != len(rows):
        missing = {t[0] for t in rows} - {t[0] for t, _ in result}
        raise ValueError(
            "Цикл или отсутствующий родитель. Проверьте задачи с номерами: "
            + ", ".join(map(str, sorted(missing)))
        )
    return result


def descendants(i, rows):
    ids = {i}
    result = []
    for t, _ in ordered_tasks(rows):
        if t[3] in ids:
            ids.add(t[0])
            result.append(t)
    return result


def number(value):
    try:
        return float(value.strip().replace(",", "."))
    except ValueError:
        raise ValueError("Введите число часов, например 37,5.") from None


def date(value):
    try:
        d = D.fromisoformat(value.strip())
        if str(d) == value.strip():
            return d
    except ValueError:
        pass
    raise ValueError("Введите существующую дату в формате ГГГГ-ММ-ДД.")


ROOT_LABEL = "Без проекта"
DIRECT = "Непосредственно в проекте"


def project_options(rows, editing):
    excluded = (
        {editing} | {t[0] for t in descendants(editing, rows)}
        if editing is not None
        else set()
    )
    projects = {ROOT_LABEL: {"—": None}}
    for task, depth in ordered_tasks(rows):
        key, name = task[:2]
        if key in excluded:
            continue
        if not depth:
            project = f"{key} — {name}"
            projects[project] = {DIRECT: key}
        else:
            indent = "    " * min(depth - 1, 10)
            projects[project][f"{indent}{key} — {name}"] = key
    return projects


def suggested_start(parent, rows):
    previous = next((t for t in reversed(rows) if t[3] == parent), None)
    if previous is None:
        return date(next(t[4] for t in rows if t[0] == parent))
    end = date(previous[5])
    return end + dt.timedelta(days={4: 3, 5: 2}.get(end.weekday(), 1))


def duration(a, b):
    if b < a:
        raise ValueError("Окончание раньше начала")
    days = (b - a).days + 1
    weeks, rest = divmod(days, 7)
    return days, 5 * weeks + sum((a.weekday() + j) % 7 < 5 for j in range(rest))


def deviation(a, b, lo, hi):
    lines = []
    if a < lo:
        lines.append(f"Начало {display(a)} раньше {display(lo)} на {(lo-a).days} дн.")
    if b > hi:
        lines.append(f"Окончание {display(b)} позже {display(hi)} на {(b-hi).days} дн.")
    return "\n".join(lines)


def segments(a, b, bounds, first, last):
    # Полуоткрытые интервалы в днях от начала видимого ISO-года.
    start = max(0, (a - first).days)
    end = min((last - first).days, (b - first).days + 1)
    if start >= end:
        return
    left, right = start, end
    if bounds:
        left = max(start, min(end, (bounds[0] - first).days))
        right = min(end, max(start, (bounds[1] - first).days + 1))
    for x, y, outside in [
        (start, left, True),
        (left, right, False),
        (right, end, True),
    ]:
        if x < y:
            yield x, y, outside


def shifted(rows, delta):
    try:
        return [(str(date(t[4]) + delta), str(date(t[5]) + delta), t[0]) for t in rows]
    except OverflowError:
        raise ValueError(
            "Перенос выходит за пределы допустимых дат. Измените дату начала."
        ) from None


def parent_warning(old, rows):
    parent = old[3]
    if parent is not None and sum(t[3] == parent for t in rows) == 1:
        group = next(t for t in rows if t[0] == parent)
        return f"У задачи «{group[1]}» не останется подзадач. Её часы ({group[6]:g} ч/нед.) снова войдут в загрузку."
    return ""


def load_cell(pct):
    color = (
        "#c03939"
        if pct > 100
        else "#e6b44a" if pct > 80 else "#8bc8a5" if pct else "#f1f5f9"
    )
    label = f"{pct:.0f}%"
    for threshold in (0, 80, 100):
        if pct > threshold and round(pct) == threshold:
            label = f">{threshold}%"
    return color, label


def weeks_for(year):
    return [
        D.fromisocalendar(year, w, 1)
        for w in range(1, D(year, 12, 28).isocalendar().week + 1)
    ]


def weekly(t, w):
    a, b = D.fromisoformat(t[4]), D.fromisoformat(t[5])
    lo = max(a, w)
    hi = min(b, w + dt.timedelta(days=6))
    return (
        t[6]
        * sum(
            (lo + dt.timedelta(days=i)).weekday() < 5
            for i in range(max(0, (hi - lo).days + 1))
        )
        / 5
    )


def planned_hours(es, ts, weeks):
    parents = {t[3] for t in ts}
    hours = {e[0]: [0.0] * len(weeks) for e in es}
    totals = [0.0] * len(weeks)
    for t in ts:
        if t[0] in parents:
            continue
        first = max(0, (date(t[4]) - weeks[0]).days // 7)
        stop = min(len(weeks), (date(t[5]) - weeks[0]).days // 7 + 1)
        for j in range(first, stop):
            h = weekly(t, weeks[j])
            hours[t[2]][j] += h
            totals[j] += h
    for key, name, cap in es:
        yield name, cap, hours[key]
    yield "Итого по отделу", sum(e[2] for e in es), totals


def load_rows(es, ts, weeks):
    for name, cap, values in planned_hours(es, ts, weeks):
        yield name, [load_cell(h / cap * 100 if cap else 0) for h in values]


def week_details(es, ts, week, employee=None):
    names = {e[0]: e[1] for e in es}
    parents = {t[3] for t in ts}
    projects = {}
    records = []
    for t, _ in ordered_tasks(ts):
        projects[t[0]] = t[1] if t[3] is None else projects[t[3]]
        if t[0] in parents or (employee is not None and employee != t[2]):
            continue
        hours = weekly(t, week)
        if hours:
            records.append(
                (
                    t[0],
                    names[t[2]],
                    projects[t[0]] if t[3] is not None else "—",
                    t[1],
                    hours,
                )
            )
    return records


class App(tk.Tk):
    def __init__(self, db, layout_path=None):
        self.db = db
        super().__init__()
        self.title(f"Workload Planner {VERSION}")
        self.geometry("1250x760")
        self.minsize(1000, 540)
        self.opened = set()
        self.pending = None
        self.anchor = D.today()
        self.filters = {}
        self.compact = tk.BooleanVar(value=False)
        self.scale = tk.StringVar(value="Квартал")
        self.configure(bg="white")
        style = ttk.Style(self)
        style.theme_use("clam")
        tl.mode_style(self, style)
        style.configure(
            ".",
            background="white",
            foreground=tl.NAVY,
            font=("Segoe UI", 10),
            bordercolor=tl.LINE,
        )
        style.configure(
            "Treeview", rowheight=32, background="white", fieldbackground="white"
        )
        style.configure(
            "Treeview.Heading",
            background="#eff3f8",
            padding=7,
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Treeview",
            background=[("selected", "#dcecff")],
            foreground=[("selected", tl.NAVY)],
        )
        style.configure(
            "TButton",
            padding=(6, 6),
            background="#f9fafc",
            lightcolor="white",
            darkcolor=tl.LINE,
        )
        style.map("TButton", background=[("active", "#e2edfb")])
        style.configure(
            "Gold.TButton",
            background=tl.GOLD,
            foreground="white",
            font=("Segoe UI", 10, "bold"),
            bordercolor=tl.GOLD,
            lightcolor=tl.GOLD,
            darkcolor=tl.GOLD,
        )
        style.map("Gold.TButton", background=[("active", "#1e50aa")])
        style.configure("TNotebook", borderwidth=0, tabmargins=0)
        style.configure(
            "TNotebook.Tab",
            padding=(16, 9),
            font=("Segoe UI", 11),
            background="white",
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#fff5d5")],
            padding=[("selected", (16, 9))],
            darkcolor=[("selected", tl.GOLD)],
        )
        bar = tk.Frame(self, bg=tl.NAVY, padx=18, pady=9)
        bar.pack(fill="x")
        tk.Label(
            bar,
            text="WORKLOAD PLANNER",
            font=("Segoe UI", 20, "bold"),
            bg=tl.NAVY,
            fg="white",
        ).pack(side="left")
        self.logo = tk.PhotoImage(file=str(Path(__file__).with_name("bear.png")))
        tk.Label(bar, image=self.logo, bg=tl.NAVY).pack(side="left", padx=9)
        if os.name == "nt":
            self.iconbitmap(default=str(Path(__file__).with_name("bear.ico")))
        else:
            self.iconphoto(True, self.logo)
        self.year = tk.StringVar(value=str(self.anchor.year))
        tk.Button(
            bar,
            text="↻  Обновить",
            command=self.refresh,
            bg=tl.NAVY,
            fg="white",
            relief="flat",
            font=("Segoe UI", 12),
            cursor="hand2",
        ).pack(side="right", padx=(18, 0))
        y = ttk.Combobox(
            bar,
            font=("Segoe UI", 13, "bold"),
            textvariable=self.year,
            justify="center",
            values=list(range(2000, 2101)),
            width=6,
            state="readonly",
        )
        y.pack(side="right")
        self.year_box = y
        pop = self.tk.call("ttk::combobox::PopdownWindow", str(y))
        try:
            self.tk.call(str(pop) + ".f.l", "configure", "-justify", "center")
        except tk.TclError:
            # В старых сборках Tk список не поддерживает -justify.
            pass
        y.bind("<<ComboboxSelected>>", self.choose_year)
        tk.Label(
            bar, text="ISO-год", font=("Segoe UI", 13), bg=tl.NAVY, fg="white"
        ).pack(side="right", padx=12)
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=5)
        self.et = self.make_table(
            "Сотрудники",
            ("name", "capacity", "role", "team", "note", "status"),
            ("Сотрудник", "Часов / неделю", "Должность", "Отдел / команда", "Комментарий", "Статус"),
            self.edit_employee,
            self.delete_employee,
        )
        self.search = tk.StringVar()
        self.template_table = self.make_table(
            "Справочник задач",
            ("id", "name", "category", "duration", "hours", "total", "note"),
            (
                "№",
                "Типовая задача",
                "Категория",
                "Срок",
                "Часов / нед.",
                "Всего часов",
                "Примечание",
            ),
            self.edit_template,
            self.delete_template,
            True,
        )
        self.catalog_view = ui.Catalog(self)
        self.search.trace_add("write", self.filter_catalog)
        self.tt = self.make_table(
            "Задачи",
            ("name", "employee", "parent", "start", "finish", "hours"),
            (
                "Задача",
                "Исполнитель",
                "Родитель",
                "Начало",
                "Окончание",
                "Часов / неделю",
            ),
            self.edit_task,
            self.delete_task,
        )
        self.tt.bind("<Button-3>", self.task_menu)
        self.chart = tl.Grid(self.tabs, self)
        self.capacity = tl.Grid(self.tabs, self, True)
        self.load_mode = "Обычный"
        self.gantt = self.chart.body
        self.load = self.capacity.body
        self.gantt.tag_bind("bar", "<Enter>", self.bar_hint)
        self.gantt.tag_bind("bar", "<Leave>", lambda e: self.gantt.delete("hint"))
        self.tabs.bind("<<NotebookTabChanged>>", lambda e: self.queue_draw())
        self.tabs.select(self.chart.frame)
        footer = tk.Frame(self, bg="#eef2f8")
        footer.pack(side="bottom", fill="x", before=self.tabs)
        self.status = tk.Label(footer, bg="#eef2f8", fg=tl.NAVY, padx=15, pady=6)
        self.status.pack(side="left")

        def check_updates():
            try:
                settings.launch("Launcher.exe", "--check")
            except OSError:
                messagebox.showerror("Обновления", "Не удалось открыть Launcher.exe.")

        tk.Button(
            footer,
            text="Проверить обновления",
            bg="#eef2f8",
            fg=tl.NAVY,
            relief="flat",
            command=check_updates,
        ).pack(side="right")
        tk.Button(
            footer,
            text=f"V{VERSION}   ⓘ",
            bg="#eef2f8",
            fg=tl.NAVY,
            relief="flat",
            command=lambda: messagebox.showinfo(
                "О программе",
                f"Workload Planner V{VERSION}\nБаза данных\n{self.db.execute('PRAGMA database_list').fetchone()[2]}",
            ),
        ).pack(side="right", padx=10)
        self.layout = ui.Layout(self, layout_path)
        tk.Button(
            footer,
            text="Сбросить вид",
            bg="#eef2f8",
            fg=tl.NAVY,
            relief="flat",
            command=self.layout.reset,
        ).pack(side="right")
        self.refresh()

    def destroy(self):
        layout = getattr(self, "layout", None)
        if layout and layout.path:
            layout.write(layout.snapshot())
        super().destroy()

    def open_week(self, event):
        row = int(self.load.canvasy(event.y) // self.capacity.rh)
        col = int(self.load.canvasx(event.x) // self.capacity.col_width)
        es, ts = self.rows
        if not (0 <= row <= len(es) and 0 <= col < len(self.weeks)):
            return
        week = self.weeks[col]
        key, name, cap = (
            es[row] if row < len(es) else (None, "Отдел", sum(e[2] for e in es))
        )
        records = week_details(es, ts, week, key)
        ui.week_dialog(self, name, cap, week, records)

    def set_load_mode(self, mode):
        self.load_mode = mode
        self.redraw(True)

    def personal_heatmap(self):
        es, ts = self.rows
        win = tk.Toplevel(self)
        win.title("Личная загрузка сотрудников")
        win.geometry("980x430")
        win.configure(bg="white")
        top = ttk.Frame(win, padding=10); top.pack(fill="x")
        ttk.Label(top, text="Сотрудник:").pack(side="left")
        selected = tk.StringVar(value=es[0][1] if es else "")
        names = {e[1]: e for e in es}
        combo = ttk.Combobox(top, textvariable=selected, values=list(names), state="readonly", width=28)
        combo.pack(side="left", padx=8)
        canvas = tk.Canvas(win, bg="white", highlightthickness=0)
        canvas.pack(fill="both", expand=True, padx=12, pady=8)
        def draw(*_):
            canvas.delete("all")
            emp = names.get(selected.get())
            if not emp: return
            start = self.anchor.replace(month=1, day=1)
            start -= dt.timedelta(days=start.weekday())
            vals = dict((d, h) for d, h in self._daily_hours(emp[0], ts, start, 371))
            for day in range(371):
                d = start + dt.timedelta(days=day); week, row = day // 7, day % 7
                x, y = 42 + week * 17, 40 + row * 17
                h = vals.get(d, 0); ratio = min(1, h / max(1, emp[2] / 5))
                color = "#eef3f8" if not h else ("#cfe8df" if ratio < .8 else "#f6d79c" if ratio <= 1 else "#efb1b1")
                canvas.create_rectangle(x, y, x + 13, y + 13, fill=color, outline="white")
            canvas.create_text(42, 18, anchor="w", text=f"{selected.get()} · {start:%Y}", fill=tl.NAVY, font=("Segoe UI", 11, "bold"))
        combo.bind("<<ComboboxSelected>>", draw); draw()

    def _daily_hours(self, employee, tasks, start, days):
        result = []
        for i in range(days):
            d = start + dt.timedelta(days=i); total = 0
            if d.weekday() < 5:
                for t in tasks:
                    if t[2] == employee and date(t[4]) <= d <= date(t[5]):
                        span = max(1, (date(t[5]) - date(t[4])).days + 1)
                        total += float(t[6]) / span
            result.append((d, total))
        return result

    def load_report(self):
        es, ts = self.rows
        win = tk.Toplevel(self); win.title("Отчёт по загрузке"); win.geometry("430x420")
        frm = ttk.Frame(win, padding=14); frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Параметры отчёта", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 10))
        ttk.Label(frm, text="Сотрудники (Ctrl/Shift для выбора):").pack(anchor="w")
        lb = tk.Listbox(frm, selectmode="extended", height=7, exportselection=False)
        for e in es: lb.insert("end", e[1])
        lb.selection_set(0, "end"); lb.pack(fill="x", pady=5)
        detail = tk.StringVar(value="Итоги")
        ttk.Label(frm, text="Детализация:").pack(anchor="w")
        ttk.Combobox(frm, textvariable=detail, values=("Итоги", "По дням", "По неделям", "По месяцам"), state="readonly").pack(fill="x", pady=5)
        ttk.Checkbutton(frm, text="Только перегрузка (>100%)", variable=tk.BooleanVar(value=False)).pack(anchor="w", pady=5)
        def export(kind):
            chosen = [es[i] for i in lb.curselection()]
            if not chosen: return
            path = filedialog.asksaveasfilename(parent=win, defaultextension=".pdf" if kind == "pdf" else ".xls", filetypes=(("PDF", "*.pdf"),) if kind == "pdf" else (("Excel", "*.xls"),))
            if not path: return
            rows = [(e[1], e[2], sum(float(t[6]) for t in ts if t[2] == e[0] and t[3] is not None)) for e in chosen]
            if kind == "xls":
                html = '<html><meta charset="utf-8"><table border="1"><tr><th>Сотрудник</th><th>Норма, ч/нед</th><th>План, ч</th><th>Средняя загрузка</th></tr>'
                for n, cap, hours in rows: html += f'<tr><td>{n}</td><td>{cap:.1f}</td><td>{hours:.1f}</td><td>{hours / max(1, cap) * 100:.0f}%</td></tr>'
                Path(path).write_text(html + "</table></html>", encoding="utf-8")
            else:
                try:
                    from reportlab.lib.pagesizes import A4
                    from reportlab.pdfgen import canvas
                    pdf = canvas.Canvas(path, pagesize=A4); y = 800
                    pdf.setFont("Helvetica-Bold", 15); pdf.drawString(40, y, "Workload Planner - Workload report"); y -= 28
                    pdf.setFont("Helvetica", 10)
                    for n, cap, hours in rows: pdf.drawString(40, y, f"{n}: plan {hours:.1f} h, capacity {cap:.1f} h/week, load {hours / max(1, cap) * 100:.0f}%"); y -= 18
                    pdf.save()
                except ImportError:
                    messagebox.showerror("PDF", "Для PDF нужен пакет reportlab.", parent=win)
        ttk.Button(frm, text="Скачать PDF", command=lambda: export("pdf")).pack(side="left", pady=12)
        ttk.Button(frm, text="Скачать Excel", command=lambda: export("xls")).pack(side="left", padx=8, pady=12)

    def selected(self):
        selection = self.tt.selection()
        return int(selection[0]) if selection else None

    def act(self, action):
        key = self.selected()
        if key is not None and any(t[0] == key for t, _ in self.chart.rows):
            action(key)
        else:
            messagebox.showinfo("Задачи", "Выберите строку на диаграмме.")

    def expand(self, state):
        self.opened = self.parents.copy() if state else set()
        for key in self.parents:
            self.tt.item(str(key), open=state)
        if not state and self.tt.selection():
            key = self.tt.selection()[0]
            while self.tt.parent(key):
                key = self.tt.parent(key)
            self.tt.selection_set(key)
        self.redraw()

    def toggle(self, key):
        self.tt.item(str(key), open=key not in self.opened)
        self.sync_tree()

    def sync_tree(self):
        self.opened = {k for k in self.parents if self.tt.item(str(k), "open")}
        self.redraw()

    def queue_draw(self):
        if self.pending is None:
            self.pending = self.after_idle(self.redraw)

    def choose_year(self, event):
        self.anchor = self.anchor.replace(day=1, year=int(self.year.get()))
        if self.scale.get() == tl.PROJECT:
            self.scale.set("Год")
        self.redraw(True)

    def today(self):
        self.anchor = D.today()
        if self.scale.get() == tl.PROJECT:
            self.scale.set("Квартал")
        self.year.set(str(self.anchor.year))
        self.redraw(True)
        for panel in [self.chart, self.capacity]:
            if panel.now is not None:
                width = float(panel.body.cget("scrollregion").split()[2])
                panel.body.xview_moveto(
                    max(0, (panel.now - panel.body.winfo_width() / 2) / width)
                )

    def move(self, n):
        if self.scale.get() == tl.PROJECT:
            self.scale.set("Квартал")
        new = (
            self.anchor + dt.timedelta(days=n)
            if self.scale.get() == "День"
            else tl.shift(self.anchor, n * tl.SCALES[self.scale.get()])
        )
        if 2000 <= new.year <= 2100:
            self.anchor = new
            self.year.set(str(new.year))
            self.redraw(True)

    def zoom(self, n):
        options = list(tl.SCALES)
        current = self.scale.get()
        index = options.index(current) if current in options else 1
        self.scale.set(options[max(0, min(index + n, len(options) - 1))])
        self.redraw(True)

    def edit_execution(self):
        self.act(lambda key: execution.edit(self, key))

    def update_card(self, grid, visible, names):
        if grid.compare.get():
            grid.legend_items.pack_forget()
            grid.key.pack(side="bottom", fill="x", before=grid.box)
        else:
            grid.key.pack_forget()
            grid.legend_items.pack(side="left")
        if not grid.show_card.get():
            grid.card.grid_remove()
            return
        grid.card.grid()
        key = self.selected()
        task = next((t for t, _ in visible if t[0] == key), None)
        grid.title.configure(text=task[1][:65] if task else "Выберите задачу")
        grid.action.configure(state="normal" if task else "disabled")
        grid.details.configure(state="normal")
        grid.details.delete("1.0", "end")
        if task:
            a, b = date(task[4]), date(task[5])
            hours = None if key in self.parents else duration(a, b)[1] * task[6] / 5
            text = self.records[key].details(a, b, hours, D.today())
            grid.details.insert("end", names[task[2]] + "\n" + text)
        grid.details.configure(state="disabled")

    def draw_execution(self, key, parent, first, last, y, unit, info, a, b):
        rec = self.records[key]
        h = self.chart.rh
        info.extend(["Текущий план указан выше", rec.details(a, b, None, D.today())])
        hint = "\n".join(info)
        group = key in self.parents
        plan_top, plan_bottom = y - h * 0.37, y - h * 0.06
        if group:
            plan_top = y - h / 2 + 2
            plan_bottom = plan_top + self.chart.bold.metrics("linespace") + 2
        for start, end, outside in segments(
            rec.baseline, rec.deadline, parent, first, last
        ):
            x1, x2 = start * unit, end * unit
            top, bottom = plan_top, plan_bottom
            item = self.gantt.create_rectangle(
                x1,
                top,
                x2,
                bottom,
                fill=tl.ORANGE if outside else tl.BASELINE,
                outline="#789ccc",
                tags=("bar", "outside" if outside else "plan"),
            )
            self.hints[item] = hint
            if outside:
                tl.hatch(self.gantt, x1, top, x2, bottom)
        left, right = max(first, rec.baseline), min(last - tl.DAY, rec.deadline)
        if group and left <= right:
            self.chart.caption(
                (left - first).days * unit,
                ((right - first).days + 1) * unit,
                (plan_top + plan_bottom) / 2,
                info[0],
                tl.NAVY,
            )
        if not rec.start:
            return
        for start, end, late in segments(
            rec.start, rec.finish or D.today(), (D.min, rec.deadline), first, last
        ):
            x1, x2 = start * unit, end * unit
            top, bottom = y + h * 0.04, y + h * 0.39
            if group:
                top = plan_bottom + 2
                bottom = y + h / 2 - 2
            color = tl.LATE if late else tl.DONE if rec.finish else tl.BLUE
            item = self.gantt.create_rectangle(
                x1,
                top,
                x2,
                bottom,
                fill=color,
                outline=tl.darker(color),
                tags=("bar", "late" if late else "actual"),
            )
            self.hints[item] = hint
            if late:
                tl.hatch(self.gantt, x1, top, x2, bottom, tl.RED)

    def redraw(self, reset=False):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        if not hasattr(self, "rows"):
            return
        es, ts = self.rows
        names = {e[0]: e[1] for e in es}
        visible, self.parents, self.warnings, bounds = tl.hierarchy(
            self.ordered, self.opened
        )
        mode = self.scale.get()
        if mode == tl.PROJECT:
            key = self.selected()
            if key is None:
                self.scale.set("Квартал")
                messagebox.showinfo("Масштаб", "Сначала выберите проект или задачу.")
                mode = self.scale.get()
            else:
                ids = [key] + [t[0] for t in descendants(key, ts)]
                first = min(bounds[k][0] for k in ids)
                end = max(bounds[k][1] for k in ids)
                if self.chart.compare.get():
                    for k in ids:
                        rec = self.records[k]
                        first = min(first, rec.baseline, rec.start or rec.baseline)
                        end = max(
                            end,
                            rec.deadline,
                            rec.finish or (D.today() if rec.start else rec.deadline),
                        )
                if first.year < 2 or end.year >= 9999 or (end - first).days > 3660:
                    self.scale.set("Год")
                    messagebox.showinfo(
                        "Масштаб", "Для такого диапазона используйте годовой масштаб."
                    )
                    mode = self.scale.get()
                else:
                    last = end + tl.DAY
        if mode != tl.PROJECT:
            first, last = tl.period(self.anchor, mode)
        grid = self.chart
        self.hints = {}
        grid.filter_button.configure(
            text=f"Фильтры ({len(self.filters)})" if self.filters else "Фильтры",
            style="Gold.TButton" if self.filters else "TButton",
        )
        if self.filters:
            keep = {
                t[0]
                for t, _ in tl.filtered(
                    self.ordered, self.filters, self.colors, self.norms
                )
            }
            visible = [row for row in visible if row[0][0] in keep]
        self.update_card(grid, visible, names)
        grid.rows = visible
        unit = grid.axes(
            first,
            last,
            len(visible),
            mode == "Месяц" or (last - first).days <= 35,
            reset,
        )
        if self.filters and not visible:
            self.gantt.create_text(
                16, 24, anchor="w", text="Нет задач по выбранным фильтрам", fill=tl.NAVY
            )
        grid.draw_names(names)
        selected = self.selected()
        by_key = {t[0]: t for t in ts}
        root = {}
        for task, _ in self.ordered:
            root[task[0]] = task[0] if task[3] is None else root[task[3]]
        for idx, (t, d) in enumerate(visible):
            y = (idx + 0.5) * grid.rh
            a, b = bounds[t[0]]
            parent = bounds.get(t[3])
            group = t[0] in self.parents
            if selected == t[0]:
                self.gantt.create_rectangle(
                    0,
                    y - grid.rh / 2 + 1,
                    grid.total_width,
                    y + grid.rh / 2,
                    fill="#dcecff",
                    outline="",
                    stipple="gray50",
                    state="disabled",
                )
            days, work = duration(a, b)
            info = [t[1]]
            if parent:
                info.append("Проект: " + by_key[root[t[0]]][1])
            info.extend(
                [
                    "Исполнитель: " + names[t[2]],
                    f"{display(a)} — {display(b)}",
                    f"{days} кал. дн. • {work} раб. дн.",
                ]
            )
            if not group:
                total = t[6] * work / 5
                info.append(f"{t[6]:g} ч/нед. • План: {total:g} ч")
                norm = self.norms.get(t[0])
                if norm:
                    info.append(
                        f"Норматив: {norm.total:g} ч • Отклонение: {total-norm.total:+g} ч"
                    )
            if parent:
                diff = deviation(a, b, *parent)
                if diff:
                    info.append(diff)
            if grid.compare.get():
                self.draw_execution(
                    t[0],
                    (
                        (self.records[t[3]].baseline, self.records[t[3]].deadline)
                        if parent
                        else None
                    ),
                    first,
                    last,
                    y,
                    unit,
                    info,
                    a,
                    b,
                )
                continue
            for start, end, outside in segments(a, b, parent, first, last):
                x1, x2 = start * unit, end * unit
                color = (
                    tl.ORANGE
                    if outside
                    else tl.GROUP if group else self.colors.get(t[0], tl.BLUE)
                )
                h = grid.rh * (0.32 if group else 0.25)
                item = self.gantt.create_rectangle(
                    x1,
                    y - h,
                    max(x2, x1 + 1),
                    y + h,
                    fill=color,
                    outline=tl.SELECT if selected == t[0] else tl.darker(color),
                    width=2 if selected == t[0] else 1,
                    tags=("bar", "outside" if outside else "plan"),
                )
                if outside:
                    tl.hatch(self.gantt, x1, y - h, max(x2, x1 + 1), y + h)
                if group and not outside:
                    grid.caption(x1, x2, y, t[1])
                self.hints[item] = "\n".join(info)
        grid.complete()
        monday = first - dt.timedelta(days=first.weekday())
        weeks = [
            monday + dt.timedelta(days=n) for n in range(0, (last - monday).days, 7)
        ]
        self.weeks = weeks
        panel = self.capacity
        col = (
            panel.axes(
                monday, weeks[-1] + dt.timedelta(days=7), len(es) + 1, reset=reset
            )
            * 7
        )
        if self.load_mode == "Графики":
            self.load.delete("all")
            width = max(panel.total_width, len(weeks) * col)
            height = max(panel.total_height, 360)
            self.load.configure(scrollregion=(0, 0, width, height))
            max_pct = 1.5
            for level in (0, .5, 1, 1.5):
                yline = 300 - level / max_pct * 230
                self.load.create_line(0, yline, width, yline, fill="#dfe7f1", dash=(3, 5))
                self.load.create_text(8, yline - 8, anchor="w", text=f"{level*100:.0f}%", fill=tl.NAVY)
            colors = ("#2865d4", "#f28718", "#159b85", "#8b5cf6", "#d93638")
            for r, (name, cap, values) in enumerate(planned_hours(es, ts, weeks)):
                points = []
                for j, hours in enumerate(values):
                    x = j * col + col / 2
                    y = 300 - min(max_pct, (hours / max(1, cap))) / max_pct * 230
                    points.extend((x, y))
                if len(points) >= 4:
                    self.load.create_line(*points, fill=colors[r % len(colors)], width=3, smooth=True, tags="load-line")
                self.load.create_text(8, 330 + r * 18, anchor="w", text=name, fill=colors[r % len(colors)], font=panel.bold)
            panel.complete()
            return
        for r, (name, cap, values) in enumerate(planned_hours(es, ts, weeks)):
            y = r * panel.rh
            panel.labels.create_text(
                12,
                y + panel.rh / 2,
                anchor="w",
                text=tl.fit(name, panel.bold, panel.left - 20),
                font=panel.bold,
                fill=tl.NAVY,
            )
            for j, hours in enumerate(values):
                pct = hours / cap * 100 if cap else 0
                color, label = load_cell(pct)
                if self.load_mode == "Heatmap":
                    if pct <= 0: color = "#eef3f8"
                    elif pct < 60: color = "#d7efe5"
                    elif pct < 90: color = "#a9d8c6"
                    elif pct <= 110: color = "#f4d28d"
                    else: color = "#e9a6a6"
                offset = 0 if panel.compact else panel.rh / 5
                x = j * col
                self.load.create_rectangle(
                    x, y, x + col, y + panel.rh, fill=color, outline="white"
                )
                self.load.create_text(
                    x + col / 2,
                    y + panel.rh / 2 - offset,
                    text=tl.fit(label, panel.small, col - 3),
                    font=panel.small,
                    fill="white" if color == "#c03939" else tl.NAVY,
                )
                if offset:
                    caption = (
                        f"{hours:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " ч"
                    )
                    self.load.create_text(
                        x + col / 2,
                        y + panel.rh / 2 + offset,
                        text=tl.fit(caption, panel.small, col - 3),
                        font=panel.small,
                        fill="white" if color == "#c03939" else tl.NAVY,
                    )
        panel.complete()

    def make_table(self, title, cols, labels, edit, delete, catalog=False):
        f = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(f, text=title)
        b = ttk.Frame(f)
        b.pack(fill="x")
        ttk.Button(
            b,
            style="Gold.TButton",
            text="+ Задача" if title == "Задачи" else "+ Добавить",
            command=lambda: edit(None),
        ).pack(side="left")
        tree = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse")
        ttk.Button(
            b,
            text="Редактировать",
            command=lambda: (
                edit(int(tree.selection()[0])) if tree.selection() else None
            ),
        ).pack(side="left", padx=5)
        ttk.Button(
            b,
            text="Удалить",
            command=lambda: (
                delete(int(tree.selection()[0])) if tree.selection() else None
            ),
        ).pack(side="left")
        if title == "Задачи":
            ttk.Button(
                b,
                text="+ Проект",
                command=lambda: self.edit_task(None, project_only=True),
            ).pack(side="left", padx=4)
            cols = cols[1:]
            tree.configure(columns=cols, show="tree headings")
            tree.heading("#0", text=labels[0])
            tree.column("#0", width=270)
            labels = labels[1:]
            tree.tag_configure("group", font=("Segoe UI", 10, "bold"))
            for event in ("<<TreeviewOpen>>", "<<TreeviewClose>>"):
                tree.bind(event, lambda e: self.after_idle(self.sync_tree))
            for state, text in [(False, "Свернуть всё"), (True, "Развернуть всё")]:
                ttk.Button(
                    b, text=text, command=lambda value=state: self.expand(value)
                ).pack(side="left", padx=4)
        tree.tag_configure("stripe", background="#f4f7fb")
        tree.tag_configure("archived", foreground="#8a96a8")
        if catalog:
            ttk.Label(b, text="Поиск").pack(side="left", padx=(16, 4))
            ttk.Entry(b, textvariable=self.search, width=22).pack(side="left")
            ttk.Button(
                b, text="Предпросмотр проекта", command=self.preview_project
            ).pack(side="right")
        if title == "Сотрудники":
            ttk.Button(b, text="Импорт", command=self.import_employees).pack(side="left", padx=(14, 4))
            ttk.Button(b, text="Экспорт", command=self.export_employees).pack(side="left")

        def double(event):
            region = tree.identify_region(event.x, event.y)
            if region == "separator":
                col = tree.identify_column(event.x)
                ui.fit_column(tree, col)
                return "break"
            row = tree.identify_row(event.y)
            if row and region in ("cell", "tree"):
                edit(int(row))
                return "break"

        tree.bind("<Double-1>", double)
        for c, l in zip(cols, labels):
            tree.heading(c, text=l, anchor="center")
            width = {
                "id": 58,
                "name": 410 if catalog else 240,
                "category": 146,
                "duration": 100,
                "note": 200,
                "hours": 145,
            }.get(c, 130)
            tree.column(
                c,
                width=width,
                stretch=False,
                minwidth=45,
                anchor="w" if c in ("name", "note") else "center",
            )
        if title == "Задачи":
            tree.column("#0", stretch=False)
        horizontal = ttk.Scrollbar(f, orient="horizontal", command=tree.xview)
        horizontal.pack(side="bottom", fill="x")
        tree.configure(xscrollcommand=horizontal.set)
        s = ttk.Scrollbar(f, command=tree.yview)
        tree.configure(yscrollcommand=s.set)
        s.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True, pady=8)
        return tree

    def dialog(
        self,
        title,
        fields,
        save,
        suggest=None,
        choices=None,
        projects=None,
        project_steps=None,
    ):
        w = tk.Toplevel(self)
        w.title(title)
        if choices:
            w.configure(bg="white")
        w.transient(self)
        w.grab_set()
        w.resizable(False, False)
        vs = {}
        widgets = {}
        for i, (key, label, value, options) in enumerate(fields):
            ttk.Label(w, text=label).grid(row=i, column=0, sticky="w", padx=12, pady=6)
            v = tk.StringVar(value=str(value))
            vs[key] = v
            if key == "template":
                project = project_steps is not None
                caption = tk.StringVar(w, value="Без шаблона") if project else v
                ttk.Label(w, textvariable=caption, wraplength=365, justify="left").grid(
                    row=i, column=1, sticky="w", padx=12, pady=6
                )
                choose = ttk.Button(w, text="Выбрать шаблон" if project else "Выбрать…")
                choose.grid(row=i, column=2, padx=(0, 12))
                continue
            if key == "color":
                tl.palette(w, v).grid(
                    row=i, column=1, columnspan=2, sticky="w", padx=12, pady=6
                )
                continue
            widget = (
                ttk.Combobox(
                    w, textvariable=v, values=options, state="readonly", width=43
                )
                if options is not None
                else ttk.Entry(w, textvariable=v, width=46)
            )
            widgets[key] = widget
            widget.grid(row=i, column=1, padx=12, pady=6)

            if key in ("start", "finish"):
                button = ttk.Button(w, text="Календарь")
                widgets[key + "_calendar"] = button
                button.configure(command=lambda b=button, var=v: popup(w, b, var))
                button.grid(row=i, column=2, padx=(0, 12))
            if key == "parent" and suggest:

                def fill(event):
                    try:
                        start = suggest(vs["project"].get(), vs["parent"].get())
                        if start is None:
                            return
                        try:
                            span = max(
                                dt.timedelta(),
                                parse(vs["finish"].get()) - parse(vs["start"].get()),
                            )
                        except ValueError:
                            span = dt.timedelta(days=4)
                        vs["start"].set(display(start))
                        if not vs["count"].get().strip():
                            vs["finish"].set(display(start + min(span, D.max - start)))
                    except OverflowError:
                        messagebox.showwarning(
                            "Дата",
                            "Укажите начало вручную. Следующая рабочая дата вне диапазона.",
                            parent=w,
                        )

                widget.bind("<<ComboboxSelected>>", fill)

        if projects:
            project = widgets["project"]
            parent = widgets["parent"]
            project.configure(state="normal")

            def update_project(*args):
                label = vs["project"].get()
                options = projects.get(label)
                project.configure(
                    values=(
                        list(projects)
                        if options
                        else [
                            k
                            for k in projects
                            if label.strip().casefold() in k.casefold()
                        ]
                    )
                )
                parent.configure(
                    values=list(options or {}),
                    state="readonly" if options and len(options) > 1 else "disabled",
                )
                vs["parent"].set(next(iter(options), "") if options else "")
                if suggest and options:
                    fill(None)

            def search_project():
                project.focus_set()
                if project.get() in projects:
                    project.selection_range(0, "end")
                elif project["values"]:
                    project.event_generate("<Down>")
                else:
                    messagebox.showinfo("Поиск", "Проекты не найдены.", parent=w)

            ttk.Button(w, text="Поиск", command=search_project).grid(
                row=project.grid_info()["row"], column=2, padx=(0, 12)
            )
            project.bind("<FocusIn>", lambda e: project.selection_range(0, "end"))
            vs["project"].trace_add("write", update_project)
            if len(projects[vs["project"].get()]) == 1:
                parent.configure(state="disabled")

        if "count" in vs:
            summary = ttk.Label(w, justify="left")
            summary.grid(row=len(fields), column=0, columnspan=3, pady=6)

            def update_summary(*args):
                try:
                    hours = number(vs["hours"].get())
                    if not 0 <= hours <= 1000:
                        raise ValueError()
                    if "start" not in vs:
                        work = tpl.workdays(vs["count"].get(), vs["unit"].get())
                        text = f"Рабочих дней: {work}    Всего: {work*hours/5:.2f} ч"
                    else:
                        a = parse(vs["start"].get())
                        days, work = duration(a, parse(vs["finish"].get()))
                        if vs["count"].get().strip() and work != tpl.workdays(
                            vs["count"].get(), vs["unit"].get()
                        ):
                            raise ValueError()
                        text = f"План: {days} кал. дн.    {work} раб. дн.    {hours:g} ч/нед.    Всего: {work*hours/5:.2f} ч"
                        item = choices[vs["template"].get()]
                        if project_steps:
                            text = f"Этапов: {len(project_steps)}    {work} раб. дн.    Всего: {sum(t.total for t in project_steps):g} ч"
                        if item:
                            text += f"\nНорматив: {item.days} раб. дн.    {item.hours:g} ч/нед.    Всего: {item.total:.2f} ч"
                            text += f"\nОтклонение: {work-item.days:+} раб. дн. ({100*(work-item.days)/item.days:+.1f}%)    {hours-item.hours:+g} ч/нед.    {work*hours/5-item.total:+.2f} ч"
                    summary.configure(text=re.sub(r"(?<=\d)\.(?=\d)", ",", text))
                except ValueError:
                    summary.configure(text="Проверьте срок и часы")

            for key in ("count", "unit", "hours", "start", "finish", "template"):
                if key in vs:
                    vs[key].trace_add("write", update_summary)
            update_summary()

        if choices:
            calculating = False

            def apply_duration(*args):
                nonlocal calculating
                if not vs["count"].get().strip():
                    return
                try:
                    days = tpl.workdays(vs["count"].get(), vs["unit"].get())
                    end = tpl.finish(parse(vs["start"].get()), days)
                except ValueError:
                    return
                calculating = True
                try:
                    vs["finish"].set(display(end))
                finally:
                    calculating = False

            def from_template(label):
                vs["template"].set(label)
                item = choices[vs["template"].get()]
                if item:
                    vs["color"].set(item.color)
                    vs["name"].set(item.name)
                    vs["hours"].set(str(item.hours).replace(".", ","))
                    vs["unit"].set(item.unit)
                    vs["count"].set(str(item.count))

            if project_steps is None:
                choose.configure(
                    command=lambda: task_picker.pick(
                        w, choices, vs["template"].get(), from_template
                    )
                )
            else:
                manual = {}

                def recalculate(*args):
                    if project_steps:
                        try:
                            end = tpl.schedule(parse(vs["start"].get()), project_steps)[
                                -1
                            ][2]
                            vs["finish"].set(display(end))
                        except ValueError:
                            vs["finish"].set("")

                def set_steps(items):
                    if items and not project_steps:
                        manual.update(
                            {k: vs[k].get() for k in ("finish", "hours", "count")}
                        )
                    project_steps[:] = items
                    caption.set(
                        f"Базовый проект · этапов {len(items)}"
                        if items
                        else "Без шаблона"
                    )
                    for k in ("count", "unit", "hours", "finish", "finish_calendar"):
                        widgets[k].state(["disabled" if items else "!disabled"])
                    if items:
                        vs["count"].set("")
                        vs["hours"].set("0")
                        recalculate()
                    else:
                        for k, value in manual.items():
                            vs[k].set(value)
                        manual.clear()

                def choose_project():
                    items = {k: t for k, t in choices.items() if t}
                    if not items:
                        messagebox.showinfo(
                            "Шаблон проекта", "Добавьте задачи в справочник.", parent=w
                        )
                        return
                    try:
                        start = parse(vs["start"].get())
                    except ValueError as exc:
                        messagebox.showerror("Начало проекта", str(exc), parent=w)
                        return
                    task_picker.pick(
                        w,
                        items,
                        project_steps or list(items.values()),
                        set_steps,
                        start=start,
                    )

                choose.configure(command=choose_project)
                vs["start"].trace_add("write", recalculate)

            for key in ("count", "unit", "start"):
                vs[key].trace_add("write", apply_duration)

            def manual_end(*args):
                if not calculating:
                    vs["count"].set("")

            vs["finish"].trace_add("write", manual_end)

        def go():
            if self.apply_change(lambda: save({k: v.get() for k, v in vs.items()}), w):
                w.destroy()
                self.refresh()

        ttk.Button(w, text="Сохранить", command=go).grid(
            row=len(fields) + 1, column=1, sticky="e", padx=12, pady=12
        )

        ttk.Button(w, text="Отмена", command=w.destroy).grid(
            row=len(fields) + 1, column=0, pady=12
        )
        w.bind("<Escape>", lambda event: w.destroy())

    def apply_change(self, action, parent):
        try:
            return action() is not False
        except Conflict as exc:
            messagebox.showwarning("Конфликт изменений", str(exc), parent=parent)
            return True
        except ValueError as exc:
            messagebox.showerror("Ошибка", str(exc), parent=parent)
        except sqlite3.Error:
            messagebox.showerror(
                "Ошибка записи",
                "Изменения не сохранены. Проверьте доступ к базе и повторите операцию.",
                parent=parent,
            )
        return False

    def filter_catalog(self, *args):
        self.catalog_view.draw()

    def edit_template(self, i, preset=None):
        expected = self.catalog
        old = next(
            (t for t in expected if t.id == i),
            preset or tpl.Template(0, "", "", 1, tpl.WEEKS, 40, ""),
        )

        def save(v):
            name = v["name"].strip()
            category = v["category"].strip()
            hours = number(v["hours"])
            tpl.workdays(v["count"], v["unit"])
            if not name or not 0 <= hours <= 1000:
                raise ValueError("Укажите название и часы от 0 до 1000.")
            if any(
                t.id != i
                and t.category.casefold() == category.casefold()
                and t.name.casefold() == name.casefold()
                for t in expected
            ):
                raise ValueError("В этой категории уже есть такая задача.")
            values = (
                name,
                category,
                int(v["count"]),
                v["unit"],
                hours,
                v["note"].strip(),
                tl.valid_color(v["color"]),
            )
            with write(self.db, self.rows):
                if tpl.catalog(self.db) != expected:
                    raise Conflict("Справочник изменился. Повторите операцию.")
                if i:
                    self.db.execute(
                        "UPDATE task_templates SET name=?,category=?,amount=?,unit=?,hours=?,note=?,color=? WHERE id=?",
                        (*values, i),
                    )
                else:
                    self.db.execute(
                        "INSERT INTO task_templates(name,category,amount,unit,hours,note,color) VALUES(?,?,?,?,?,?,?)",
                        values,
                    )

        self.dialog(
            "Типовая задача",
            [
                ("name", "Название", old.name, None),
                ("category", "Категория", old.category, None),
                ("count", "Продолжительность", old.count, None),
                ("unit", "Единица срока", old.unit, [tpl.DAYS, tpl.WEEKS]),
                ("hours", "Часов за полную неделю", old.hours, None),
                ("note", "Примечание", old.note, None),
                ("color", "Цвет задачи", old.color, None),
            ],
            save,
        )

    def delete_template(self, i):
        def remove():
            with write(self.db, self.rows):
                if tpl.catalog(self.db) != self.catalog:
                    raise Conflict("Справочник изменился. Повторите операцию.")
                self.db.execute("DELETE FROM task_templates WHERE id=?", (i,))

        if messagebox.askyesno(
            "Справочник",
            "Удалить типовую задачу? Назначенные работы и их нормативы сохранятся.",
        ) and self.apply_change(remove, self):
            self.refresh()

    def preview_project(self):
        if not self.catalog:
            messagebox.showinfo("Проект", "Сначала добавьте типовые задачи.")
            return
        w = tk.Toplevel(self)
        w.title("Предпросмотр проекта • без сохранения")
        w.transient(self)
        w.grab_set()
        bar = ttk.Frame(w, padding=10)
        bar.pack(fill="x")
        ttk.Label(bar, text="Начало").pack(side="left")
        start = tk.StringVar(value=display(D.today()))
        ttk.Entry(bar, width=12, textvariable=start).pack(side="left", padx=6)
        cal = ttk.Button(bar, text="Календарь", command=lambda: popup(w, cal, start))
        cal.pack(side="left")
        items = {t.label: t for t in self.catalog}
        choice = tk.StringVar(w, value=next(iter(items)))
        ttk.Label(bar, textvariable=choice, wraplength=280).pack(side="left", padx=6)
        ttk.Button(
            bar,
            text="Выбрать…",
            command=lambda: task_picker.pick(w, items, choice.get(), choice.set),
        ).pack(side="left")
        steps = []
        tree = ttk.Treeview(
            w, columns=("name", "start", "end", "hours"), show="headings", height=10
        )
        for key, label in zip(tree["columns"], ["Этап", "Начало", "Окончание", "Часы"]):
            tree.heading(key, text=label)
        tree.pack(fill="both", expand=True, padx=10)
        summary = ttk.Label(w, padding=10)
        summary.pack(side="left")

        def draw(*args):
            tree.delete(*tree.get_children())
            try:
                for idx, (step, a, b) in enumerate(
                    tpl.schedule(parse(start.get()), steps)
                ):
                    tree.insert(
                        "",
                        "end",
                        iid=str(idx),
                        values=(step.name, display(a), display(b), f"{step.total:g}"),
                    )
                summary.configure(
                    text=f"Этапов: {len(steps)}    Рабочих дней: {sum(t.days for t in steps)}    Часов: {sum(t.total for t in steps):g}"
                )
            except ValueError as exc:
                summary.configure(text=str(exc))

        def add():
            steps.append(items[choice.get()])
            draw()
            if not tree.get_children():
                steps.pop()
            else:
                tree.yview_moveto(1)

        def remove():
            if tree.selection():
                steps.pop(int(tree.selection()[0]))
                draw()

        ttk.Button(bar, text="Добавить этап", command=add).pack(side="left")
        ttk.Button(w, text="Закрыть", command=w.destroy).pack(side="right", padx=10)
        ttk.Button(w, text="Убрать выбранный этап", command=remove).pack(side="right")
        start.trace_add("write", draw)
        draw()

    def edit_employee(self, i):
        expected = self.rows
        old = next((e for e in expected[0] if e[0] == i), (None, "", 40))
        profile = self.db.execute("SELECT role,team,color,note,archived FROM employee_profiles WHERE employee=?", (i,)).fetchone() or ("", "", "#3072dc", "", 0)

        def save(v):
            n = v["name"].strip()
            c = number(v["capacity"])
            if not n or not 0 < c <= 168:
                raise ValueError("Укажите имя и фонд больше 0 и не более 168 часов.")
            with write(self.db, expected):
                if i:
                    self.db.execute(
                        "UPDATE employees SET name=?,capacity=? WHERE id=?", (n, c, i)
                    )
                    employee_id = i
                else:
                    cur = self.db.execute(
                        "INSERT INTO employees(name,capacity) VALUES (?,?)", (n, c)
                    )
                    employee_id = cur.lastrowid
                self.db.execute(
                    "INSERT INTO employee_profiles(employee,role,team,color,note,archived) VALUES (?,?,?,?,?,?) ON CONFLICT(employee) DO UPDATE SET role=excluded.role,team=excluded.team,color=excluded.color,note=excluded.note,archived=excluded.archived",
                    (employee_id, v["role"].strip(), v["team"].strip(), v["color"], v["note"].strip(), int(v["archived"] == "Архив")),
                )

        self.dialog(
            "Сотрудник",
            [
                ("name", "ФИО", old[1], None),
                ("capacity", "Часов в неделю", old[2], None),
                ("role", "Должность / роль", profile[0], None),
                ("team", "Отдел / команда", profile[1], None),
                ("color", "Цвет", profile[2], None),
                ("note", "Комментарий", profile[3], None),
                ("archived", "Статус", "Архив" if profile[4] else "Активен", ("Активен", "Архив")),
            ],
            save,
        )

    def delete_employee(self, i):
        expected = self.rows
        current = self.db.execute("SELECT archived FROM employee_profiles WHERE employee=?", (i,)).fetchone()
        archived = bool(current and current[0])

        def remove():
            with write(self.db, expected):
                self.db.execute("INSERT INTO employee_profiles(employee,archived) VALUES (?,?) ON CONFLICT(employee) DO UPDATE SET archived=excluded.archived", (i, 0 if archived else 1))

        action = "разархивировать" if archived else "архивировать"
        if messagebox.askyesno("Сотрудник", f"{action.capitalize()} сотрудника?") and self.apply_change(
            remove, self
        ):
            self.refresh()

    def export_employees(self):
        target = filedialog.asksaveasfilename(parent=self, title="Экспорт сотрудников", defaultextension=".csv", filetypes=(("CSV", "*.csv"), ("Все файлы", "*.*")))
        if not target:
            return
        rows = self.db.execute("SELECT e.name,e.capacity,p.role,p.team,p.color,p.note,p.archived FROM employees e LEFT JOIN employee_profiles p ON p.employee=e.id ORDER BY e.name,e.id")
        with open(target, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream, delimiter=";")
            writer.writerow(("ФИО", "Часов в неделю", "Должность", "Отдел", "Цвет", "Комментарий", "Архив"))
            writer.writerows((name, cap, role or "", team or "", color or "#3072dc", note or "", archived or 0) for name, cap, role, team, color, note, archived in rows)

    def import_employees(self):
        source = filedialog.askopenfilename(parent=self, title="Импорт сотрудников", filetypes=(("CSV", "*.csv"), ("Все файлы", "*.*")))
        if not source:
            return
        with open(source, newline="", encoding="utf-8-sig") as stream:
            records = list(csv.DictReader(stream, delimiter=";"))
        expected = self.rows
        with write(self.db, expected):
            for row in records:
                name = (row.get("ФИО") or "").strip()
                if not name:
                    continue
                cap = number(row.get("Часов в неделю") or "40")
                found = self.db.execute("SELECT id FROM employees WHERE name=?", (name,)).fetchone()
                if found:
                    employee_id = found[0]
                    self.db.execute("UPDATE employees SET capacity=? WHERE id=?", (cap, employee_id))
                else:
                    employee_id = self.db.execute("INSERT INTO employees(name,capacity) VALUES (?,?)", (name, cap)).lastrowid
                self.db.execute("INSERT INTO employee_profiles(employee,role,team,color,note,archived) VALUES (?,?,?,?,?,?) ON CONFLICT(employee) DO UPDATE SET role=excluded.role,team=excluded.team,color=excluded.color,note=excluded.note,archived=excluded.archived", (employee_id, row.get("Должность", ""), row.get("Отдел", ""), row.get("Цвет", "#3072dc"), row.get("Комментарий", ""), int(row.get("Архив", "0") in ("1", "да", "Да", "true", "True"))))
        self.refresh()

    def task_menu(self, event):
        if event.widget == self.tt:
            row = self.tt.identify_row(event.y)
            if not row:
                return
            key = int(row)
        else:
            pos = int(event.widget.canvasy(event.y) // self.chart.rh)
            if not 0 <= pos < len(self.chart.rows):
                return
            key = self.chart.rows[pos][0][0]
        self.tt.selection_set(str(key))
        self.tt.focus(str(key))
        self.redraw()
        task = next(t for t in self.rows[1] if t[0] == key)

        def save_template():
            days = duration(date(task[4]), date(task[5]))[1]
            self.edit_template(
                None,
                tpl.Template(
                    0,
                    task[1],
                    "",
                    max(1, days),
                    tpl.DAYS,
                    task[6],
                    "",
                    self.colors.get(key, tl.BLUE),
                ),
            )

        menu = tk.Menu(self, tearoff=False)
        menu.add_command(
            label="Добавить подзадачу",
            command=lambda: self.edit_task(None, parent_id=key),
        )
        menu.add_command(
            label="Добавить задачу рядом",
            command=lambda: self.edit_task(None, parent_id=task[3]),
        )
        menu.add_separator()
        menu.add_command(label="Изменить", command=lambda: self.edit_task(key))
        menu.add_command(
            label="Дублировать задачу без подзадач",
            command=lambda: self.edit_task(None, duplicate=key),
        )
        menu.add_command(label="Внести факт", command=lambda: execution.edit(self, key))
        menu.add_command(label="Сохранить как типовую задачу", command=save_template)
        menu.add_separator()
        menu.add_command(label="Удалить", command=lambda: self.delete_task(key))
        menu.bind("<Unmap>", lambda e: self.after_idle(menu.destroy))
        menu.tk_popup(event.x_root, event.y_root)

    def edit_task(self, i, *, parent_id=None, project_only=False, duplicate=None):
        expected = self.rows
        es, ts = expected
        if not es:
            messagebox.showinfo("Задачи", "Сначала добавьте сотрудника.")
            return
        try:
            source = duplicate if duplicate is not None else i
            catalog = tpl.catalog(self.db)
            saved = tpl.norm(self.db, source)
            original_color = tpl.task_color(self.db, source)
        except sqlite3.Error:
            messagebox.showerror("Справочник", "Не удалось загрузить нормативы.")
            return
        steps = []
        choices = {tpl.MANUAL: None}
        if saved:
            choices[tpl.SAVED + " — " + saved.name] = saved
        choices.update({t.label: t for t in catalog})
        initial = tpl.SAVED + " — " + saved.name if saved else tpl.MANUAL
        year = int(self.year.get())
        today = (
            D.today()
            if D.today().isocalendar().year == year
            else D.fromisocalendar(year, 1, 1)
        )
        if parent_id is not None:
            try:
                today = suggested_start(parent_id, ts)
            except OverflowError:
                messagebox.showwarning(
                    "Дата",
                    "Укажите начало вручную. Следующая рабочая дата вне диапазона.",
                )
        old = next(
            (t for t in ts if t[0] == source),
            (
                None,
                "",
                es[0][0],
                parent_id,
                str(today),
                str(today + min(D.max - today, dt.timedelta(days=4))),
                20,
            ),
        )
        if duplicate is not None:
            old = (None, old[1] + " (копия)", *old[2:])
        em = {f"{e[0]} — {e[1]}": e[0] for e in es}
        projects = project_options(ts, i)
        project, parent_label = next(
            (root, label)
            for root, parents in projects.items()
            for label, key in parents.items()
            if key == old[3]
        )
        location = (
            []
            if project_only
            else [
                ("project", "Проект (поиск)", project, list(projects)),
                (
                    "parent",
                    "Родительская задача",
                    parent_label,
                    list(projects[project]),
                ),
            ]
        )

        def suggest(root, label):
            key = projects[root][label]
            return suggested_start(key, ts) if key is not None else None

        def save(v):
            n = v["name"].strip()
            a, b = parse(v["start"]), parse(v["finish"])
            h = number(v["hours"])
            e = em[v["employee"]]
            try:
                p = None if project_only else projects[v["project"]][v["parent"]]
            except KeyError:
                raise ValueError(
                    "Выберите проект и родительскую задачу из списка."
                ) from None
            if not n or b < a or not 0 <= h <= 1000:
                raise ValueError(
                    "Укажите название, окончание не раньше начала и часы от 0 до 1000."
                )
            plan = tpl.schedule(a, steps)
            if plan and b != plan[-1][2]:
                raise ValueError("Проверьте даты проекта.")
            item = choices[v["template"]]
            if (
                v["count"].strip()
                and tpl.finish(a, tpl.workdays(v["count"], v["unit"])) != b
            ):
                raise ValueError("Проверьте продолжительность и дату окончания.")
            updates = []
            if i:
                warning = parent_warning(old, ts) if p != old[3] else ""
                if warning and not messagebox.askyesno(
                    "Изменение загрузки", warning + " Продолжить?"
                ):
                    return False
                delta = a - date(old[4])
                children = descendants(i, ts)
                if (
                    delta.days
                    and children
                    and messagebox.askyesno(
                        "Перенос", "Сдвинуть все подзадачи на столько же дней?"
                    )
                ):
                    updates = shifted(children, delta)
            warnings = []
            if p is not None:
                parent = next(t for t in ts if t[0] == p)
                diff = deviation(a, b, date(parent[4]), date(parent[5]))
                if diff:
                    warnings.append(f"«{n}» относительно «{parent[1]}»\n{diff}")
            if i:
                moved = {key: (date(start), date(end)) for start, end, key in updates}
                for child in ts:
                    if child[3] == i:
                        start, end = moved.get(
                            child[0], (date(child[4]), date(child[5]))
                        )
                        diff = deviation(start, end, a, b)
                        if diff:
                            warnings.append(f"«{child[1]}» относительно «{n}»\n{diff}")
            if warnings:
                text = "\n\n".join(warnings[:4])
                if len(warnings) > 4:
                    text += f"\nЕщё отклонений: {len(warnings)-4}"
                if not messagebox.askyesno(
                    "Выход за сроки родителя", text + "\n\nСохранить с отклонением?"
                ):
                    return False
            values = (n, e, p, str(a), str(b), h)
            with write(self.db, expected):
                if (
                    tpl.task_color(self.db, source) != original_color
                    or tpl.norm(self.db, source) != saved
                    or (item and item != saved and item not in tpl.catalog(self.db))
                ):
                    raise Conflict("Норматив изменился. Откройте задачу повторно.")
                if steps and catalog != tpl.catalog(self.db):
                    raise Conflict("Справочник изменился. Откройте проект заново.")
                key = i
                if i:
                    self.db.executemany(
                        "UPDATE tasks SET start=?,finish=? WHERE id=?", updates
                    )
                    self.db.execute(
                        "UPDATE tasks SET name=?,employee=?,parent=?,start=?,finish=?,hours=? WHERE id=?",
                        values + (i,),
                    )
                else:
                    key = self.db.execute(
                        "INSERT INTO tasks(name,employee,parent,start,finish,hours) VALUES (?,?,?,?,?,?)",
                        values,
                    ).lastrowid
                tpl.set_color(self.db, key, tl.valid_color(v["color"]))
                if item != saved or duplicate is not None:
                    tpl.assign(self.db, key, item)
                for step, start, end in plan:
                    child = self.db.execute(
                        "INSERT INTO tasks(name,employee,parent,start,finish,hours) VALUES (?,?,?,?,?,?)",
                        (step.name, e, key, str(start), str(end), step.hours),
                    ).lastrowid
                    tpl.assign(self.db, child, step)
                    tpl.set_color(self.db, child, step.color)
            if steps:
                self.opened.add(key)
            if p is not None and (i is None or old[3] != p):
                parents = {t[0]: t[3] for t in ts}
                while p is not None:
                    self.opened.add(p)
                    p = parents[p]

        self.dialog(
            "Новый проект" if project_only else "Задача",
            [
                (
                    "template",
                    "Шаблон проекта" if project_only else "Типовая задача",
                    initial,
                    list(choices),
                ),
                ("name", "Название", old[1], None),
                (
                    "employee",
                    "Исполнитель",
                    next(k for k, v in em.items() if v == old[2]),
                    list(em),
                ),
                *location,
                ("start", "Начало (ДД.ММ.ГГГГ)", display(date(old[4])), None),
                ("count", "Срок (пусто — по датам)", "", None),
                ("unit", "Единица срока", tpl.DAYS, [tpl.DAYS, tpl.WEEKS]),
                ("finish", "Окончание (ДД.ММ.ГГГГ)", display(date(old[5])), None),
                ("hours", "Часов за полную неделю", old[6], None),
                ("color", "Цвет задачи", original_color, None),
            ],
            save,
            choices=choices,
            project_steps=steps if project_only else None,
            projects=None if project_only else projects,
            suggest=None if i or project_only or duplicate is not None else suggest,
        )

    def delete_task(self, i):
        expected = self.rows
        old = next(t for t in expected[1] if t[0] == i)
        warning = parent_warning(old, expected[1])

        def remove():
            with write(self.db, expected):
                self.db.execute("DELETE FROM tasks WHERE id=?", (i,))

        if messagebox.askyesno(
            "Удаление", "Удалить задачу и все её подзадачи?\n" + warning
        ) and self.apply_change(remove, self):
            self.refresh()

    def bar_hint(self, event):
        current = self.gantt.find_withtag("current")
        if current and current[0] in self.hints:
            self.show_hint(event, self.hints[current[0]])

    def show_hint(self, event, text):
        c = self.gantt
        c.delete("hint")
        x = c.canvasx(max(0, min(event.x, c.winfo_width() - 350)))
        y = c.canvasy(event.y + 16)
        label = c.create_text(
            x + 6,
            y + 5,
            text=text,
            width=320,
            anchor="nw",
            tags="hint",
            fill="#582c07",
            state="disabled",
        )
        _, _, right, bottom = c.bbox(label)
        bg = c.create_rectangle(
            x,
            y,
            right + 6,
            bottom + 5,
            fill="#fff6de",
            outline="#d78a37",
            tags="hint",
            state="disabled",
        )
        c.tag_lower(bg, label)
        if bottom + 5 > c.canvasy(c.winfo_height()):
            c.move("hint", 0, max(c.canvasy(0) - y, c.canvasy(event.y) - bottom - 18))

    def refresh(self):
        try:
            with self.db:
                self.db.execute("BEGIN")
                es, ts = snapshot(self.db)
                self.records = execution.read(self.db)
                self.catalog = tpl.catalog(self.db)
                self.colors = {
                    k: tl.valid_color(color)
                    for k, color in self.db.execute(
                        "SELECT task,color FROM task_colors"
                    )
                }
                self.norms = {
                    row[0]: tpl.Template(*row[1:])
                    for row in self.db.execute("SELECT * FROM task_norms")
                }
            ordered = ordered_tasks(ts)
            names = {e[0]: e[1] for e in es}
            for t in ts:
                if t[2] not in names or date(t[4]) > date(t[5]):
                    raise ValueError(f"Проверьте исполнителя и даты задачи №{t[0]}.")
        except (sqlite3.Error, ValueError) as exc:
            messagebox.showerror(
                "Ошибка чтения",
                (
                    str(exc)
                    if isinstance(exc, ValueError)
                    else "Не удалось прочитать базу данных. Проверьте доступ к файлу."
                ),
                parent=self,
            )
            if not hasattr(self, "rows"):
                self.destroy()
            return
        self.rows = es, ts
        profiles = {row[0]: row[1:] for row in self.db.execute("SELECT employee,role,team,color,note,archived FROM employee_profiles")}
        self.filter_catalog()
        tn = {t[0]: t[1] for t in ts}
        parents = {t[3] for t in ts}
        self.ordered = ordered
        self.opened.intersection_update(parents)
        selected = self.selected()
        for tree in (self.et, self.tt):
            tree.delete(*tree.get_children())
        for idx, e in enumerate(es):
            role, team, color, note, archived = profiles.get(e[0], ("", "", "#3072dc", "", 0))
            self.et.insert(
                "",
                "end",
                iid=str(e[0]),
                values=e[1:] + (role, team, note, "Архив" if archived else "Активен"),
                tags=("stripe", "archived") if archived and idx % 2 else ("archived",) if archived else ("stripe",) if idx % 2 else (),
            )
        for idx, (t, d) in enumerate(ordered):
            tags = ["stripe"] if idx % 2 else []
            if t[0] in parents:
                tags.append("group")
            self.tt.insert(
                str(t[3]) if t[3] is not None else "",
                "end",
                iid=str(t[0]),
                text=t[1],
                open=t[0] in self.opened,
                tags=tags,
                values=(
                    names[t[2]],
                    tn.get(t[3], ""),
                    display(date(t[4])),
                    display(date(t[5])),
                    t[6],
                ),
            )
        if selected in tn:
            self.tt.selection_set(str(selected))
        self.status.configure(
            text=f"Проектов: {sum(t[3] is None and t[0] in parents for t in ts)}       Задач: {len(ts)}       Сотрудников: {len(es)}"
        )
        self.redraw()


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--shutdown", action="store_true")
    parser.add_argument("--updated", action="store_true")
    parser.add_argument("--native", action="store_true", help="запустить основной Tkinter-интерфейс")
    parser.add_argument("--mockup", action="store_true", help="запустить HTML-интерфейс")
    args = parser.parse_args()
    if args.shutdown:
        settings.shutdown(ROOT)
        return
    ticket = os.environ.pop("WP_READY", "") if args.updated else ""
    if args.updated and not re.fullmatch(r"[a-f0-9]{32}", ticket):
        raise SystemExit(1)
    if not args.native:
        try:
            from web_frontend import start
            with settings.running(ROOT, bool(ticket)):
                (ROOT / "shutdown.request").unlink(missing_ok=True)
                db_path = ROOT / "planner.sqlite3"
                ready = ROOT / ("ready-" + ticket) if ticket else None
                start(db_path, ready, VERSION)
            return
        except (ImportError, OSError):
            if not args.mockup:
                raise
    try:
        with settings.running(ROOT, bool(ticket)):
            (ROOT / "shutdown.request").unlink(missing_ok=True)
            import catalog_io
            notice=catalog_io.initialize(ROOT / "planner.sqlite3",settings.HOME)
            with closing(connect(ROOT / "planner.sqlite3")) as db:
                app = App(db, settings.LOCAL / "interface.json")
                if notice: messagebox.showwarning("Справочники", notice, parent=app)
                settings.watch(app, ROOT)
                if ticket:
                    app.withdraw()

                    def ready():
                        marker = ROOT / ("ready-" + ticket)
                        temporary = marker.with_suffix(".tmp")
                        temporary.write_text(VERSION)
                        temporary.replace(marker)

                        def accept(attempts=300):
                            if not marker.exists():
                                app.deiconify()
                            elif attempts:
                                app.after(100, accept, attempts - 1)
                            else:
                                app.destroy()

                        accept()

                    app.after(600, ready)
                app.mainloop()
    except BlockingIOError:
        if args.updated:
            raise SystemExit(1)
        messagebox.showinfo("Workload Planner", "Программа уже запущена.")
    except (OSError, sqlite3.Error):
        if args.updated:
            raise SystemExit(1)
        messagebox.showerror(
            "Ошибка открытия базы", f"Проверьте доступ к базе данных в папке {ROOT}."
        )


if __name__ == "__main__":
    main()
