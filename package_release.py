"""Упаковка только готовых бинарных файлов и публичной конфигурации."""

import hashlib, json, zipfile, sys
from pathlib import Path
from version import VERSION


def package(dist):
    config = json.loads(Path("config.json").read_text(encoding="utf-8"))
    archive = dist / config["asset"]
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.write(dist / "Launcher.exe", "Launcher.exe")
        z.write(dist / "WorkloadPlanner.exe", "App/WorkloadPlanner.exe")
        z.writestr("App/version.json", json.dumps({"version": VERSION}))
        z.writestr(
            "config.json",
            json.dumps(
                {key: config[key] for key in ["owner", "repo", "asset", "client_id"]},
                indent=2,
            ),
        )
        z.write("docs/Portable.txt", "README.txt")
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(
        f"{sha}  {archive.name}\n", encoding="ascii", newline="\n"
    )
    print(archive, sha)


if __name__ == "__main__":
    package(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
