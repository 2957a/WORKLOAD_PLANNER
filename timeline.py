"""Шкала времени с закреплёнными заголовками и названиями строк."""

import tkinter as tk
from tkinter import ttk, font
from datetime import date, timedelta
from date_picker import MONTHS, display

NAVY = "#192536"
GOLD = "#ffc328"
LINE = "#d8e0ea"
GROUP = "#273c58"
BLUE = "#2177df"
ORANGE = "#f28718"
RED = "#d93638"
SCALES = {"Месяц": 1, "Квартал": 3, "Полугодие": 6, "Год": 12}
PROJECT = "Весь проект"
DAY = timedelta(days=1)


def shift(d, n):
    year, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(year, m + 1, 1)


def period(anchor, scale):
    n = SCALES[scale]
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


class Grid:
    def __init__(self, parent, app, load=False):
        self.app = app
        self.load = load
        self.frame = ttk.Frame(parent)
        parent.add(self.frame, text="Загрузка" if load else "Диаграмма Ганта")
        self.reg = font.Font(family="Segoe UI", size=10)
        self.bold = font.Font(family="Segoe UI", size=10, weight="bold")
        self.small = font.Font(family="Segoe UI", size=9)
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
            button("+ Задача", lambda: app.edit_task(None), 10, True)
            button("Изменить", lambda: app.act(app.edit_task), 9)
            button("Удалить", lambda: app.act(app.delete_task), 8)
            button("⊟ Свернуть всё", lambda: app.expand(False), 14)
            button("⊞ Развернуть всё", lambda: app.expand(True), 16)
        else:
            ttk.Label(bar, text="Загрузка за полную неделю", font=self.bold).pack(
                side="left"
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
        for color, text in entries + [(RED, "Сегодня")]:
            tk.Frame(legend, bg=color, width=19, height=3 if color == RED else 12).pack(
                side="left", padx=(8, 5)
            )
            ttk.Label(legend, text=text).pack(side="left", padx=(0, 12))
        box = ttk.Frame(self.frame)
        box.pack(fill="both", expand=True)
        box.columnconfigure(1, weight=1)
        box.rowconfigure(1, weight=1)

        def canvas(r, c):
            w = tk.Canvas(
                box,
                bg="white",
                highlightthickness=0,
                width=1 if c else self.left,
                height=1 if r else 62,
            )
            w.grid(row=r, column=c, sticky="nsew")
            return w

        self.corner = canvas(0, 0)
        self.header = canvas(0, 1)
        self.labels = canvas(1, 0)
        self.body = canvas(1, 1)
        self.body.bind("<Configure>", lambda e: app.queue_draw())
        self.sx = ttk.Scrollbar(box, orient="horizontal", command=self.body.xview)
        self.sy = ttk.Scrollbar(box, command=self.body.yview)
        self.sx.grid(row=2, column=1, sticky="ew")
        self.sy.grid(row=1, column=2, sticky="ns")
        self.captions = []
        self.rows = []
        self.body.configure(xscrollcommand=self.scroll_x, yscrollcommand=self.scroll_y)
        for w in [self.labels, self.body]:
            w.bind("<MouseWheel>", self.wheel)
            w.bind("<Button-4>", self.wheel)
            w.bind("<Button-5>", self.wheel)
            if not load:
                w.bind("<Button-1>", self.select)
                w.bind("<Double-1>", self.edit)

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
        self.body.delete("hint")

    def scroll_x(self, a, b):
        self.sx.set(a, b)
        self.header.xview_moveto(a)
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
        span = (last - first).days
        step = 1 if daily else 7
        width = max(
            c.winfo_width(), span * (28 if daily else (48 if self.load else 29) / 7)
        )
        if self.app.scale.get() == PROJECT and not self.load:
            width = max(1, c.winfo_width())
        self.unit = width / span
        height = max(count * self.rh, c.winfo_height())
        c.configure(scrollregion=(0, 0, width, height))
        h.configure(scrollregion=(0, 0, width, 62))
        l.configure(scrollregion=(0, 0, self.left, height))
        if reset:
            c.xview_moveto(0)
        for w, wide in ((self.corner, self.left), (h, width)):
            w.create_rectangle(0, 0, wide, 62, fill="#eff3f8", outline=LINE)
        self.corner.create_text(
            13,
            30,
            anchor="w",
            text="Сотрудник" if self.load else "Задача / Исполнитель",
            font=self.bold,
            fill=NAVY,
        )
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
                c.create_rectangle(x, 0, end, height, fill="#f3f6fa", outline="")
            if day <= today < day + DAY * step:
                h.create_rectangle(x, 30, end, 62, fill="#fff0b3", outline="")
            h.create_line(x, 30, x, 62, fill=LINE)
            c.create_line(x, 0, x, height, fill=LINE)
            h.create_text(
                (x + end) / 2,
                40,
                text=day.day if daily else day.isocalendar().week,
                font=self.small,
                fill=NAVY,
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
            self.header.create_line(x, 53, x, 62, fill=RED, width=3)
            if not self.load:
                pos = max(
                    23, min(x, float(self.header.cget("scrollregion").split()[2]) - 23)
                )
                self.header.create_rectangle(
                    pos - 22, 48, pos + 22, 62, fill=RED, outline=""
                )
                self.header.create_text(
                    pos,
                    56,
                    text=date.today().strftime("%d.%m"),
                    fill="white",
                    font=("Segoe UI", 8, "bold"),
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
            label = fit(t[1], self.bold, self.left - x - 52)
            l.create_text(
                x + 23,
                y if group else y - 9,
                anchor="w",
                text=label,
                font=self.bold,
                fill=NAVY,
            )
            if not group:
                l.create_text(
                    x + 23,
                    y + 10,
                    anchor="w",
                    text=fit(names[t[2]], self.small, self.left - x - 28),
                    font=self.small,
                    fill="#50627a",
                )
