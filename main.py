"""Entry point for Project SYNA — Persistent Windows Desktop AI Assistant."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from syna.app import SynaApp
from syna.core.single_instance import SingleInstanceGuard


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("SYNA")

    # Prevent duplicate SYNA instances from launching
    guard = SingleInstanceGuard()
    if not guard.acquire():
        return 0

    controller = SynaApp(app)
    guard.activate_requested.connect(controller._show_syna)
    controller.start()
    try:
        return app.exec()
    finally:
        guard.release()


if __name__ == "__main__":
    raise SystemExit(main())
