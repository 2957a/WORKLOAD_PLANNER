"""Проверка окна на временной базе. Запускать в графическом сеансе."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import planner


def main():
    with TemporaryDirectory() as tmp, closing(
        planner.connect(Path(tmp) / "test.sqlite3")
    ) as db:
        layout = Path(tmp) / "interface.json"
        layout.write_text("invalid", encoding="utf-8")
        app = planner.App(db, layout)
        try:
            db.executescript("""
                INSERT INTO employees VALUES(1,'Тест',40);
                INSERT INTO tasks VALUES(1,'Проверка',1,NULL,'2026-01-05','2026-01-07',40);
            """)
            errors = []
            app.report_callback_exception = lambda exc, value, tb: errors.append(value)
            app.anchor = planner.D(2026, 1, 5)
            app.year.set("2026")
            app.refresh()
            app.update()
            assert app.winfo_viewable() and len(app.tabs.tabs()) == 5
            assert len(app.tt.get_children()) == 1
            labels = [
                app.load.itemcget(i, "text")
                for i in app.load.find_all()
                if app.load.type(i) == "text"
            ]
            assert labels.count("60%") == 2
            app.chart.compare.set(True)
            app.chart.labels.event_generate("<ButtonRelease-1>", x=75, y=10)
            app.update()
            assert app.chart.card.winfo_ismapped()
            app.chart.action.invoke()
            app.update()
            form = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            fields = [
                w for w in form.winfo_children() if isinstance(w, planner.ttk.Entry)
            ]
            for field, value in zip(
                fields, ["06.01.2026", "09.01.2026", "70", "12,5", "Контроль"]
            ):
                field.delete(0, "end")
                field.insert(0, value)
            next(
                w
                for w in form.winfo_children()
                if isinstance(w, planner.ttk.Button) and w["text"] == "Сохранить"
            ).invoke()
            app.update()
            assert app.records[1].progress == 100 and app.records[1].spent == 12.5
            assert app.gantt.find_withtag("late") and app.gantt.find_withtag("actual")
            assert "+2 кал." in app.chart.details.get("1.0", "end")
            app.chart.compare.set(False)
            app.chart.show_card.set(False)
            app.redraw()
            app.edit_employee(1)
            app.update()
            form = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            entries = [
                w for w in form.winfo_children() if isinstance(w, planner.ttk.Entry)
            ]
            entries[1].delete(0, "end")
            entries[1].insert(0, "37,5")
            next(
                w for w in form.winfo_children() if isinstance(w, planner.ttk.Button)
            ).invoke()
            app.update()
            assert planner.snapshot(db)[0][0][2] == 37.5
            app.edit_template(None)
            app.update()
            form = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            fields = {
                w.grid_info()["row"]: w
                for w in form.winfo_children()
                if isinstance(w, planner.ttk.Entry)
            }
            palette = next(
                w for w in form.winfo_children() if isinstance(w, planner.ttk.Frame)
            )
            swatches = [
                w for w in palette.winfo_children() if isinstance(w, planner.tk.Button)
            ]
            swatches[2].invoke()
            fields[0].insert(0, "Разработка")
            fields[1].insert(0, "Проект")
            next(
                w
                for w in form.winfo_children()
                if isinstance(w, planner.ttk.Button) and w.cget("text") == "Сохранить"
            ).invoke()
            app.update()
            view = app.catalog_view
            assert app.template_table.item("1", "image")
            view.sort_by("total")
            view.sort_by("total")
            assert view.reverse
            for box in view.filters:
                box.current(1)
            view.draw()
            assert app.template_table.get_children() == ("1",)
            view.clear()
            app.search.set("ПРОЕКТ")
            assert len(app.template_table.get_children()) == 1
            app.search.set("Другой")
            assert not app.template_table.get_children()
            app.search.set("")
            app.preview_project()
            app.update()
            preview = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            bar = next(
                w for w in preview.winfo_children() if isinstance(w, planner.ttk.Frame)
            )
            add = next(
                w
                for w in bar.winfo_children()
                if isinstance(w, planner.ttk.Button)
                and w.cget("text") == "Добавить этап"
            )
            add.invoke()
            add.invoke()
            assert (
                len(
                    next(
                        w
                        for w in preview.winfo_children()
                        if isinstance(w, planner.ttk.Treeview)
                    ).get_children()
                )
                == 2
            )
            preview.destroy()
            app.edit_task(None)
            app.update()
            form = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            fields = {
                w.grid_info()["row"]: w
                for w in form.winfo_children()
                if isinstance(w, planner.ttk.Entry)
            }

            def descendants(root):
                for child in root.winfo_children():
                    yield child
                    yield from descendants(child)

            def press(root, text):
                next(
                    w
                    for w in descendants(root)
                    if isinstance(w, (planner.tk.Button, planner.ttk.Button))
                    and w["text"].strip() == text
                ).invoke()
                app.update()
                assert not errors, errors

            assert app.template_table.set("1", "id") == "1"
            press(form, "Выбрать…")
            press(form, "1")
            press(form, "Выбрать")
            fields[3].current(1)
            fields[3].event_generate("<<ComboboxSelected>>")
            app.update()
            assert fields[1].get() == "Разработка"
            assert fields[5].get() == "05.01.2026"
            assert fields[8].get() == "09.01.2026"
            fields[6].delete(0, "end")
            fields[6].insert(0, "2")
            assert fields[8].get() == "16.01.2026"
            buttons = [
                w for w in form.winfo_children() if isinstance(w, planner.ttk.Button)
            ]
            next(w for w in buttons if w.grid_info()["row"] == 8).invoke()
            app.update()
            cal = next(
                w for w in form.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )

            def click(label):
                next(
                    w
                    for w in cal.winfo_children()
                    if isinstance(w, (planner.tk.Button, planner.ttk.Button))
                    and str(w.cget("text")) == label
                ).invoke()
                app.update()

            click("▶")
            click("◀")
            click("12")
            assert fields[8].get() == "12.01.2026" and not fields[6].get()
            from unittest.mock import patch

            with patch.object(
                planner.messagebox, "askyesno", return_value=True
            ) as confirm:
                next(w for w in buttons if w.cget("text") == "Сохранить").invoke()
                confirm.assert_called_once()
            app.update()
            assert planner.tpl.norm(db, 2).days == 5
            assert planner.tpl.task_color(db, 2) == planner.tl.PALETTE[2]
            assert str(app.year_box.cget("justify")) == "center"
            assert app.tt.item("2", "values")[3] == "12.01.2026"
            assert len(app.chart.rows) == 2 and 1 in app.warnings
            app.update()
            assert len(app.gantt.find_withtag("outside")) == 1
            assert app.gantt.find_withtag("hatch")
            assert any(
                app.gantt.itemcget(i, "fill") == planner.tl.PALETTE[2]
                for i in app.gantt.find_withtag("plan")
            )
            assert any("Норматив" in msg for msg in app.hints.values())
            # Нативное меню Windows блокирует поток до щелчка пользователя.
            with patch.object(planner.tk.Menu, "tk_popup") as popup:
                app.chart.labels.event_generate("<Button-3>", x=75, y=app.chart.rh + 5)
                app.update()
                popup.assert_called_once()
            menu = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Menu)
            )
            menu.invoke(0)
            menu.destroy()
            app.update()
            form = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            fields = {
                w.grid_info()["row"]: w
                for w in form.winfo_children()
                if isinstance(w, planner.ttk.Entry)
            }
            assert fields[4].get() == "2 — Разработка"
            assert fields[5].get() == "05.01.2026"
            fields[3].set("ПРОВ")
            assert fields[3]["values"] == ("1 — Проверка",) and not fields[4].get()
            fields[3].current(0)
            assert fields[4].get() == planner.DIRECT and fields[5].get() == "13.01.2026"
            form.destroy()
            app.compact.set(True)
            app.redraw()
            app.update()
            assert app.chart.rh < 43
            app.gantt.event_generate("<Motion>", x=60, y=32)
            app.update()
            assert app.gantt.find_withtag("hover")
            app.compact.set(False)
            app.chart.filter_button.invoke()
            app.update()
            dialog = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            next(
                w
                for w in dialog.winfo_children()
                if isinstance(w, planner.ttk.Checkbutton)
            ).invoke()
            next(
                w
                for w in dialog.winfo_children()
                if isinstance(w, planner.ttk.Button) and w.cget("text") == "Применить"
            ).invoke()
            assert app.filters.get("late")
            app.filters.clear()
            assert len(app.chart.rows) == 2 and app.tt.item("1", "open")
            app.refresh()
            app.update()
            assert len(app.chart.rows) == 2
            app.tt.selection_set("1")
            app.scale.set(planner.tl.PROJECT)
            app.redraw(True)
            app.update()
            assert app.gantt.find_withtag("caption")
            app.chart.compare.set(True)
            for compact in (True, False):
                app.compact.set(compact)
                app.redraw()
                app.update()
                assert app.chart.key.winfo_ismapped()
                assert not app.chart.legend_items.winfo_ismapped()
                assert any(
                    app.gantt.itemcget(i, "text")
                    for i in app.gantt.find_withtag("caption")
                )
            app.chart.compare.set(False)
            app.scale.set("Год")
            app.redraw(True)
            app.update()
            app.gantt.xview_moveto(0.3)
            app.update()
            assert abs(app.chart.header.canvasx(0) - app.gantt.canvasx(0)) < 2
            app.expand(False)
            assert len(app.chart.rows) == 1
            app.expand(True)
            app.zoom(-1)
            app.move(-1)
            assert app.year.get() == "2025"
            app.today()
            app.update()
            assert app.gantt.find_withtag("today")
            db.executemany(
                "INSERT INTO tasks(name,employee,start,finish,hours) VALUES(?,1,'2026-01-05','2026-01-07',1)",
                [(f"Строка {i}",) for i in range(35)],
            )
            db.commit()
            app.refresh()
            app.update()
            app.gantt.yview_moveto(0.5)
            app.update()
            assert app.gantt.canvasy(0) > 0
            assert abs(app.chart.labels.canvasy(0) - app.gantt.canvasy(0)) < 2
            app.tabs.select(app.capacity.frame)
            app.update()
            app.scale.set("Месяц")
            app.redraw(True)
            app.update()
            assert app.capacity.header.find_all()
            app.tabs.select(app.capacity.frame)
            app.scale.set("Месяц")
            app.anchor = planner.D(2026, 1, 1)
            app.redraw(True)
            app.update()
            col = app.weeks.index(planner.D(2026, 1, 5))
            app.load.event_generate(
                "<ButtonRelease-1>", x=int((col + 0.5) * app.capacity.col_width), y=8
            )
            app.update()
            form = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            body = form.winfo_children()[0]
            table = next(
                w for w in body.winfo_children() if isinstance(w, planner.ttk.Treeview)
            )
            assert table.get_children()
            key = table.selection()[0]
            button = next(
                w
                for frame in body.winfo_children()
                for w in frame.winfo_children()
                if isinstance(w, planner.ttk.Button)
                and w.cget("text") == "На диаграмму"
            )
            button.invoke()
            app.update()
            assert app.selected() == int(key) and app.tabs.index("current") == 3
            with db:
                for key, name in [(10, "Анализ"), (2, "Проверка")]:
                    db.execute(
                        "INSERT INTO task_templates VALUES(?,?,?,?,?,?,?,?)",
                        app.catalog[0]._replace(id=key, name=name),
                    )
            app.refresh()
            assert [t.id for t in app.catalog] == [1, 2, 10]
            before = planner.snapshot(db)
            app.edit_task(None, project_only=True)
            app.update()
            form = next(
                w for w in app.winfo_children() if isinstance(w, planner.tk.Toplevel)
            )
            form.grid_slaves(row=1, column=1)[0].insert(0, "Новый размер")
            press(form, "Выбрать шаблон")
            press(form, "✓ 2")
            press(form, "Применить")
            assert planner.snapshot(db) == before
            assert form.grid_slaves(row=6, column=1)[0].instate(["disabled"])
            press(form, "Сохранить")
            root, child, last = db.execute(
                "SELECT id,name,parent,finish FROM tasks ORDER BY id DESC LIMIT 3"
            ).fetchall()[::-1]
            assert (
                root[1] == "Новый размер"
                and child[2] == root[0]
                and last[2] == root[0]
                and child[3] < last[3] == root[3]
                and planner.tpl.norm(db, last[0]) == app.catalog[2]
            )
            assert planner.tpl.norm(db, child[0]) == app.catalog[0]
            app.template_table.column("name", width=515)
            app.layout.resize(app.chart, 380)
            app.tabs.select(1)
            app.chart.compare.set(True)
            app.update()
            assert not errors, errors
        finally:
            app.destroy()
        again = planner.App(db, layout)
        try:
            again.update()
            assert again.tabs.index("current") == 1
            assert again.chart.left == 380 and again.chart.compare.get()
            assert again.template_table.column("name", "width") == 515
            again.layout.reset()
            assert again.template_table.column("name", "width") == 410
        finally:
            again.destroy()
    print("GUI OK")


if __name__ == "__main__":
    main()
