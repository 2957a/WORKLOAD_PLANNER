"""Проверка HTML с реальным DesktopAPI на временной SQLite. Требует Playwright и Chromium."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import sys
from playwright.sync_api import sync_playwright
from web_frontend import DesktopAPI
from version import VERSION


def verify(path, source):
    if source:
        shutil.copyfile(source, path)
    api = DesktopAPI(path, None, VERSION)
    assert api.save_employee(None, "Инженер Тест", "40") is None
    if not api.load()["catalog"]:
        for i in range(1, 5):
            assert (
                api.save_template(
                    None,
                    "Этап " + str(i),
                    "Общие",
                    "2",
                    "Рабочие дни",
                    "30",
                    "",
                    "#2177df",
                )
                is None
            )
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        p = browser.new_page(
            viewport={"width": 1440, "height": 920}, locale="ru-RU", timezone_id="Asia/Yekaterinburg"
        )
        p.set_default_timeout(3000)
        errors = []
        p.clock.set_fixed_time("2027-01-01T22:00:00Z")
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("console", lambda msg: print(msg.text) if msg.type == "error" else None)
        p.on("dialog", lambda dialog: dialog.accept())
        for name in [
            "load",
            "ready",
            "save_project_template",
            "save_fund",
            "save_activities",
            "set_routine_mode",
            "save_line",
            "create_project",
            "save_task",
            "update_requested",
        ]:
            p.expose_function(
                name,
                (
                    (lambda: json.loads(json.dumps(api.load())))
                    if name == "load"
                    else getattr(api, name)
                ),
            )
        from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
        from threading import Thread
        from functools import partial

        with ThreadingHTTPServer(
            ("127.0.0.1", 0),
            partial(
                SimpleHTTPRequestHandler, directory=str(Path(__file__).parent / "webui")
            ),
        ) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                p.goto("http://127.0.0.1:%s/planner.html" % server.server_port)
            finally:
                server.shutdown()
        p.evaluate(
            """()=>{window.pywebview={api:{load,ready,set_routine_mode,save_activities,save_fund,save_line,save_project_template,create_project,save_task,update_requested:window.update_requested}};dispatchEvent(new Event('pywebviewready'))}"""
        )
        p.wait_for_timeout(450)
        assert not errors, errors
        assert VERSION in p.inner_text("footer")
        p.get_by_role("button", name="Управление данными").click()
        assert p.locator("dialog [data-action]").count() == 3
        assert p.locator("dialog [data-exchange]").count() == 2
        p.get_by_role("button", name="Закрыть", exact=True).click()

        def click(t):
            p.get_by_role("button", name=t, exact=True).first.click()

        def saved():
            p.wait_for_timeout(450)
            assert not p.locator("dialog").is_visible(), (
                p.inner_text("dialog [role=status]"),
                errors,
            )

        def drag():
            box = p.locator(".pan").bounding_box()
            x = box["x"] + box["width"] * 0.78
            y = box["y"] + min(94, box["height"] * 0.5)
            before = p.eval_on_selector(".pan", "e=>e.scrollLeft")
            p.mouse.move(x, y)
            p.mouse.down()
            p.mouse.move(x - 125, y, steps=8)
            p.mouse.up()
            p.wait_for_timeout(80)
            after = p.eval_on_selector(".pan", "e=>e.scrollLeft")
            assert after > before + 100, (before, after, errors)
            slider = p.locator("#timeRange")
            box = slider.bounding_box()
            fraction = p.eval_on_selector("#timeRange", "e=>e.value/e.max")
            p.mouse.move(
                box["x"] + 8 + fraction * (box["width"] - 16),
                box["y"] + box["height"] / 2,
            )
            p.mouse.down()
            p.mouse.move(
                box["x"] + box["width"] * (fraction - 0.06),
                box["y"] + box["height"] / 2,
                steps=6,
            )
            p.mouse.up()
            assert p.eval_on_selector(".pan", "e=>e.scrollLeft") < after - 10
            slider.focus()
            slider.press("ArrowLeft")
            p.wait_for_timeout(60)
            assert p.eval_on_selector(".pan", "e=>e.scrollLeft") < after

        assert "Сохранить как" not in p.inner_text("section")
        assert p.locator("nav button").all_text_contents()[1:3] == [
            "Справочник задач", "Справочник проектов"
        ]
        click("Справочник задач")
        assert p.locator("th").all_text_contents()[2:4] == ["Цвет", "Категория"]
        p.locator(".colorSample").first.click()
        click("Редактировать")
        color = p.locator('dialog input[type="color"]')
        assert color.input_value() == api.load()["catalog"][0]["color"].lower()
        assert color.bounding_box()["height"] >= 36
        click("Отмена")
        click("Справочник проектов")
        click("Линейки продукции")
        p.fill("[name=title]", "Линейка тест")
        click("Сохранить")
        saved()
        click("+ Добавить проект")
        p.fill("[name=title]", "Размер А")
        p.locator(".checklist input").nth(0).check()
        p.locator(".checklist input").nth(2).check()
        click("Сохранить")
        saved()
        p.locator("tbody tr").last.get_by_text("Изменить").click()
        p.fill("[name=title]", "Размер Б")
        click("Сохранить")
        saved()
        assert api.load()["projects"][-1]["name"] == "Размер Б"
        p.locator("tbody tr").last.get_by_text("Создать проект").click()
        p.select_option("[name=line]", label="Линейка тест")
        p.fill("[name=title]", "Проект проверки")
        click("Сохранить")
        saved()
        root, *children = api.load()["tasks"][-3:]
        assert api.load()["assignments"][root[0]]
        assert all(t[3] == root[0] for t in children)
        click("Задачи")
        p.locator("tbody tr").filter(has_text="Проект проверки").first.click()
        click("Сохранить как типовой проект")
        assert p.locator(".checklist input:checked").count() == 2
        click("Сохранить")
        saved()
        assert api.load()["projects"][-1]["name"] == "Проект проверки"
        click("Диаграмма Ганта")
        click("Сегодня")
        click("Проекты")
        project_row = p.locator(".dg td.name").filter(has_text="Проект проверки").first
        child_row = p.locator(f'.dg [data-row="{p.evaluate("id=>rowIds.indexOf(id)", children[0][0])}"]')
        assert not child_row.count()
        project_row.click()
        assert child_row.count(), (errors, p.evaluate("({closed,filter,sel})"))
        project_row.click()
        assert not child_row.count()
        assert p.inner_text(".axis .today b") == p.evaluate(
            "new Date().toLocaleDateString('ru',{day:'numeric',month:'numeric'})"
        )
        drag()
        click("+ Задача")
        p.locator("#norms button").nth(1).click()
        p.select_option("[name=root]", str(root[0]))
        assert color.bounding_box()["height"] >= 36
        p.fill("[name=count]", "2")
        p.fill("[name=hours]", "17,5")
        click("Сохранить")
        saved()
        assert api.load()["tasks"][-1][6] == 17.5
        click("Загрузка")
        click("Сегодня")
        assert p.evaluate("isoDate(localDay())") == "2027-01-02"
        assert p.locator("th.current").count() == 1
        assert "Нужно за 2027" in p.inner_text("#summary")
        click("Численность")
        assert "Линейка тест" in p.inner_text("#staffLines"), p.inner_text("#staffForm")
        p.locator("#staffForm summary").click()
        p.fill("[name=routine]", "8")
        assert "Нет доступных" in p.inner_text("#staffTotal")
        p.fill("[name=routine]", "1,5")
        click("Применить и сохранить на год")
        saved()
        assert api.load()["funds"][2027]["routine"] == 1.5
        click("Численность")
        assert p.locator("[name=routine]").input_value() == "1.5"
        p.select_option("[name=annualYear]", "2028")
        assert p.locator("[name=routine]").input_value() == ""
        click("Закрыть")
        click("Внепроектная занятость")
        click("+ Добавить активность")
        p.fill("[name=title]", "Совещание")
        p.fill("[name=low]", "30")
        p.fill("[name=high]", "60")
        p.select_option("[name=period]", label="Неделя")
        click("Сохранить")
        saved()
        assert "0,15" in p.inner_text(".activities")
        click("Загрузка")
        click("Численность")
        assert p.locator("[name=routine]").is_disabled()
        assert p.locator("[name=routine]").input_value() == "0,15"
        click("Закрыть")
        click("Внепроектная занятость")
        click("Удалить")
        p.wait_for_timeout(450)
        assert api.load()["funds"][2027]["routine"] == 1.5
        click("Загрузка")
        assert "Резерв" in p.inner_text("#summary")
        drag()
        # Дробные суммы из отчёта за сентябрь. Синтетические данные только в окне.
        p.evaluate("""() => {
            names.splice(0,names.length,'Тестер 1','Тестер 2','Тестер 3')
            employees=names.map((n,i)=>[i+1,n,40])
            hoursByDay.clear()
            for(let d=1;d<=30;d++) {
              const t=Date.UTC(2026,8,d)
              if(new Date(t).getUTCDay()%6)hoursByDay.set(t,[d<=29?13.6:0,d<=28?5.16:0,0])
            }
            month=8;scale=0
        }""")
        click("Отчёт")
        assert p.locator("#rSummary strong").all_text_contents() == [
            "388,8 ч", "528 ч", "73,6%", "117,6 ч", "256,8 ч"
        ]
        assert p.locator("dialog").evaluate("el=>el.scrollWidth<=el.clientWidth")
        p.locator("#reportForm button[aria-label]").click()
        p.evaluate("refreshDatabase()")
        click("Heatmap")
        drag()
        click("Графики")
        drag()
        assert p.locator("#chartPan rect").count()
        p.select_option(".ghead select", "0")
        assert "Норма" in p.inner_text(".ghead")
        p.check("#includeRoutine")
        p.wait_for_function("includeRoutine === true")
        assert DesktopAPI(path, None, VERSION).load()["includeRoutine"]
        p.evaluate("annualFunds = new Proxy({}, {get:()=>({routine:1.6})});draw()")
        assert p.locator('#chartPan rect[fill="#f3b44c"]').count()
        p.uncheck("#includeRoutine")
        p.wait_for_function("includeRoutine === false")
        assert not api.load()["includeRoutine"]
        assert not p.locator('#chartPan rect[fill="#f3b44c"]').count()
        assert not errors, errors
        click("Задачи")
        click("Создать")
        p.locator('[data-create-kind="common"]').click()
        p.select_option("[name=line]", label="Линейка тест")
        p.fill("[name=title]", "Общая проверка")
        p.fill("[name=start]", root[4])
        p.fill("[name=finish]", root[5])
        click("Сохранить")
        saved()
        assert api.load()["common"]
        click("Развернуть")
        assert "Общая проверка" in p.inner_text("tbody")
        p.locator("tbody tr").filter(has_text="Общие задачи линейки").first.click()
        assert "Общая проверка" not in p.inner_text("tbody")
        click("Диаграмма Ганта")
        click("Развернуть")
        assert "Общая проверка" in p.inner_text("tbody")
        assert not errors, errors
        assert api.save_employee(None, "Другой исполнитель", "40") is None
        p.evaluate("refreshDatabase()")
        click("Фильтры")
        click("Другой исполнитель")
        click("Проекты")
        project_row.click()
        assert not child_row.count()
        assert "Скрыто фильтром" in p.inner_text("tbody")
        click("Показать все задачи")
        assert child_row.count()
        assert not p.locator(".filtered-tasks").count()
        click("Свернуть")
        p.locator(".dg td.name").filter(has_text="Линейка тест").first.click()
        project_row.locator("svg").click()
        assert child_row.count()
        project_row.locator("svg").click()
        assert not child_row.count()
        p.locator(".dg .track .bar").filter(has_text="Проект проверки").first.click()
        assert child_row.count()
        assert not errors, errors
        assert api.save_line(None, "Вторая линейка") is None
        p.evaluate("refreshDatabase()")
        indicator = p.locator("article button.filters-active")
        reset = p.get_by_role("button", name="Сбросить все фильтры", exact=True)
        assert not indicator.count()
        p.get_by_label("Линейка продукции", exact=True).select_option(label="Линейка тест")
        assert indicator.inner_text() == "Фильтры"
        reset.click()
        for tab in ("Диаграмма Ганта", "Задачи"):
            click("Фильтры")
            click("Другой исполнитель")
            assert indicator.inner_text() == "Другой исполнитель"
            assert indicator.evaluate("e=>getComputedStyle(e).backgroundColor") == "rgb(220, 236, 255)"
            lines = p.get_by_label("Линейка продукции", exact=True)
            lines.select_option(label="Линейка тест")
            assert "Вторая линейка" not in p.inner_text("tbody")
            assert not child_row.count()
            assert indicator.count() == 1
            click(tab)
            assert reset.evaluate("e=>getComputedStyle(e).backgroundColor") == "rgba(0, 0, 0, 0)"
            click("Сбросить все фильтры")
            assert lines.input_value() == "0"
            assert "Вторая линейка" in p.inner_text("tbody")
            click("Диаграмма Ганта")
            assert not indicator.count()
            assert child_row.count()
            assert not p.locator(".filtered-tasks").count()
        assert not errors, errors
        browser.close()
        print("Web UI OK")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        verify(Path(tmp) / "test.sqlite3", sys.argv[1] if len(sys.argv) > 1 else None)
