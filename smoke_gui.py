"""Проверка окна на временной базе. Запускать в графическом сеансе."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import planner


def main():
    with TemporaryDirectory() as tmp, closing(
        planner.connect(Path(tmp) / "test.sqlite3")
    ) as db:
        app = planner.App(db)
        try:
            db.executescript("""
                INSERT INTO employees VALUES(1,'Тест',40);
                INSERT INTO tasks VALUES(1,'Проверка',1,NULL,'2026-01-05','2026-01-07',40);
            """)
            app.year.set("2026")
            app.refresh()
            app.update()
            assert app.winfo_viewable() and len(app.tabs.tabs()) == 4
            assert len(app.tt.get_children()) == 1
            labels = [
                app.load.itemcget(i, "text")
                for i in app.load.find_all()
                if app.load.type(i) == "text"
            ]
            assert labels.count("60%") == 2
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
            fields[0].insert(0, "Подзадача")
            fields[2].current(1)
            fields[2].event_generate("<<ComboboxSelected>>")
            app.update()
            assert fields[3].get() == "05.01.2026"
            buttons = [
                w for w in form.winfo_children() if isinstance(w, planner.ttk.Button)
            ]
            next(w for w in buttons if w.grid_info()["row"] == 4).invoke()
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
            assert fields[4].get() == "12.01.2026"
            from unittest.mock import patch

            with patch.object(
                planner.messagebox, "askyesno", return_value=True
            ) as confirm:
                next(w for w in buttons if w.cget("text") == "Сохранить").invoke()
                confirm.assert_called_once()
            app.update()
            assert app.tt.item("2", "values")[4] == "12.01.2026"
            assert len(app.gantt.find_withtag("outside")) == 1
        finally:
            app.destroy()
    print("Проверка окна пройдена")


if __name__ == "__main__":
    main()
