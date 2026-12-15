"""Локальные настройки вида и справочник типовых задач."""

import json
import tkinter as tk
from tkinter import font, ttk
import timeline as tl
import templates as tpl
from datetime import date, timedelta
from date_picker import display


def fields(tree):
    return (["#0"] if "tree" in str(tree["show"]) else []) + list(tree["columns"])


class Layout:
    def __init__(self, app, path):
        self.app, self.path = app, path
        self.tables = [app.et, app.template_table, app.tt]
        self.default = self.widths()
        self.normal = None
        for grid in (app.chart, app.capacity):
            grid.corner.configure(cursor="sb_h_double_arrow")
            grid.corner.bind(
                "<Button-1>", lambda e, g=grid: setattr(g, "offset", e.x_root - g.left)
            )
            grid.corner.bind(
                "<B1-Motion>", lambda e, g=grid: self.resize(g, e.x_root - g.offset)
            )
        if path:
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
            self.restore(state if isinstance(state, dict) else {})
            app.bind("<Configure>", self.track, add="+")

    def track(self, e):
        if e.widget == self.app and self.app.state() == "normal" and e.width >= 1000:
            self.normal = [e.width, e.height, self.app.winfo_x(), self.app.winfo_y()]

    def widths(self):
        return [{c: t.column(c, "width") for c in fields(t)} for t in self.tables]

    def resize(self, g, width):
        g.left = max(185, min(550, width))
        for canvas in (g.corner, g.labels):
            canvas.configure(width=g.left)
        self.app.queue_draw()

    def restore(self, state):
        a = self.app
        widths = state.get("widths")
        for idx, t in enumerate(self.tables):
            entry = (
                widths[idx] if isinstance(widths, list) and idx < len(widths) else {}
            )
            for c, default in self.default[idx].items():
                n = entry.get(c) if isinstance(entry, dict) else None
                t.column(c, width=n if type(n) == int and 35 <= n <= 4000 else default)
        for key, g, default in [("chart", a.chart, 300), ("load", a.capacity, 230)]:
            n = state.get(key)
            self.resize(g, n if type(n) == int else default)
        for name, var in [
            ("compact", a.compact),
            ("compare", a.chart.compare),
            ("card", a.chart.show_card),
        ]:
            var.set(state.get(name) is True)
        scale = state.get("scale")
        a.scale.set(scale if scale in list(tl.SCALES) else "Квартал")
        tab = state.get("tab")
        a.tabs.select(tab if type(tab) == int and 0 <= tab < len(a.tabs.tabs()) else 3)
        geo = state.get("geometry")
        if isinstance(geo, list) and len(geo) == 4 and all(type(v) == int for v in geo):
            w, h, x, y = geo
            sw, sh = a.winfo_screenwidth(), a.winfo_screenheight()
            w, h = min(sw, max(1000, w)), min(sh, max(540, h))
            self.normal = geo
            a.geometry(f"{w}x{h}+{max(0,min(x,sw-w))}+{max(0,min(y,sh-h))}")
        if state.get("zoomed") and a.tk.call("tk", "windowingsystem") == "win32":
            a.state("zoomed")

    def reset(self):
        self.app.state("normal")
        self.app.geometry(
            f"{min(1250,self.app.winfo_screenwidth())}x{min(760,self.app.winfo_screenheight()-60)}+0+0"
        )
        self.restore({})
        self.app.redraw(True)

    def write(self, state):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(state), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def snapshot(self):
        a = self.app
        if a.state() == "normal" and a.winfo_width() >= 1000:
            self.normal = [a.winfo_width(), a.winfo_height(), a.winfo_x(), a.winfo_y()]
        return dict(
            widths=self.widths(),
            geometry=self.normal,
            zoomed=a.state() == "zoomed",
            tab=a.tabs.index("current"),
            scale=a.scale.get(),
            compact=a.compact.get(),
            compare=a.chart.compare.get(),
            card=a.chart.show_card.get(),
            chart=a.chart.left,
            load=a.capacity.left,
        )


def select_rows(items, query, category, color, sort, reverse):
    query = query.strip().casefold()
    rows = [
        t
        for t in items
        if (not category or t.category == category)
        and (not color or t.color == color)
        and query in " ".join(f"{t.id} {t.category} {t.name} {t.note}".split()).casefold()
    ]
    if sort:

        def key(t):
            value = t.days if sort == "duration" else getattr(t, sort)
            return value.casefold() if isinstance(value, str) else value

        rows.sort(key=key, reverse=reverse)
    return rows


class Catalog:
    def __init__(self, app):
        self.app = app
        tree = self.tree = app.template_table
        tree.configure(show="tree headings")
        tree.column("#0", width=58, minwidth=48, stretch=False)
        tree.heading("#0", text="Цвет", command=lambda: self.sort_by("color"))
        self.sort = None
        self.reverse = False
        self.titles = {c: tree.heading(c, "text") for c in tree["columns"]}
        for c in self.titles:
            tree.heading(c, command=lambda col=c: self.sort_by(col))
        self.face = font.Font(font=("Segoe UI", 10))
        self.tip = self.pending = None
        tree.bind("<Motion>", self.motion)
        for event in ("<Leave>", "<ButtonPress>", "<MouseWheel>", "<Unmap>"):
            tree.bind(event, self.hide, add="+")
        bar = ttk.Frame(tree.master)
        bar.pack(before=tree, fill="x", pady=(8, 0))
        self.filters = []
        for name, width in [("Категория", 24), ("Цвет", 13)]:
            ttk.Label(bar, text=name).pack(side="left", padx=(8, 4))
            box = ttk.Combobox(bar, state="readonly", width=width)
            box.pack(side="left")
            box.bind("<<ComboboxSelected>>", self.draw)
            self.filters.append(box)
        self.mark = tk.Label(bar, width=2, bg="white")
        self.mark.pack(side="left", padx=5)
        ttk.Button(bar, text="Сбросить фильтры", command=self.clear).pack(
            side="left", padx=8
        )
        self.count = ttk.Label(bar)
        self.count.pack(side="right", padx=10)
        self.images = {}

    def clear(self):
        for box in self.filters:
            box.current(0)
        self.app.search.set("")

    def sort_by(self, col):
        self.reverse = self.sort == col and not self.reverse
        self.sort = col
        for c, label in {"#0": "Цвет", **self.titles}.items():
            active = col == ("color" if c == "#0" else c)
            self.tree.heading(
                c, text=label + ((" ↓" if self.reverse else " ↑") if active else "")
            )
        self.draw()

    def draw(self, *args):
        self.hide()
        tree = self.tree
        items = self.app.catalog
        colors = {t.color.lower() for t in items}
        self.images = {
            color: icon for color, icon in self.images.items() if color in colors
        }
        selected = tree.selection()
        tree.delete(*tree.get_children())
        choices = []
        for box, attr in zip(self.filters, ("category", "color")):
            values = sorted(
                {getattr(t, attr) for t in items if getattr(t, attr)}, key=str.casefold
            )
            current = box.get() if box.current() > 0 else None
            box.configure(values=["Все", *values])
            box.current(values.index(current) + 1 if current in values else 0)
            choices.append(box.get() if box.current() > 0 else None)
        self.mark.configure(bg=tl.valid_color(choices[1]) if choices[1] else "white")
        rows = select_rows(
            items, self.app.search.get(), *choices, self.sort, self.reverse
        )
        self.count.configure(text=f"Показано {len(rows)} из {len(items)}")
        for i, t in enumerate(rows):
            color = tl.valid_color(t.color)
            if color not in self.images:
                icon = tk.PhotoImage(master=tree, width=22, height=16)
                icon.put(color, to=(0, 0, 22, 16))
                self.images[color] = icon
            tree.insert(
                "",
                "end",
                iid=str(t.id),
                image=self.images[color],
                tags=("stripe",) if i % 2 else (),
                values=(
                    t.id,
                    " ".join(t.name.split()),
                    t.category,
                    f"{t.count} {'нед.' if t.unit==tpl.WEEKS else 'дн.'}",
                    f"{t.hours:g}".replace(".", ","),
                    f"{t.total:.2f}".replace(".", ","),
                    " ".join(t.note.split()),
                ),
            )
        if selected and tree.exists(selected[0]):
            tree.selection_set(selected[0])

    def hide(self, event=None):
        if self.pending:
            self.tree.after_cancel(self.pending)
        if self.tip:
            self.tip.destroy()
        self.tip = self.pending = None

    def motion(self, event):
        self.hide()
        tree = self.tree
        row, col = tree.identify_row(event.y), tree.identify_column(event.x)
        if not row or col not in ("#2", "#7"):
            return
        text = tree.set(row, col)
        if not text or self.face.measure(text) + 15 <= tree.column(col, "width"):
            return

        def show():
            self.pending = None
            self.tip = tk.Toplevel(tree)
            self.tip.overrideredirect(True)
            tk.Label(
                self.tip,
                text=text,
                wraplength=530,
                justify="left",
                bg="#fff6de",
                fg=tl.NAVY,
                padx=10,
                pady=7,
            ).pack()
            self.tip.update_idletasks()
            self.tip.geometry(
                f"+{max(0,min(event.x_root,tree.winfo_screenwidth()-self.tip.winfo_reqwidth()))}+{max(0,min(event.y_root+18,tree.winfo_screenheight()-self.tip.winfo_reqheight()))}"
            )

        self.pending = tree.after(400, show)


def fit_column(tree, col):
    if not col:
        return
    key = tree.column(col, "id") if col != "#0" else col
    face = font.Font(font=("Segoe UI", 10))
    width = (
        font.Font(font=("Segoe UI", 10, "bold")).measure(tree.heading(key, "text")) + 32
    )
    stack = [(i, 0) for i in tree.get_children()]
    while stack:
        i, d = stack.pop()
        value = tree.item(i, "text") if col == "#0" else tree.set(i, key)
        width = max(
            width, face.measure(value) + 24 + ((d + 1) * 20 if col == "#0" else 0)
        )
        stack.extend((j, d + 1) for j in tree.get_children(i))
    tree.column(key, width=min(4000, width))


def week_dialog(app, name, cap, week, records):
    def fmt(n):
        return f"{n:.2f}".rstrip("0").rstrip(".").replace(".", ",")

    w = tk.Toplevel(app)
    w.title("Загрузка за неделю")
    w.transient(app)
    w.geometry("930x490")
    w.minsize(720, 350)
    body = ttk.Frame(w, padding=16)
    body.pack(fill="both", expand=True)
    total = sum(r[-1] for r in records)
    percent = total / cap * 100 if cap else 0
    ttk.Label(
        body,
        text=f"{name}   ·   Неделя № {week.isocalendar().week}   ·   {display(week)} — {display(week+timedelta(days=6))}",
        font=("Segoe UI", 13, "bold"),
    ).pack(anchor="w")
    delta = "Перегрузка" if total > cap else "Свободно"
    ttk.Label(
        body,
        text=f"План   {fmt(total)} ч из {fmt(cap)} ч      •      Загрузка   {fmt(percent)}%      •      {delta}   {fmt(abs(total-cap))} ч",
        foreground="#b63333" if total > cap else "#167355",
        font=("Segoe UI", 11, "bold"),
    ).pack(anchor="w", pady=12)
    buttons = ttk.Frame(body)
    buttons.pack(side="bottom", fill="x", pady=5)
    ttk.Button(buttons, text="Закрыть", command=w.destroy).pack(side="right")
    table = ttk.Treeview(
        body,
        columns=("name", "project", "task", "hours"),
        show="headings",
        selectmode="browse",
    )
    for col, label, width in zip(
        table["columns"],
        ["Исполнитель", "Проект", "Задача", "План, ч"],
        [175, 225, 370, 100],
    ):
        table.column(
            col, width=width, anchor="center" if col == "hours" else "w", stretch=False
        )
        table.heading(col, text=label)
    table.tag_configure("stripe", background="#eff4fb")
    for i, (key, person, project, task, h) in enumerate(records):
        table.insert(
            "",
            "end",
            iid=str(key),
            values=(person, project, " ".join(task.split()), fmt(h)),
            tags=("stripe",) if i % 2 else (),
        )

    def go(event=None):
        if not table.selection():
            return
        key = table.selection()[0]
        if not app.tt.exists(key):
            return
        parent = app.tt.parent(key)
        while parent:
            app.tt.item(parent, open=True)
            app.opened.add(int(parent))
            parent = app.tt.parent(parent)
        if app.filters and not any(
            t[0] == int(key)
            for t, _ in tl.filtered(app.ordered, app.filters, app.colors, app.norms)
        ):
            app.filters.clear()
        app.tt.selection_set(key)
        app.tt.see(key)
        task = next(t for t in app.rows[1] if t[0] == int(key))
        app.anchor = max(week, date.fromisoformat(task[4]))
        while app.anchor.weekday() >= 5:
            app.anchor += timedelta(days=1)
        if app.chart.compare.get():
            rec = app.records[int(key)]
            if not rec.baseline <= app.anchor <= rec.deadline:
                app.chart.compare.set(False)
        app.year.set(str(app.anchor.isocalendar().year))
        app.scale.set("Месяц")
        app.tabs.select(app.chart.frame)
        app.redraw(True)
        idx = next(i for i, (t, d) in enumerate(app.chart.rows) if t[0] == int(key))
        app.gantt.yview_moveto(max(0, idx - 1) / len(app.chart.rows))
        app.gantt.xview_moveto(
            max(0, app.anchor.day - 4) * app.chart.unit / app.chart.total_width
        )
        w.destroy()

    if records:
        table.selection_set(table.get_children()[0])
        ttk.Button(buttons, text="На диаграмму", style="Gold.TButton", command=go).pack(
            side="left"
        )
        ttk.Label(buttons, text="Если задача скрыта, фильтры будут сброшены").pack(
            side="left", padx=10
        )
        table.bind("<Double-1>", lambda e: go() if table.identify_row(e.y) else None)
        table.bind("<Return>", go)
    else:
        ttk.Label(body, text="На эту неделю нет запланированных часов.").pack(
            anchor="w", pady=10
        )
    horizontal = ttk.Scrollbar(body, orient="horizontal", command=table.xview)
    horizontal.pack(side="bottom", fill="x")
    vertical = ttk.Scrollbar(body, command=table.yview)
    vertical.pack(side="right", fill="y")
    table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    table.pack(fill="both", expand=True)
    w.grab_set()
    w.bind("<Escape>", lambda e: w.destroy())
