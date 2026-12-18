"""Exercise the launcher installer with a local ZIP and a real packaged EXE."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

import launcher
import settings
import updater
from web_frontend import DesktopAPI


def verify(archive):
    with zipfile.ZipFile(archive) as source:
        version = json.loads(source.read(updater.MANIFEST))["version"]
    expected = archive.with_suffix(".zip.sha256").read_text().split()[0]
    # WebView2 can briefly retain profile cache files after its parent exits.
    # A locked disposable cache must not invalidate the verified update.
    with tempfile.TemporaryDirectory(prefix="workload-update-test-", ignore_cleanup_errors=True) as directory:
        root = Path(directory)
        profile = root / "Profile"
        app = root / "App"
        app.mkdir()
        (app / "old-installation").touch()
        (root / updater.MANIFEST).write_text('{"version":"0.0.0"}')
        api = DesktopAPI(profile / "planner.sqlite3", None, None)
        assert api.save_employee(None, "Проверка обновления", "35") is None
        employees = api.load()["employees"]
        processes = []
        real_install = updater.install

        def download(row, token, target, cancel, notify):
            shutil.copyfile(archive, target)
            return expected

        def launch(name, *args, **env):
            process = settings.launch(name, *args, LOCALAPPDATA=str(root), **env)
            processes.append(process)
            return process

        def install(stage, version, cancel):
            real_install(stage, version, cancel, launch)

        try:
            with (
                patch.object(settings, "HOME", root),
                patch.object(settings, "LOCAL", profile),
                patch.object(settings, "FROZEN", True),
                patch.object(launcher.github, "download", download),
                patch.object(updater, "install", install),
                patch.object(settings, "data", return_value=root / "WorkloadPlanner"),
            ):
                data = settings.data()
                data.mkdir()
                shutil.copyfile(profile / "planner.sqlite3", data / "planner.sqlite3")
                launcher.update({"tag_name": "v" + version}, None, threading.Event(), print)
                assert launcher.installed() == version
                assert not (app / "old-installation").exists()
                with zipfile.ZipFile(archive) as source:
                    assert hashlib.sha256((root / updater.APP).read_bytes()).digest() == hashlib.sha256(source.read(updater.APP)).digest()
                assert DesktopAPI(data / "planner.sqlite3", None, None).load()["employees"] == employees
                backups = list((data / "Backups").glob("*.sqlite3"))
                assert len(backups) == 1
                assert DesktopAPI(backups[0], None, None).load()["employees"] == employees
                assert not list(data.glob("ready-*"))
                assert processes[0].poll() is None
                print(f"Portable update OK: {version}; ready received; data and backup verified")
        finally:
            for process in processes:
                if process.poll() is None:
                    # PyInstaller one-file starts a child that also holds the EXE.
                    subprocess.run(
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        check=True, capture_output=True,
                    )
                    process.wait(timeout=10)
            # Windows can keep a terminated image mapped briefly after exit.
            for attempt in range(20):
                try:
                    (root / updater.APP).unlink(missing_ok=True)
                    break
                except PermissionError:
                    if attempt == 19:
                        raise
                    time.sleep(0.25)


if __name__ == "__main__":
    try:
        verify(Path(sys.argv[1]).resolve())
    except Exception as error:
        import traceback
        frame = traceback.extract_tb(error.__traceback__)[-1]
        print(f"::error::{Path(frame.filename).name}({frame.lineno}) {type(error).__name__} {error}")
        raise
