"""Календарь для полей ввода сроков."""

import datetime as dt
import tkinter as tk
from tkinter import ttk

MONTHS = "Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь".split()


def display(day):
    return f"{day.day:02}.{day.month:02}.{day.year:04}"


def parse(text):
    try:
        return dt.datetime.strptime(text.strip(), "%d.%m.%Y").date()
    except ValueError:
        raise ValueError("Введите существующую дату в формате ДД.ММ.ГГГГ.") from None


def popup(owner, button, variable):
    today = dt.date.today()
    try:
        selected = parse(variable.get())
    except ValueError:
        selected = None
    month = (selected or today).replace(day=1)
    win = tk.Toplevel(owner)
    win.withdraw()
    win.overrideredirect(True)
    win.transient(owner)
    win.configure(bg="white", highlightthickness=1, highlightbackground="#bcc8d5")

    def close(event=None):
        win.destroy()
        owner.grab_set()
        button.focus_set()

    def choose(day):
        variable.set(display(day))
        close()

    def draw(step=0):
        nonlocal month
        year, index = divmod(month.year * 12 + month.month - 1 + step, 12)
        if not 1 <= year <= 9999:
            return
        month = dt.date(year, index + 1, 1)
        for widget in win.winfo_children():
            widget.destroy()
        tk.Label(
            win,
            text=f"{MONTHS[index]} {year}",
            bg="white",
            font=("Segoe UI", 10, "bold"),
        ).grid(row=0, column=0, columnspan=5, sticky="w", padx=8, pady=8)
        for col, sign, delta in [(5, "◀", -1), (6, "▶", 1)]:
            ttk.Button(win, text=sign, width=3, command=lambda d=delta: draw(d)).grid(
                row=0, column=col
            )
        for col, name in enumerate("Пн Вт Ср Чт Пт Сб Вс".split()):
            tk.Label(win, text=name, bg="white", fg="#536176").grid(row=1, column=col)
        for i in range(42):
            try:
                day = month + dt.timedelta(days=i - month.weekday())
            except OverflowError:
                continue
            row, col = divmod(i, 7)
            fg = (
                "#99a2ae"
                if day.month != month.month
                else "#b63039" if col >= 5 else "#172333"
            )
            tk.Button(
                win,
                text=str(day.day),
                width=3,
                relief="flat",
                bd=0,
                pady=6,
                bg=(
                    "#066abe"
                    if day == selected
                    else "#d7edff" if day == today else "white"
                ),
                fg="white" if day == selected else fg,
                activebackground="#cee8ff",
                command=lambda d=day: choose(d),
            ).grid(row=row + 2, column=col, padx=2, pady=1)
        ttk.Button(win, text="Сегодня", command=lambda: choose(today)).grid(
            row=8, column=0, columnspan=7, pady=5
        )

    draw()
    win.update_idletasks()
    x = min(button.winfo_rootx(), win.winfo_screenwidth() - win.winfo_reqwidth())
    y = button.winfo_rooty() + button.winfo_height()
    if y + win.winfo_reqheight() > win.winfo_screenheight():
        y = button.winfo_rooty() - win.winfo_reqheight()
    win.geometry(f"+{max(0,x)}+{max(0,y)}")
    win.bind("<Escape>", close)

    def outside(event):
        if not (
            0 <= event.x_root - win.winfo_rootx() < win.winfo_width()
            and 0 <= event.y_root - win.winfo_rooty() < win.winfo_height()
        ):
            close()

    win.bind("<ButtonPress-1>", outside)
    win.deiconify()
    win.wait_visibility()
    win.grab_set()
    win.focus_set()
