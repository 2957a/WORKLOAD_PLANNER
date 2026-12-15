"""Desktop shell for the visual Workload Planner mockup.

The HTML/CSS layout is kept as the source of truth for the released desktop
screen so the Windows build and localhost preview use the same visual system.
"""
from pathlib import Path
import sys


def start():
    import webview

    root = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "webui"
    webview.create_window(
        "Workload Planner",
        (root / "planner.html").as_uri(),
        width=1524,
        height=960,
        min_size=(1000, 650),
        text_select=True,
    )
    webview.start(gui="edgechromium", debug=False)
