"""Выбор одной типовой задачи или состава базового проекта."""

import tkinter as tk
from tkinter import ttk
from date_picker import display
import templates as tpl
import timeline as tl


def pick(owner, choices, selected, apply, *, start=None):
    multi = start is not None
    win = tk.Toplevel(owner)
    win.title("Шаблон проекта • Базовый проект" if multi else "Выбор типовой задачи")
    win.transient(owner)
    win.geometry(
        f"{min(1050,win.winfo_screenwidth()-60)}x{min(700,win.winfo_screenheight()-100)}"
    )
    win.minsize(630, 360)
    win.grab_set()

    def close(event=None):
        win.destroy()
        owner.grab_set()

    win.protocol("WM_DELETE_WINDOW", close)
    win.bind("<Escape>", close)
    body = ttk.Frame(win, padding=14)
    body.pack(fill="both", expand=True)
    top = ttk.Frame(body)
    top.pack(fill="x", pady=(0, 10))
    ttk.Label(top, text="Найти по №, названию или категории").pack(side="left")
    query = tk.StringVar(win)
    search = ttk.Entry(top, textvariable=query, width=30)
    search.pack(side="left", padx=8)
    search.focus_set()
    status = ttk.Label(body, wraplength=595, justify="left")
    status.pack(side="bottom", anchor="w", pady=6)
    footer = ttk.Frame(body)
    footer.pack(side="bottom", fill="x", pady=(10, 0))
    ttk.Button(footer, text="Отмена", command=close).pack(side="left")

    def confirm(event=None):
        if not ok.instate(["disabled"]):
            result = (
                [choices[k] for k in choices if k in checked]
                if multi
                else current.get()
            )
            close()
            apply(result)

    ok = ttk.Button(
        footer,
        text="Применить" if multi else "Выбрать",
        style="Gold.TButton",
        command=confirm,
    )
    ok.pack(side="right")
    win.bind("<Return>", confirm)
    canvas = tk.Canvas(
        body,
        highlightthickness=1,
        highlightbackground=tl.LINE,
        bg="white",
        yscrollincrement=18,
    )
    scroll = ttk.Scrollbar(body, command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    canvas.pack(fill="both", expand=True)
    frame = tk.Frame(canvas, bg="white")
    frame.columnconfigure(1, weight=1)
    window = canvas.create_window(0, 0, anchor="nw", window=frame)
    frame.bind(
        "<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
    )

    def size(e):
        canvas.itemconfigure(window, width=e.width - 2)
        for row in rows.values():
            row[1].configure(wraplength=max(180, e.width - 350))

    canvas.bind("<Configure>", size)
    win.bind(
        "<MouseWheel>", lambda e: canvas.yview_scroll(-3 if e.delta > 0 else 3, "units")
    )
    win.bind("<Button-4>", lambda e: canvas.yview_scroll(-3, "units"))
    win.bind("<Button-5>", lambda e: canvas.yview_scroll(3, "units"))
    current = tk.StringVar(win, value="" if multi else selected)
    checked = {k for k, t in choices.items() if multi and t in selected}
    rows = {}

    def refresh(*args):
        dates = {}
        valid = True
        if multi:
            steps = [t for k, t in choices.items() if k in checked]
            try:
                dates = {
                    t.id: f"{display(a)} — {display(b)}"
                    for t, a, b in tpl.schedule(start, steps)
                }
                info = f"Выбрано {len(steps)} из {len(choices)}  •  {sum(t.days for t in steps)} раб. дн.  •  {sum(t.total for t in steps):g} ч"
                valid = bool(steps)
            except ValueError as exc:
                info = str(exc)
                valid = False
        else:
            info = "Двойной щелчок по названию выбирает задачу."
        pattern = query.get().strip().casefold()
        visible = []
        for key, (btn, label, meta) in rows.items():
            t = choices[key]
            if pattern not in " ".join(key.split()).casefold():
                for widget in (btn, label, meta):
                    widget.grid_remove()
                continue
            visible.append(key)
            on = key in checked if multi else key == current.get()
            bg = "#e3efff" if on else ("white" if len(visible) % 2 else "#f3f6fa")
            for widget in (btn, label, meta):
                widget.configure(bg=bg)
                widget.grid()
            btn.configure(text=("✓ " if on else "  ") + (str(t.id) if t else "—"))
            if t:
                meta.configure(
                    text=dates.get(t.id, f"{t.days} раб. дн.   ·   {t.total:g} ч")
                )
        if not multi:
            valid = current.get() in visible
        status.configure(text=info if visible else "Совпадений нет. Измените запрос.")
        ok.configure(state="normal" if valid else "disabled")

    def select(k):
        if multi:
            checked.symmetric_difference_update([k])
        else:
            current.set(k)
        refresh()

    def set_all(state):
        checked.clear()
        if state:
            checked.update(choices)
        refresh()

    if multi:

        def clear():
            close()
            apply([])

        ttk.Button(footer, text="Без шаблона", command=clear).pack(side="left", padx=6)
        ttk.Button(top, text="Выбрать все", command=lambda: set_all(True)).pack(
            side="left"
        )
        ttk.Button(top, text="Снять все", command=lambda: set_all(False)).pack(
            side="left", padx=5
        )
        ttk.Label(footer, text="По номерам, с понедельника по пятницу").pack(
            side="left", padx=8
        )
    for i, (key, t) in enumerate(choices.items()):
        title = " ".join(t.name.split()) if t else key
        if key.startswith(tpl.SAVED) and t:
            title = tpl.SAVED + " — " + title
        if t and t.category:
            title += "  ·  " + t.category
        btn = tk.Button(
            frame,
            command=lambda k=key: select(k),
            relief="flat",
            width=6,
            fg=tl.NAVY,
            cursor="hand2",
        )
        label = tk.Label(
            frame,
            text=title,
            fg=tl.NAVY,
            anchor="w",
            justify="left",
            wraplength=600,
            pady=10,
            padx=10,
            cursor="hand2",
        )
        meta = tk.Label(frame, fg="#385776", width=25, cursor="hand2")
        rows[key] = (btn, label, meta)
        for col, widget in enumerate(rows[key]):
            widget.grid(row=i, column=col, sticky="nsew", pady=(0, 1))
            if col:
                widget.bind("<Button-1>", lambda e, k=key: select(k))
                if not multi:
                    widget.bind("<Double-1>", confirm)

    def filter_rows(*args):
        refresh()
        canvas.yview_moveto(0)

    query.trace_add("write", filter_rows)
    refresh()
    win.update_idletasks()
    if not multi and selected in rows:
        canvas.yview_moveto(
            max(0, rows[selected][0].winfo_y() - 45) / max(1, frame.winfo_height())
        )
