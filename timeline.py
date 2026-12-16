"""Шкала времени с закреплёнными заголовками и названиями строк."""

import re
from tkinter import messagebox
import tkinter as tk
from tkinter import colorchooser
from tkinter import ttk, font
from datetime import date, timedelta
from date_picker import MONTHS, display

NAVY = "#192f50"
GOLD = "#2865d4"
LINE = "#e4eaf3"
GROUP = "#159b85"
from templates import DEFAULT_COLOR as BLUE

ORANGE = "#f28718"
RED = "#d93638"
SCALES = {"День": 0, "Месяц": 1, "Квартал": 3, "Полугодие": 6, "Год": 12}
PROJECT = "Весь проект"
DAY = timedelta(days=1)


PALETTE = (
    BLUE,
    "#60a5fa",
    "#a78bfa",
    "#2bb5a5",
    "#65b97a",
    "#e5c568",
    "#94a8bf",
    "#dc8ec2",
)
SELECT = "#004acf"


def valid_color(value):
    if not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
        raise ValueError("Неверный цвет задачи.")
    return value.lower()


def darker(color):
    return "#" + "".join(f"{round(int(color[i:i+2],16)*.68):02x}" for i in (1, 3, 5))


def palette(owner, var):
    box = ttk.Frame(owner)
    swatches = {}

    def choose():
        value = colorchooser.askcolor(
            color=var.get(), title="Цвет задачи", parent=owner
        )[1]
        if value:
            var.set(value.lower())

    for color in PALETTE:
        button = tk.Button(
            box,
            bg=color,
            activebackground=color,
            width=2,
            bd=1,
            highlightthickness=0,
            command=lambda c=color: var.set(c),
        )
        button.pack(side="left", padx=1)
        swatches[color] = button
    ttk.Button(box, text="Другой…", command=choose).pack(side="left", padx=5)
    ttk.Button(box, text="Сбросить", command=lambda: var.set(BLUE)).pack(side="left")
    sample = tk.Canvas(box, width=72, height=24, highlightthickness=0, bg="white")
    sample.pack(side="left", padx=6)

    def paint(*args):
        value = var.get()
        for color, button in swatches.items():
            button.configure(
                text="✓" if value == color else "",
                relief="sunken" if color == value else "flat",
            )
        sample.delete("all")
        sample.create_rectangle(1, 3, 70, 21, fill=value, outline=darker(value))

    var.trace_add("write", paint)
    paint()
    return box


def hatch(canvas, x1, top, x2, bottom, ink="#884004"):
    height = bottom - top
    for offset in range(0, int(x2 - x1 + height), 7):
        x = x1 + offset
        start = max(x1, x - height)
        end = min(x2, x)
        if end > start:
            canvas.create_line(
                start,
                top + x - start,
                end,
                top + x - end,
                fill=ink,
                state="disabled",
                tags="hatch",
            )


BASELINE = "#d3e3fa"
DONE = "#16826e"
LATE = "#ffcdc7"


def mode_style(app, style):
    # Собственный индикатор сохраняет управление с клавиатуры и фокус ttk.
    off = tk.PhotoImage(master=app, width=20, height=16)
    off.put("#74869b", to=(0, 0, 16, 16))
    off.put("white", to=(1, 1, 15, 15))
    on = off.copy()
    on.put(BLUE, to=(0, 0, 16, 16))
    for x in range(3, 14):
        y = 10 - abs(x - 6)
        on.put("white", to=(x, y - 1, x + 1, y + 2))
    app.mode_icons = off, on
    style.element_create("Mode.indicator", "image", off, ("selected", on))
    layout = style.layout("TCheckbutton")
    children = layout[0][1]["children"]
    children[0] = ("Mode.indicator", children[0][1])
    style.layout("Mode.TCheckbutton", layout)


def legend_mark(parent, color, comparison=False):
    mark = tk.Canvas(parent, width=24, height=14, highlightthickness=0, bg="white")
    mark.pack(side="left", padx=(8, 5))
    if color == BLUE and not comparison:
        for i, c in enumerate([BLUE, PALETTE[2], PALETTE[3]]):
            mark.create_rectangle(8 * i, 1, 8 * i + 7, 13, fill=c, outline=darker(c))
    elif color == RED:
        mark.create_line(0, 7, 24, 7, width=3, fill=color)
    else:
        mark.create_rectangle(0, 1, 23, 13, fill=color, outline=darker(color))
        if color == ORANGE:
            hatch(mark, 0, 1, 23, 13)
        elif color == LATE:
            hatch(mark, 0, 1, 23, 13, RED)


def shift(d, n):
    year, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(year, m + 1, 1)


def period(anchor, scale):
    n = SCALES[scale]
    if n == 0:
        return anchor - timedelta(days=7), anchor + timedelta(days=8)
    if n == 12:
        return date.fromisocalendar(anchor.year, 1, 1), date.fromisocalendar(
            anchor.year + 1, 1, 1
        )
    first = anchor.replace(month=1 + (anchor.month - 1) // n * n, day=1)
    last = shift(first, n)
    if n > 1:
        first -= timedelta(days=first.weekday())
        last += timedelta(days=(-last.weekday()) % 7)
    return first, last


def hierarchy(ordered, opened):
    parents = {t[3] for t, _ in ordered}
    bounds = {
        t[0]: (date.fromisoformat(t[4]), date.fromisoformat(t[5])) for t, _ in ordered
    }
    warnings = set()
    for t, _ in reversed(ordered):
        k, p = t[0], t[3]
        if p is not None and (
            k in warnings or bounds[k][0] < bounds[p][0] or bounds[k][1] > bounds[p][1]
        ):
            warnings.add(p)
    visible = []
    hidden = set()
    for t, d in ordered:
        if t[3] in hidden or (t[3] is not None and t[3] not in opened):
            hidden.add(t[0])
        else:
            visible.append((t, d))
    return visible, parents - {None}, warnings, bounds


def fit(text, face, width):
    if face.measure(text) <= width:
        return text
    if width < face.measure("…"):
        return ""
    lo, hi = 0, len(text)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if face.measure(text[:mid] + "…") <= width:
            lo = mid
        else:
            hi = mid
    return text[:lo] + "…"


def filtered(ordered, filters, colors, norms):
    if not filters:
        return ordered
    keep = set()
    roots = {}
    groups = {t[3] for t, _ in ordered}
    tasks = {t[0]: t for t, _ in ordered}
    for t, _ in ordered:
        k, _, employee, parent, a, b, _ = t
        roots[k] = k if parent is None else roots[parent]
        if "project" in filters and filters["project"] != roots[k]:
            continue
        if "employee" in filters and filters["employee"] != employee:
            continue
        if "color" in filters and (
            k in groups or filters["color"] != colors.get(k, BLUE)
        ):
            continue
        if "category" in filters and (
            k not in norms or norms[k].category != filters["category"]
        ):
            continue
        if filters.get("late") and (
            parent is None or (a >= tasks[parent][4] and b <= tasks[parent][5])
        ):
            continue
        keep.add(k)
    for t, _ in reversed(ordered):
        if t[0] in keep:
            keep.add(t[3])
    return [(t, d) for t, d in ordered if t[0] in keep]


def filter_dialog(app):
    w = tk.Toplevel(app)
    w.title("Фильтры диаграммы Ганта")
    w.transient(app)
    w.grab_set()
    es, ts = app.rows
    options = [
        ("employee", "Сотрудник", {f"{i} — {name}": i for i, name, _ in es}),
        ("project", "Проект", {f"{t[0]} — {t[1]}": t[0] for t in ts if t[3] is None}),
        (
            "category",
            "Категория",
            {n.category: n.category for n in app.norms.values() if n.category},
        ),
        (
            "color",
            "Цвет",
            {color: color for color in sorted(set(app.colors.values()) | {BLUE})},
        ),
    ]
    fields = {}
    for i, (key, label, values) in enumerate(options):
        ttk.Label(w, text=label).grid(row=i, column=0, padx=12, pady=8, sticky="w")
        box = ttk.Combobox(w, values=["Все"] + list(values), state="readonly", width=36)
        box.grid(row=i, column=1, padx=12)
        items = [None] + list(values.values())
        current = app.filters.get(key)
        box.current(items.index(current) if current in items else 0)
        fields[key] = (box, items)
    swatch = tk.Frame(w, width=22, height=22)
    swatch.grid(row=3, column=2, padx=6)

    def paint(event=None):
        swatch.configure(bg=items[box.current()] or "white")

    box.bind("<<ComboboxSelected>>", paint)
    paint()
    late = tk.BooleanVar(value=app.filters.get("late", False))
    ttk.Checkbutton(w, text="Только выход за сроки родителя", variable=late).grid(
        row=4, columnspan=2, pady=10
    )

    def apply(clear=False):
        values = {
            key: opts[b.current()]
            for key, (b, opts) in fields.items()
            if b.current() > 0
        }
        if late.get():
            values["late"] = True
        app.filters = {} if clear else values
        if app.filters:
            for task, _ in filtered(app.ordered, app.filters, app.colors, app.norms):
                if task[3] is not None:
                    app.opened.add(task[3])
                    app.tt.item(str(task[3]), open=True)
        w.destroy()
        app.redraw()

    ttk.Button(w, text="Сбросить", command=lambda: apply(True)).grid(
        row=5, column=0, pady=12
    )
    ttk.Button(w, text="Применить", style="Gold.TButton", command=apply).grid(
        row=5, column=1, pady=12
    )


class Grid:
    def __init__(self, parent, app, load=False):
        self.app = app
        self.load = load
        self.frame = ttk.Frame(parent)
        parent.add(self.frame, text="Загрузка" if load else "Диаграмма Ганта")
        self.reg = font.Font(family="Segoe UI", size=10)
        self.bold = font.Font(family="Segoe UI", size=10, weight="bold")
        self.small = font.Font(family="Segoe UI", size=9)
        self.header_height = max(
            92, 54 + self.small.metrics("linespace") + self.bold.metrics("linespace")
        )
        self.rh = max(43, self.reg.metrics("linespace") * 2 + 8)
        self.left = 300 if not load else 230
        bar = ttk.Frame(self.frame, padding=(8, 7))
        bar.pack(fill="x")

        def button(text, fn, width=None, accent=False):
            ttk.Button(
                bar,
                text=text,
                command=fn,
                width=width,
                style="Gold.TButton" if accent else "TButton",
            ).pack(side="left", padx=2)

        if not load:
            button("+ Задача", lambda: app.edit_task(None), 9, True)
            button("+ Проект", lambda: app.edit_task(None, project_only=True), 9)
            button("Изменить", lambda: app.act(app.edit_task), 9)
            button("Удалить", lambda: app.act(app.delete_task), 8)
            button("⊟ Свернуть", lambda: app.expand(False), 11)
            button("⊞ Развернуть", lambda: app.expand(True), 13)
        else:
            self.mode = tk.StringVar(value="Обычный")
            for mode in ("Обычный", "Heatmap", "Графики"):
                ttk.Radiobutton(
                    bar, text=mode, value=mode, variable=self.mode,
                    command=lambda: app.set_load_mode(self.mode.get()),
                    style="Mode.TRadiobutton",
                ).pack(side="left", padx=2)
            ttk.Button(bar, text="Личная загрузка", command=app.personal_heatmap).pack(side="left", padx=6)
            ttk.Button(bar, text="Отчёт", command=app.load_report).pack(side="left", padx=2)
            button(
                "ⓘ Как считается загрузка?",
                lambda: messagebox.showinfo(
                    "Недельная загрузка",
                    "Плановые часы ÷ норма сотрудника за неделю × 100%.\n\n"
                    "В примере сотруднику назначено 46 ч при норме 40 ч. Загрузка составляет 115%, перегрузка — 6 ч.\n\n"
                    "Учитываются все задачи без подзадач, включая скрытые фильтрами. Часы полной недели делятся поровну между пятью буднями. За два дня при ставке 20 ч/нед. учитывается 8 ч. Праздники и отпуска не вычитаются.\n\n"
                    "По отделу сумма часов делится на общую норму. Нажмите на ячейку, чтобы увидеть задачи.",
                    parent=app,
                ),
            )
            ttk.Label(bar, text="Выберите неделю в строке сотрудника").pack(
                side="left", padx=8
            )
        ttk.Frame(bar).pack(side="left", fill="x", expand=True)
        button("Сегодня", app.today, 8)
        button("‹", lambda: app.move(-1), 3)
        scale = ttk.Combobox(
            bar,
            textvariable=app.scale,
            values=list(SCALES) + [PROJECT],
            width=13,
            state="readonly",
        )
        scale.pack(side="left", padx=3)
        scale.bind("<<ComboboxSelected>>", lambda e: app.redraw(True))
        button("›", lambda: app.move(1), 3)
        button("−", lambda: app.zoom(1), 3)
        button("+", lambda: app.zoom(-1), 3)
        legend = ttk.Frame(self.frame, padding=(10, 5))
        legend.pack(side="bottom", fill="x")
        entries = (
            [("#8bc8a5", "До 80%"), ("#e6b44a", "До 100%"), ("#c03939", "Выше 100%")]
            if load
            else [(GROUP, "Проект"), (BLUE, "Задача"), (ORANGE, "Выход за сроки")]
        )
        self.legend_items = ttk.Frame(legend)
        self.legend_items.pack(side="left")
        for color, text in entries + [(RED, "Сегодня")]:
            legend_mark(self.legend_items, color)
            ttk.Label(self.legend_items, text=text).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(
            legend,
            style="Mode.TCheckbutton",
            text="Компактно",
            variable=app.compact,
            command=app.redraw,
        ).pack(side="right", padx=6)
        if not load:
            self.filter_button = ttk.Button(
                legend,
                text="Фильтры",
                command=lambda: filter_dialog(app),
            )
            self.filter_button.pack(side="right", padx=8)
        box = ttk.Frame(self.frame)
        box.pack(fill="both", expand=True)
        if not load:
            self.compare = tk.BooleanVar(value=False)
            self.show_card = tk.BooleanVar(value=False)
            ttk.Checkbutton(
                legend,
                style="Mode.TCheckbutton",
                text="План — Факт",
                variable=self.compare,
                command=app.redraw,
            ).pack(side="right")
            ttk.Checkbutton(
                legend,
                style="Mode.TCheckbutton",
                text="Карточка",
                variable=self.show_card,
                command=app.redraw,
            ).pack(side="right")
            self.key = ttk.Frame(self.frame, padding=5)
            for color, label in [
                (BASELINE, "Исходный план (верх)"),
                (BLUE, "В работе"),
                (DONE, "Завершено"),
                (LATE, "Просрочка"),
                (ORANGE, "За сроками родителя"),
                (RED, "Сегодня"),
            ]:
                legend_mark(self.key, color, comparison=True)
                ttk.Label(self.key, text=label).pack(side="left", padx=(0, 6))
            self.card = ttk.Frame(box, padding=10)
            self.card.grid(row=0, column=3, rowspan=3, sticky="ns")
            self.card.grid_remove()
            self.title = ttk.Label(self.card, font=self.bold, wraplength=244)
            self.title.pack(anchor="w", pady=6)
            self.action = ttk.Button(
                self.card,
                text="Внести факт",
                command=app.edit_execution,
                style="Gold.TButton",
            )
            self.action.pack(fill="x", pady=6)
            self.details = tk.Text(
                self.card,
                width=30,
                height=1,
                wrap="word",
                relief="flat",
                font=self.reg,
                foreground=NAVY,
                spacing3=5,
            )
            self.details.pack(fill="both", expand=True)
            self.box = box
        box.columnconfigure(1, weight=1)
        box.rowconfigure(1, weight=1)

        def canvas(r, c):
            w = tk.Canvas(
                box,
                bg="white",
                highlightthickness=0,
                width=1 if c else self.left,
                height=1 if r else self.header_height,
            )
            w.grid(row=r, column=c, sticky="nsew")
            return w

        self.corner = canvas(0, 0)
        self.header = canvas(0, 1)
        self.labels = canvas(1, 0)
        self.body = canvas(1, 1)
        self.body.bind("<Configure>", lambda e: app.queue_draw())
        self._pan = None
        self.sx = ttk.Scrollbar(box, orient="horizontal", command=self.body.xview)
        self.sy = ttk.Scrollbar(box, command=self.body.yview)
        self.sx.grid(row=2, column=1, sticky="ew")
        self.sy.grid(row=1, column=2, sticky="ns")
        self.captions = []
        self.rows = []
        self.body.configure(xscrollcommand=self.scroll_x, yscrollcommand=self.scroll_y)
        for w in [self.labels, self.body]:
            w.bind("<Motion>", self.hover)
            w.bind("<Leave>", self.clear_hover)
            w.bind("<MouseWheel>", self.wheel)
            w.bind("<Button-4>", self.wheel)
            w.bind("<Button-5>", self.wheel)
            if not load:
                w.bind("<Button-3>", app.task_menu)
                w.bind("<ButtonRelease-1>", self.pan_end)
                w.bind("<Double-1>", self.edit)
            else:
                w.bind("<ButtonRelease-1>", self.pan_end)
            w.bind("<ButtonPress-1>", self.pan_start)
            w.bind("<B1-Motion>", self.pan_move)

    def pan_start(self, event):
        self._pan = (event.widget, event.x_root, event.y_root,
                     self.body.xview()[0], self.body.yview()[0])
        self._dragged = False

    def pan_move(self, event):
        if self._pan is None:
            return
        _, start_x, start_y, start_h, start_v = self._pan
        dx, dy = event.x_root - start_x, event.y_root - start_y
        if not self._dragged and abs(dx) + abs(dy) < 5:
            return
        self._dragged = True
        if event.widget == self.body:
            width = max(1, self.total_width)
            self.body.xview_moveto(max(0, start_h - dx / width))
        height = max(1, self.total_height)
        self.body.yview_moveto(max(0, start_v - dy / height))

    def pan_end(self, event):
        if self._pan is None:
            if self.load and event.widget == self.body:
                self.app.open_week(event)
            elif not self.load:
                self.select(event)
            return
        self.pan_move(event)
        was_dragged = self._dragged
        self._pan = None
        if not was_dragged:
            if self.load and event.widget == self.body:
                self.app.open_week(event)
            elif not self.load:
                self.select(event)

    def clear_hover(self, event=None):
        for canvas in (self.body, self.header, self.labels):
            canvas.delete("hover")
        self.hovered = None

    def hover(self, event):
        row = int(event.widget.canvasy(event.y) // self.rh)
        col = (
            int(self.body.canvasx(event.x) // self.col_width)
            if event.widget == self.body
            else None
        )
        if self.hovered == (row, col):
            return
        self.clear_hover()
        self.hovered = (row, col)

        def shade(canvas, *coords):
            outline_only = self.load and canvas == self.body
            mark = canvas.create_rectangle(
                *coords,
                fill="" if outline_only else "#e2f1ff",
                outline="#3073b8" if outline_only else "",
                width=2,
                tags="hover",
                state="disabled",
            )
            if canvas == self.header:
                canvas.tag_raise(mark, canvas.find_all()[0])
            elif not outline_only:
                canvas.tag_lower(mark)

        if row < self.count:
            y = row * self.rh
            shade(self.body, 0, y, self.total_width, y + self.rh)
            shade(self.labels, 0, y, self.left, y + self.rh)
        if col is not None:
            x = col * self.col_width
            shade(self.body, x, 0, x + self.col_width, self.total_height)
            shade(self.header, x, 0, x + self.col_width, self.header_height)
        if self.body.find_withtag("hint"):
            self.body.tag_raise("hint")

    def edit(self, event):
        idx = int(event.widget.canvasy(event.y) // self.rh)
        if 0 <= idx < len(self.rows):
            row, depth = self.rows[idx]
            if (
                event.widget == self.labels
                and event.x <= self.indent(depth) + 22
                and row[0] in self.app.parents
            ):
                return
            self.app.edit_task(row[0])

    def wheel(self, e):
        n = -1 if e.delta > 0 or e.num == 4 else 1
        if e.state & 4:
            self.app.zoom(n)
        elif e.state & 1:
            self.body.xview_scroll(n, "units")
        else:
            self.body.yview_scroll(n, "units")
        return "break"

    def select(self, e):
        index = int(e.widget.canvasy(e.y) // self.rh)
        if not 0 <= index < len(self.rows):
            return
        t, d = self.rows[index]
        k = t[0]
        if self.compare.get():
            self.show_card.set(True)
        self.app.tt.selection_set(str(k))
        self.app.tt.focus(str(k))
        if (
            e.widget == self.labels
            and e.x <= self.indent(d) + 22
            and k in self.app.parents
        ):
            self.app.toggle(k)
        else:
            self.app.redraw()

    def indent(self, depth):
        return min(12 + depth * 18, self.left - 105)

    def scroll_y(self, a, b):
        self.sy.set(a, b)
        self.labels.yview_moveto(a)
        self.clear_hover()
        self.body.delete("hint")

    def caption(self, x1, x2, y, text, color="white"):
        item = self.body.create_text(
            x1, y, font=self.bold, fill=color, state="disabled", tags="caption"
        )
        self.captions.append((item, x1, x2, y, text))

    def scroll_x(self, a, b):
        self.sx.set(a, b)
        self.header.xview_moveto(a)
        self.clear_hover()
        self.body.delete("hint")
        left = self.body.canvasx(0)
        right = left + self.body.winfo_width()
        for item, x1, x2, y, text in self.captions:
            lo, hi = max(x1, left), min(x2, right)
            self.body.coords(item, (lo + hi) / 2, y)
            self.body.itemconfigure(
                item, text=fit(text, self.bold, hi - lo - 8) if hi > lo else ""
            )

    def axes(self, first, last, count, daily=False, reset=False):
        c, h, l = self.body, self.header, self.labels
        self.captions = []
        for w in (c, h, l, self.corner):
            w.delete("all")
        self.hovered = None
        self.count = count
        self.compact = self.app.compact.get()
        self.rh = (
            max(26, self.reg.metrics("linespace") + 6)
            if self.compact
            else max(43, self.reg.metrics("linespace") * 2 + 8)
        )
        if not self.load and self.compare.get():
            self.rh = max(
                self.rh, self.bold.metrics("linespace") + (14 if self.compact else 28)
            )
        span = (last - first).days
        step = 1 if daily else 7
        width = max(
            c.winfo_width(),
            span
            * (
                28 if daily else ((52 if self.compact else 72) if self.load else 29) / 7
            ),
        )
        if self.app.scale.get() == PROJECT and not self.load:
            width = max(1, c.winfo_width())
        self.unit = width / span
        height = max(count * self.rh, c.winfo_height())
        self.total_width, self.total_height = width, height
        self.col_width = step * self.unit
        hh = self.header_height
        c.configure(scrollregion=(0, 0, width, height))
        h.configure(scrollregion=(0, 0, width, hh))
        l.configure(scrollregion=(0, 0, self.left, height))
        if reset:
            c.xview_moveto(0)
        for w, wide in ((self.corner, self.left), (h, width)):
            w.create_rectangle(0, 0, wide, hh, fill="#eff3f8", outline=LINE)
        self.corner.create_text(
            13,
            30,
            anchor="w",
            text="Сотрудник" if self.load else "Задача / Исполнитель",
            font=self.bold,
            fill=NAVY,
        )
        self.corner.create_text(self.left - 9, 30, text="↔", fill=NAVY, anchor="e")
        today = date.today()
        self.now = (
            ((today - first).days + 0.5) * self.unit if first <= today < last else None
        )
        stride = max(1, int(26 / (step * self.unit) + 0.999))
        for offset in range(0, span, step * stride):
            day = first + DAY * offset
            x = offset * self.unit
            end = min(width, x + self.unit * step * stride)
            if daily and day.weekday() > 4:
                c.create_rectangle(x, 0, end, height, fill="#e1e9f4", outline="")
            if day <= today < day + DAY * step:
                h.create_rectangle(x, 30, end, hh, fill="#fff0b3", outline="")
            h.create_line(x, 30, x, hh, fill=LINE)
            c.create_line(x, 0, x, height, fill=LINE)
            h.create_text(
                (x + end) / 2,
                40 if daily else 46,
                text=day.day if daily else day.isocalendar().week,
                font=self.small,
                fill=NAVY,
            )
            if daily:
                h.create_text(
                    (x + end) / 2,
                    40 + self.small.metrics("linespace"),
                    text=("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")[day.weekday()],
                    font=self.small,
                    fill=RED if day.weekday() > 4 else NAVY,
                )
        day = first
        while day < last:
            stop = min(last, shift(day, 1))
            x = (day - first).days * self.unit
            end = (stop - first).days * self.unit
            if end - x > 32:
                label = MONTHS[day.month - 1]
                if end - x > 155:
                    label += f" {day.year}"
                if self.bold.measure(label) > end - x - 6:
                    label = label[:3]
                h.create_text((x + end) / 2, 15, text=label, font=self.bold, fill=NAVY)
                h.create_line(x, 0, x, 30, fill=LINE)
            day = stop
        h.create_line(0, 30, width, 30, fill=LINE)
        for idx in range(count + 1):
            y = idx * self.rh
            l.create_line(0, y, self.left, y, fill=LINE)
            c.create_line(0, y, width, y, fill=LINE)
        l.create_line(self.left - 1, 0, self.left - 1, height, fill=LINE)
        return self.unit

    def complete(self):
        if self.now is not None:
            x = self.now
            self.body.create_line(
                x,
                0,
                x,
                max(
                    self.body.winfo_height(),
                    int(self.body.cget("scrollregion").split()[-1]),
                ),
                fill=RED,
                width=2,
                tags="today",
            )
            half = max(25, self.bold.measure("00.00") / 2 + 6)
            pos = max(half, min(x, self.total_width - half))
            bottom = self.header_height - 2
            top = bottom - self.bold.metrics("linespace") - 4
            left, right = pos - half, pos + half
            r = 5
            self.header.create_polygon(
                left + r,
                top,
                right - r,
                top,
                right,
                top,
                right,
                top + r,
                right,
                bottom - r,
                right,
                bottom,
                right - r,
                bottom,
                left + r,
                bottom,
                left,
                bottom,
                left,
                bottom - r,
                left,
                top + r,
                left,
                top,
                smooth=True,
                fill=RED,
                outline="",
                tags="badge",
            )
            self.header.create_text(
                pos,
                (top + bottom) / 2,
                text=date.today().strftime("%d.%m"),
                fill="white",
                font=self.bold,
                anchor="center",
                tags="date",
            )
        self.scroll_x(*self.body.xview())
        self.scroll_y(*self.body.yview())

    def draw_names(self, names):
        l = self.labels
        for idx, (t, d) in enumerate(self.rows):
            key = t[0]
            y = (idx + 0.5) * self.rh
            x = self.indent(d)
            group = key in self.app.parents
            if key == self.app.selected():
                l.create_rectangle(
                    0,
                    y - self.rh / 2 + 1,
                    self.left - 1,
                    y + self.rh / 2,
                    fill="#dcecff",
                    outline="",
                )
            if group:
                l.create_rectangle(
                    x, y - 8, x + 16, y + 8, outline="#76849b", fill="white"
                )
                l.create_text(
                    x + 8,
                    y,
                    text="−" if key in self.app.opened else "+",
                    font=self.bold,
                )
            if d:
                l.create_line(
                    x - 10, y - self.rh / 2, x - 10, y, x - 2, y, fill="#aebbc9"
                )
            if key in self.app.warnings and key not in self.app.opened:
                l.create_text(
                    self.left - 16,
                    y,
                    text="⚠",
                    fill="#cf6400",
                    font=("Segoe UI", 14, "bold"),
                )
            width = self.left - x - 52
            inline = self.compact and not group
            if inline:
                name = fit(names[t[2]], self.small, width * 0.44)
                width -= self.small.measure(name) + 8
            label = fit(t[1], self.bold, width)
            l.create_text(
                x + 23,
                y if group or inline else y - 9,
                anchor="w",
                text=label,
                font=self.bold,
                fill=NAVY,
            )
            if inline:
                l.create_text(
                    self.left - 9,
                    y,
                    anchor="e",
                    text=name,
                    font=self.small,
                    fill="#50627a",
                )
            elif not group:
                l.create_text(
                    x + 23,
                    y + 10,
                    anchor="w",
                    text=fit(names[t[2]], self.small, self.left - x - 28),
                    font=self.small,
                    fill="#50627a",
                )
