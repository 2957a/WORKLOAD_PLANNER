"""Проверка дистрибутива и замена каталога App на том же диске."""

import hashlib, json, re, shutil, sqlite3, time, uuid, zipfile, tempfile
from contextlib import closing
from pathlib import Path
import settings

APP = "App/WorkloadPlanner.exe"
MANIFEST = "App/version.json"


class Problem(Exception):
    """Только сообщения без адресов и секретов."""


def order(label):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)((?:\.\d+)+))?", label)
    if not m:
        raise ValueError("version")
    a, b, c, phase, num = m.groups()
    return (
        int(a),
        int(b),
        int(c),
        ("alpha", "beta", "rc", None).index(phase),
        tuple(map(int, (num or "").split(".")[1:])),
    )


def latest(rows, current, testing):
    found = {}
    for row in rows:
        try:
            key = order(row["tag_name"])
        except (ValueError, KeyError):
            continue
        if row.get("draft") or (not testing and (row.get("prerelease") or key[3] != 3)):
            continue
        if key > order(current):
            found[key] = row
    return found[max(found)] if found else None


def unpack(archive, checksum, folder, version):
    if (
        not re.fullmatch("[0-9a-fA-F]{64}", checksum)
        or hashlib.sha256(archive.read_bytes()).hexdigest() != checksum.lower()
    ):
        raise Problem("SHA-256 не совпадает. Обновление отменено.")
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if (
            len(set(names)) != len(names)
            or not {APP, MANIFEST}.issubset(names)
            or set(names) - {APP, MANIFEST, "Launcher.exe", "config.json", "README.txt"}
        ):
            raise Problem("Неверное содержимое архива.")
        if (
            z.getinfo(MANIFEST).file_size > 4096
            or sum(i.file_size for i in z.infolist()) > 300 * 1024**2
        ):
            raise Problem("Слишком большой архив.")
        if json.loads(z.read(MANIFEST))["version"] != version or z.testzip():
            raise Problem("Архив повреждён или версия не совпадает.")
        folder.mkdir()
        for name in (APP, MANIFEST):
            with z.open(name) as src, (folder / Path(name).name).open("xb") as dst:
                shutil.copyfileobj(src, dst)


def snapshot(src, dst):
    dst.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(src)) as a, closing(sqlite3.connect(dst)) as b:
        a.backup(b)
        if b.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise Problem("Ошибка проверки копии SQLite.")


def wait_closed(folder, cancel):
    for step in range(151):
        try:
            with settings.lock(folder / "running.lock"):
                return
        except BlockingIOError:
            if not step:
                settings.shutdown(folder)
            if cancel.wait(0.2):
                break
    (folder / "shutdown.request").unlink(missing_ok=True)
    raise Problem("Установка отменена. Закройте программу и повторите попытку.")


class Restored(Problem):
    pass


def install(stage, version, cancel, launch=settings.launch):
    try:
        _install(stage, version, cancel, launch)
    except Restored:
        try:
            launch(APP)
        except OSError:
            raise Problem(
                "Восстановлена предыдущая версия. Запустите её вручную."
            ) from None
        raise Problem("Ошибка запуска. Восстановлена предыдущая версия.") from None


def _install(stage, version, cancel, launch):
    root = settings.data()
    app = settings.HOME / "App"
    ident = uuid.uuid4().hex
    previous = settings.HOME / ("Previous-" + ident)
    ready = root / ("ready-" + ident)
    db = root / "planner.sqlite3"
    backup = root / "Backups" / (ident + ".sqlite3")
    with settings.lock(root / "update.lock"):
        wait_closed(root, cancel)
        if cancel.is_set():
            raise Problem("Обновление отменено.")
        if db.exists():
            snapshot(db, backup)
        app.rename(previous)
        process = None
        success = False
        try:
            stage.rename(app)
            process = launch(APP, "--updated", WP_READY=ident)
            for _ in range(300):
                if process.poll() is not None:
                    break
                if ready.exists() and ready.read_text() == version:
                    ready.unlink()
                    success = True
                    return
                time.sleep(0.2)
            raise Problem("Новая версия не подтвердила запуск.")
        except Exception:
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            try:
                with settings.lock(root / "running.lock"):
                    if app.exists():
                        app.rename(stage)
                    previous.rename(app)
                    if backup.exists():
                        snapshot(backup, db)
            except Exception:
                raise Problem(
                    "Не удалось завершить откат. Сохранены Previous-* и копия в Backups."
                ) from None
            ready.unlink(missing_ok=True)
            raise Restored() from None
        finally:
            if success:
                shutil.rmtree(previous, ignore_errors=True)
