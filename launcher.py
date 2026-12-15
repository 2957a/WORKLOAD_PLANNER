"""Portable-лаунчер Workload Planner."""

import sys, json, logging, tempfile, threading, queue, webbrowser, zipfile, sqlite3
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
import github_client as github
import credentials, settings, updater
from version import VERSION

NAVY = "#192536"
GOLD = "#ffc328"


def installed():
    if not settings.FROZEN:
        return VERSION
    return json.loads((settings.HOME / updater.MANIFEST).read_text(encoding="utf-8"))[
        "version"
    ]


def update(row, token, cancel, notify):
    if not settings.FROZEN:
        raise updater.Problem("Для установки используйте portable-сборку Windows.")
    version = row["tag_name"].removeprefix("v")
    with tempfile.TemporaryDirectory(dir=settings.HOME, prefix=".update-") as tmp:
        folder = Path(tmp)
        archive = folder / "release.zip"
        checksum = github.download(row, token, archive, cancel, notify)
        notify("Проверяем SHA-256 и содержимое ZIP…")
        stage = folder / "App"
        updater.unpack(archive, checksum, stage, version)
        notify("Закройте открытые формы и подтвердите выход из программы.")
        updater.install(stage, version, cancel)


class Launcher(tk.Tk):
    def __init__(self, manual=False):
        super().__init__()
        self.title("Workload Planner • Обновления")
        self.resizable(False, False)
        self.configure(bg="white")
        self.option_add("*Font", "{Segoe UI} 10")
        self.events = queue.Queue()
        self.busy = False
        self.row = None
        self.auth = None
        prefs = settings.options()
        self.testing = tk.BooleanVar(value=prefs.get("testing", "-" in VERSION))
        self.always = tk.BooleanVar(value=prefs.get("always", False))
        self.portable = tk.BooleanVar(value=settings.data() != settings.LOCAL)
        self.manual = manual or self.always.get()
        self.status = tk.StringVar(value="Проверяем обновления…")
        self.account = tk.StringVar(value="GitHub")
        top = tk.Frame(self, bg=NAVY, padx=22, pady=14)
        top.pack(fill="x")
        self.logo = tk.PhotoImage(file=str(Path(__file__).with_name("bear.png")))
        factor = max(1, self.logo.width() // 70)
        self.logo = self.logo.subsample(factor)
        tk.Label(top, image=self.logo, bg=NAVY).pack(side="left")
        tk.Label(
            top,
            text="  WORKLOAD PLANNER",
            bg=NAVY,
            fg="white",
            font=("Segoe UI", 15, "bold"),
        ).pack(side="left")
        box = tk.Frame(self, bg="white", padx=22, pady=14)
        box.pack(fill="both")

        def line(text=None, var=None, bold=False):
            tk.Label(
                box,
                text=text,
                textvariable=var,
                bg="white",
                fg=NAVY,
                wraplength=550,
                justify="left",
                font=("Segoe UI", 11, "bold" if bold else "normal"),
            ).pack(anchor="w", pady=4)

        self.buttons = []

        def button(frame, title, command):
            b = ttk.Button(frame, text=title, command=command)
            b.pack(side="left", padx=(0, 7))
            self.buttons.append(b)
            return b

        def strip():
            frame = tk.Frame(box, bg="white")
            frame.pack(fill="x", pady=7)
            return frame

        self.version = installed()
        line("Установлена версия " + self.version, bold=True)
        line(var=self.status)
        self.notes = tk.Text(
            box,
            width=62,
            height=5,
            wrap="word",
            bg="#f1f5fa",
            fg=NAVY,
            relief="flat",
            padx=10,
            pady=8,
            state="disabled",
        )
        self.notes.pack(fill="x", pady=6)
        row = strip()
        button(row, "Проверить обновления", self.check)
        self.apply = button(row, "Обновить", self.install)
        self.stop = button(row, "Отменить", lambda: self.cancel.set())
        for title, var in [
            ("Получать тестовые версии Alpha и Beta", self.testing),
            ("Всегда показывать лаунчер", self.always),
            (
                "Использовать отдельную базу в папке Data рядом с лаунчером",
                self.portable,
            ),
        ]:
            control = tk.Checkbutton(
                box,
                text=title,
                variable=var,
                bg="white",
                activebackground="white",
                command=lambda v=var: self.preference(v),
            )
            control.pack(anchor="w")
            self.buttons.append(control)
        line(var=self.account, bold=True)
        row = strip()
        button(row, "Подключить GitHub", lambda: self.login(True))
        button(row, "Проверить авторизацию", lambda: self.login(False))
        button(row, "Отключить GitHub", self.logout)
        self.start = tk.Button(
            box,
            text="Запустить программу",
            bg=GOLD,
            fg=NAVY,
            relief="flat",
            font=("Segoe UI", 11, "bold"),
            pady=9,
            command=self.run_app,
        )
        self.start.pack(fill="x", pady=(12, 0))
        try:
            with settings.lock(settings.data() / "running.lock"):
                pass
        except BlockingIOError:
            self.start.configure(text="Вернуться в программу")
        except OSError:
            pass
        self.buttons.append(self.start)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(80, self.pump)
        if not self.manual:
            self.withdraw()
        self.check()

    def preference(self, var):
        try:
            if var == self.portable:
                # Переключение режима должно быть доступно даже если portable
                # каталог находится в Program Files или другой защищённой папке.
                # Блокируем пользовательский каталог, а не текущую Data-папку.
                with settings.lock(settings.LOCAL / "running.lock"):
                    if not messagebox.askyesno(
                        "Смена базы",
                        "Открывать другую базу при следующем запуске? Существующая база останется на месте. Данные не копируются.",
                    ):
                        var.set(not var.get())
                        return
                    flag = settings.HOME / "portable.flag"
                    if var.get():
                        flag.touch()
                    else:
                        flag.unlink(missing_ok=True)
                self.status.set(
                    "База данных • " + str(settings.data() / "planner.sqlite3")
                )
            else:
                settings.save(
                    {"testing": self.testing.get(), "always": self.always.get()}
                )
                if var == self.testing:
                    self.check()
        except OSError:
            var.set(not var.get())
            self.status.set("Закройте программу и проверьте доступ на запись к папке.")

    def controls(self, busy):
        self.busy = busy
        for button in self.buttons:
            button.configure(state="disabled" if busy else "normal")
        self.apply.configure(state="normal" if not busy and self.row else "disabled")
        self.stop.configure(state="normal" if busy else "disabled")

    def work(self, fn, done):
        self.cancel = threading.Event()
        self.controls(True)

        def worker():
            try:
                result = fn()
                self.events.put((done, result))
            except Exception as exc:
                logging.warning("Ошибка операции %s", type(exc).__name__)
                msg = "Не удалось выполнить операцию. Проверьте конфигурацию и доступ к GitHub."
                if isinstance(exc, updater.Problem):
                    msg = str(exc)
                elif isinstance(exc, PermissionError):
                    msg = "Нет прав записи. Переместите папку программы в «Загрузки»."
                elif isinstance(exc, zipfile.BadZipFile):
                    msg = "Повреждён ZIP-архив."
                elif isinstance(exc, sqlite3.Error):
                    msg = "Не удалось проверить резервную копию базы."
                self.events.put((self.error, msg))

        threading.Thread(target=worker, daemon=True).start()

    def pump(self):
        self.after(80, self.pump)
        while not self.events.empty():
            fn, arg = self.events.get()
            if fn not in (self.status.set, self.device):
                self.controls(False)
            fn(arg)
            if fn not in (self.status.set, self.device):
                break

    def error(self, msg):
        if (
            not self.manual
            and isinstance(msg, str)
            and msg.startswith(("Нет связи", "Сервис GitHub"))
        ):
            self.run_app()
            return
        self.status.set(msg)
        self.deiconify()

    def check(self):
        self.status.set("Проверяем обновления…")
        self.row = self.auth = None
        testing = self.testing.get()

        def check_release():
            try:
                token = credentials.read()
            except updater.Problem:
                token = None
            return github.releases(self.version, testing, token)

        self.work(check_release, self.checked)

    def checked(self, result):
        self.row, self.auth = result
        self.controls(False)
        if not self.row and not self.manual:
            self.run_app()
            return
        self.manual = True
        self.deiconify()
        self.status.set(
            "Доступна версия " + self.row["tag_name"]
            if self.row
            else "Новых версий нет."
        )
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert(
            "end",
            (
                (self.row.get("body") or "Описание отсутствует")[:5000]
                if self.row
                else "Можно запустить установленную версию."
            ),
        )
        self.notes.configure(state="disabled")

    def install(self):
        if messagebox.askyesno(
            "Обновление",
            "Скачать и установить обновление? Сохраните изменения в открытых окнах.",
        ):
            self.status.set("Скачиваем обновление…")
            self.work(
                lambda: update(
                    self.row,
                    self.auth,
                    self.cancel,
                    lambda text: self.events.put((self.status.set, text)),
                ),
                self.finished,
            )

    def finished(self, result):
        logging.info("Обновление завершено")
        self.destroy()

    def device(self, code):
        self.status.set("Введите код " + code + " на github.com/login/device")
        webbrowser.open("https://github.com/login/device")

    def login(self, new):
        def user():
            token = (
                github.authorize(
                    self.cancel, lambda code: self.events.put((self.device, code))
                )
                if new
                else credentials.read()
            )
            if not token:
                raise updater.Problem("Сначала подключите GitHub.")
            name = github.api("user", token)["login"]
            github.api(github.repo() + "releases?per_page=1", token)
            if new:
                credentials.save(token)
            return name

        def connected(name):
            self.account.set("GitHub • " + name)
            self.check()

        self.work(user, connected)

    def logout(self):
        try:
            credentials.disconnect()
            self.account.set("GitHub • отключён")
            self.check()
        except OSError:
            self.status.set("Не удалось удалить данные авторизации.")

    def run_app(self):
        try:
            with settings.lock(settings.data() / "running.lock"):
                pass
            settings.launch(updater.APP)
            self.destroy()
        except BlockingIOError:
            self.destroy()
        except OSError:
            self.manual = True
            self.error("Не удалось запустить приложение. Проверьте папку App.")

    def close(self):
        if self.busy:
            self.cancel.set()
        else:
            self.destroy()


if __name__ == "__main__":
    settings.LOCAL.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=settings.LOCAL / "updater.log",
        level=logging.INFO,
        format="%(asctime)s %(message)s",
        encoding="utf-8",
    )
    logging.info("Запуск лаунчера")
    try:
        with settings.lock(settings.LOCAL / "launcher.lock"):
            Launcher("--check" in sys.argv).mainloop()
    except BlockingIOError:
        messagebox.showinfo("Обновления", "Лаунчер уже открыт.")
    except (OSError, ValueError, KeyError):
        messagebox.showerror("Обновления", "Проверьте конфигурацию и папку App.")
