from date_picker import display, parse, popup
import tkinter as tk
from tkinter import ttk, messagebox
from contextlib import contextmanager, closing
from collections import defaultdict
import sqlite3, os, datetime as dt
from pathlib import Path

D = dt.date
ROOT = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "WorkloadPlanner"


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=2)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(
            """CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY,name TEXT NOT NULL,capacity REAL NOT NULL CHECK(capacity>0)); CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,name TEXT NOT NULL,employee INTEGER NOT NULL REFERENCES employees(id),parent INTEGER REFERENCES tasks(id) ON DELETE CASCADE,start TEXT NOT NULL,finish TEXT NOT NULL,hours REAL NOT NULL CHECK(hours>=0));"""
        )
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


class App(tk.Tk):
    def __init__(self, db):
        self.db = db
        super().__init__()
        self.title("Workload Planner 1.1 Alpha 2")
        self.geometry("1250x760")
        self.minsize(850, 500)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=27)
        style.configure("TButton", padding=6)
        bar = ttk.Frame(self, padding=10)
        bar.pack(fill="x")
        ttk.Label(bar, text="WORKLOAD PLANNER", font=("Segoe UI", 18, "bold")).pack(
            side="left"
        )
        self.year = tk.StringVar(value=str(D.today().isocalendar().year))
        ttk.Label(bar, text="ISO-год").pack(side="left", padx=(25, 5))
        y = ttk.Combobox(
            bar,
            textvariable=self.year,
            values=list(range(2000, 2101)),
            width=7,
            state="readonly",
        )
        y.pack(side="left")
        y.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(bar, text="Обновить", command=self.refresh).pack(side="right")
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=5)
        self.et = self.make_table(
            "Сотрудники",
            ("name", "capacity"),
            ("Сотрудник", "Часов / неделю"),
            self.edit_employee,
            self.delete_employee,
        )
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
        for title, attr in [("Диаграмма Ганта", "gantt"), ("Загрузка", "load")]:
            f = ttk.Frame(self.tabs)
            self.tabs.add(f, text=title)
            c = tk.Canvas(f, bg="white", highlightthickness=0)
            sx = ttk.Scrollbar(f, orient="horizontal", command=c.xview)
            sy = ttk.Scrollbar(f, orient="vertical", command=c.yview)
            c.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
            sx.pack(side="bottom", fill="x")
            sy.pack(side="right", fill="y")
            c.pack(fill="both", expand=True)
            setattr(self, attr, c)
        self.status = ttk.Label(self, text=str(ROOT / "planner.sqlite3"), padding=6)
        self.status.pack(fill="x")
        self.refresh()

    def make_table(self, title, cols, labels, edit, delete):
        f = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(f, text=title)
        b = ttk.Frame(f)
        b.pack(fill="x")
        ttk.Button(b, text="Добавить", command=lambda: edit(None)).pack(side="left")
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
        tree.bind(
            "<Double-1>",
            lambda e: edit(int(tree.selection()[0])) if tree.selection() else None,
        )
        for c, l in zip(cols, labels):
            tree.heading(c, text=l)
            tree.column(c, width=230 if c == "name" else 130)
        s = ttk.Scrollbar(f, command=tree.yview)
        tree.configure(yscrollcommand=s.set)
        s.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True, pady=8)
        return tree

    def dialog(self, title, fields, save, suggest=None):
        w = tk.Toplevel(self)
        w.title(title)
        w.transient(self)
        w.grab_set()
        w.resizable(False, False)
        vs = {}
        for i, (key, label, value, options) in enumerate(fields):
            ttk.Label(w, text=label).grid(row=i, column=0, sticky="w", padx=12, pady=6)
            v = tk.StringVar(value=str(value))
            vs[key] = v
            widget = (
                ttk.Combobox(
                    w, textvariable=v, values=options, state="readonly", width=43
                )
                if options is not None
                else ttk.Entry(w, textvariable=v, width=46)
            )
            widget.grid(row=i, column=1, padx=12, pady=6)

            if key in ("start", "finish"):
                button = ttk.Button(w, text="Календарь")
                button.configure(command=lambda b=button, var=v: popup(w, b, var))
                button.grid(row=i, column=2, padx=(0, 12))
            if key == "parent" and suggest:

                def fill(event):
                    try:
                        start = suggest(vs["parent"].get())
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
                        vs["finish"].set(display(start + min(span, D.max - start)))
                    except OverflowError:
                        messagebox.showwarning(
                            "Дата",
                            "Укажите начало вручную. Следующая рабочая дата вне диапазона.",
                            parent=w,
                        )

                widget.bind("<<ComboboxSelected>>", fill)

        if "start" in vs:
            summary = ttk.Label(w)
            summary.grid(row=len(fields), column=0, columnspan=3, pady=6)

            def update_summary(*args):
                try:
                    days, work = duration(
                        parse(vs["start"].get()), parse(vs["finish"].get())
                    )
                    hours = number(vs["hours"].get())
                    if not 0 <= hours <= 1000:
                        raise ValueError()
                    text = f"Календарных дней: {days}    Рабочих: {work}    По ставке задачи: {work*hours/5:.2f} ч".replace(
                        ".", ","
                    )
                except ValueError:
                    text = "Проверьте даты и часы"
                summary.configure(text=text)

            for key in ("start", "finish", "hours"):
                vs[key].trace_add("write", update_summary)
            update_summary()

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

    def edit_employee(self, i):
        expected = self.rows
        old = next((e for e in expected[0] if e[0] == i), (None, "", 40))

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
                else:
                    self.db.execute(
                        "INSERT INTO employees(name,capacity) VALUES (?,?)", (n, c)
                    )

        self.dialog(
            "Сотрудник",
            [
                ("name", "ФИО", old[1], None),
                ("capacity", "Часов в неделю", old[2], None),
            ],
            save,
        )

    def delete_employee(self, i):
        expected = self.rows
        if any(t[2] == i for t in expected[1]):
            messagebox.showwarning(
                "Удаление", "Сначала переназначьте или удалите задачи сотрудника."
            )
            return

        def remove():
            with write(self.db, expected):
                self.db.execute("DELETE FROM employees WHERE id=?", (i,))

        if messagebox.askyesno("Удаление", "Удалить сотрудника?") and self.apply_change(
            remove, self
        ):
            self.refresh()

    def edit_task(self, i):
        expected = self.rows
        es, ts = expected
        if not es:
            messagebox.showinfo("Задачи", "Сначала добавьте сотрудника.")
            return
        year = int(self.year.get())
        today = (
            D.today()
            if D.today().isocalendar().year == year
            else D.fromisocalendar(year, 1, 1)
        )
        old = next(
            (t for t in ts if t[0] == i),
            (
                None,
                "",
                es[0][0],
                None,
                str(today),
                str(today + dt.timedelta(days=4)),
                20,
            ),
        )
        em = {f"{e[0]} — {e[1]}": e[0] for e in es}
        excluded = {i} | {t[0] for t in descendants(i, ts)} if i else set()
        ps = {
            "Нет": None,
            **{f"{t[0]} — {t[1]}": t[0] for t in ts if t[0] not in excluded},
        }

        def save(v):
            n = v["name"].strip()
            a, b = parse(v["start"]), parse(v["finish"])
            h = number(v["hours"])
            p, e = ps[v["parent"]], em[v["employee"]]
            if not n or b < a or not 0 <= h <= 1000:
                raise ValueError(
                    "Укажите название, окончание не раньше начала и часы от 0 до 1000."
                )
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
                if i:
                    self.db.executemany(
                        "UPDATE tasks SET start=?,finish=? WHERE id=?", updates
                    )
                    self.db.execute(
                        "UPDATE tasks SET name=?,employee=?,parent=?,start=?,finish=?,hours=? WHERE id=?",
                        values + (i,),
                    )
                else:
                    self.db.execute(
                        "INSERT INTO tasks(name,employee,parent,start,finish,hours) VALUES (?,?,?,?,?,?)",
                        values,
                    )

        self.dialog(
            "Задача",
            [
                ("name", "Название", old[1], None),
                (
                    "employee",
                    "Исполнитель",
                    next(k for k, v in em.items() if v == old[2]),
                    list(em),
                ),
                (
                    "parent",
                    "Родительская задача",
                    next((k for k, v in ps.items() if v == old[3]), "Нет"),
                    list(ps),
                ),
                ("start", "Начало (ДД.ММ.ГГГГ)", display(date(old[4])), None),
                ("finish", "Окончание (ДД.ММ.ГГГГ)", display(date(old[5])), None),
                ("hours", "Часов за полную неделю", old[6], None),
            ],
            save,
            suggest=(
                None
                if i
                else lambda label: (
                    suggested_start(ps[label], ts) if ps[label] is not None else None
                )
            ),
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

    def show_hint(self, event, text):
        c = self.gantt
        c.delete("hint")
        x = c.canvasx(max(0, min(event.x, c.winfo_width() - 350)))
        y = c.canvasy(event.y + 18 if event.y + 75 < c.winfo_height() else event.y - 60)
        label = c.create_text(
            x + 6,
            y + 5,
            text=text,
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

    def refresh(self):
        try:
            with self.db:
                self.db.execute("BEGIN")
                es, ts = snapshot(self.db)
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
        tn = {t[0]: t[1] for t in ts}
        parents = {t[3] for t in ts}
        weeks = weeks_for(int(self.year.get()))
        for tree in (self.et, self.tt):
            tree.delete(*tree.get_children())
        for e in es:
            self.et.insert("", "end", iid=str(e[0]), values=e[1:])
        for t, d in ordered:
            self.tt.insert(
                "",
                "end",
                iid=str(t[0]),
                values=(
                    "    " * d + t[1],
                    names[t[2]],
                    tn.get(t[3], ""),
                    display(date(t[4])),
                    display(date(t[5])),
                    t[6],
                ),
            )
        for c in (self.gantt, self.load):
            c.delete("all")
            c.create_text(
                12,
                18,
                anchor="w",
                text="Задача / сотрудник" if c == self.gantt else "Сотрудник",
                font=("Segoe UI", 10, "bold"),
            )
            for j, w in enumerate(weeks):
                x = 270 + j * 46
                c.create_rectangle(x, 0, x + 46, 44, fill="#e8eef5", outline="white")
                c.create_text(x + 23, 12, text=str(j + 1))
                c.create_text(
                    x + 23, 30, text=w.strftime("%d.%m"), font=("Segoe UI", 8)
                )
        bounds = {t[0]: (date(t[4]), date(t[5])) for t in ts}
        self.gantt.create_text(
            12,
            34,
            anchor="w",
            text="Оранжевый — вне сроков родителя",
            fill="#a44807",
            font=("Segoe UI", 8),
        )
        for r, (t, d) in enumerate(ordered):
            y = 46 + r * 30
            self.gantt.create_text(
                10 + d * 12,
                y + 15,
                anchor="w",
                text=(t[1] + " / " + names[t[2]])[: max(10, 38 - d * 2)],
                font=("Segoe UI", 9),
            )
            for j, w in enumerate(weeks):
                x = 270 + j * 46
                self.gantt.create_rectangle(
                    x, y, x + 46, y + 29, fill="#f1f5f9", outline="white"
                )
            a, b = bounds[t[0]]
            parent = bounds.get(t[3])
            for start, end, outside in segments(
                a, b, parent, weeks[0], weeks[-1] + dt.timedelta(days=7)
            ):
                color = (
                    "#e17818"
                    if outside
                    else "#64748b" if t[0] in parents else "#2876b5"
                )
                item = self.gantt.create_rectangle(
                    270 + start * 46 / 7,
                    y + 3,
                    270 + end * 46 / 7,
                    y + 26,
                    fill=color,
                    outline="",
                    tags=("outside" if outside else "plan",),
                )
                if outside:
                    hint = deviation(a, b, *parent)
                    self.gantt.tag_bind(
                        item,
                        "<Enter>",
                        lambda event, msg=hint: self.show_hint(event, msg),
                    )
                    self.gantt.tag_bind(
                        item, "<Leave>", lambda event: self.gantt.delete("hint")
                    )
        for r, e in enumerate(es):
            y = 46 + r * 34
            self.load.create_text(10, y + 16, anchor="w", text=e[1])
            for j, w in enumerate(weeks):
                h = sum(
                    weekly(t, w) for t in ts if t[2] == e[0] and t[0] not in parents
                )
                pct = h / e[2] * 100
                x = 270 + j * 46
                color, label = load_cell(pct)
                self.load.create_rectangle(
                    x, y, x + 46, y + 33, fill=color, outline="white"
                )
                self.load.create_text(x + 23, y + 16, text=label, font=("Segoe UI", 9))
        y = 46 + len(es) * 34
        self.load.create_text(
            10,
            y + 16,
            anchor="w",
            text="Итого по отделу",
            font=("Segoe UI", 10, "bold"),
        )
        for j, w in enumerate(weeks):
            h = sum(weekly(t, w) for t in ts if t[0] not in parents)
            cap = sum(e[2] for e in es)
            pct = h / cap * 100 if cap else 0
            x = 270 + j * 46
            color, label = load_cell(pct)
            self.load.create_rectangle(
                x, y, x + 46, y + 33, fill=color, outline="white"
            )
            self.load.create_text(x + 23, y + 16, text=label)
        self.gantt.configure(
            scrollregion=(0, 0, 270 + 46 * len(weeks), max(100, 46 + 30 * len(ts)))
        )
        self.load.configure(
            scrollregion=(0, 0, 270 + 46 * len(weeks), max(100, y + 34))
        )


if __name__ == "__main__":
    try:
        with closing(connect(ROOT / "planner.sqlite3")) as db:
            App(db).mainloop()
    except (OSError, sqlite3.Error):
        messagebox.showerror(
            "Ошибка открытия базы", f"Проверьте доступ к базе данных в папке {ROOT}."
        )
