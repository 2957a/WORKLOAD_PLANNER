import os, sys, json, subprocess
from pathlib import Path
from contextlib import contextmanager

FROZEN = getattr(sys, "frozen", False)
BASE = Path(sys.executable if FROZEN else __file__).resolve().parent
HOME = BASE.parent if FROZEN and BASE.name.lower() == "app" else BASE
LOCAL = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "WorkloadPlanner"
try:
    CONFIG = json.loads((HOME / "config.json").read_text(encoding="utf-8"))
    if not isinstance(CONFIG, dict):
        CONFIG = {}
except (OSError, ValueError):
    CONFIG = {}
PREFS = LOCAL / "settings.json"


def options():
    try:
        result = json.loads(PREFS.read_text(encoding="utf-8"))
        return result if isinstance(result, dict) else {}
    except (OSError, ValueError):
        return {}


def save(values):
    LOCAL.mkdir(parents=True, exist_ok=True)
    tmp = PREFS.with_suffix(".tmp")
    tmp.write_text(json.dumps(values), encoding="utf-8")
    tmp.replace(PREFS)


def data():
    return HOME / "Data" if (HOME / "portable.flag").exists() else LOCAL


def launch(name, *args, **env):
    cmd = (
        [str(HOME / name)]
        if FROZEN
        else [
            sys.executable,
            str(HOME / ("planner.py" if name.startswith("App/") else "launcher.py")),
        ]
    )
    return subprocess.Popen(
        cmd + list(args),
        cwd=HOME,
        env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1", **env},
    )


@contextmanager
def lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise BlockingIOError("Программа уже открыта") from exc
        yield


def shutdown(folder):
    (folder / "shutdown.request").touch()


def watch(app, folder):
    request = folder / "shutdown.request"
    if request.exists():
        request.unlink(missing_ok=True)
        from tkinter import messagebox

        if not app.grab_current() and messagebox.askyesno(
            "Обновление", "Закрыть Workload Planner для обновления?", parent=app
        ):
            app.destroy()
            return
    app.after(500, watch, app, folder)


@contextmanager
def running(folder, updated):
    # При обычном запуске не пересекаемся с установкой. Обновлённую копию запускает сам лаунчер.
    from contextlib import ExitStack, nullcontext

    with ExitStack() as stack:
        with nullcontext() if updated else lock(folder / "update.lock"):
            stack.enter_context(lock(folder / "running.lock"))
        yield
