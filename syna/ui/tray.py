"""System tray icon and persistent desktop controls for SYNA."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from syna.ui.theme import build_cat_icon


class SynaTray(QObject):
    """Keeps SYNA accessible from the Windows notification area."""

    show_syna = Signal()
    hide_syna = Signal()
    open_chat = Signal()
    open_settings = Signal()
    startup_toggled = Signal(bool)
    exit_syna = Signal()

    def __init__(self, startup_enabled: bool = False, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.icon = QSystemTrayIcon(build_cat_icon(64), self)
        self.icon.setToolTip("SYNA — Personal Desktop AI Assistant")

        menu = QMenu()

        act_show = QAction("Show SYNA", menu)
        act_show.triggered.connect(self.show_syna.emit)
        menu.addAction(act_show)

        act_hide = QAction("Hide SYNA", menu)
        act_hide.triggered.connect(self.hide_syna.emit)
        menu.addAction(act_hide)

        act_chat = QAction("Open Chat", menu)
        act_chat.triggered.connect(self.open_chat.emit)
        menu.addAction(act_chat)

        menu.addSeparator()

        act_settings = QAction("Settings", menu)
        act_settings.triggered.connect(self.open_settings.emit)
        menu.addAction(act_settings)

        self.act_startup = QAction("Start with Windows", menu)
        self.act_startup.setCheckable(True)
        self.act_startup.setChecked(bool(startup_enabled))
        self.act_startup.toggled.connect(self.startup_toggled.emit)
        menu.addAction(self.act_startup)

        menu.addSeparator()

        act_exit = QAction("Exit SYNA", menu)
        act_exit.triggered.connect(self.exit_syna.emit)
        menu.addAction(act_exit)

        self.icon.setContextMenu(menu)
        self.icon.activated.connect(self._on_activated)

    def set_startup_checked(self, enabled: bool) -> None:
        self.act_startup.blockSignals(True)
        self.act_startup.setChecked(bool(enabled))
        self.act_startup.blockSignals(False)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_chat.emit()

    def show(self) -> None:
        self.icon.show()

    def hide(self) -> None:
        self.icon.hide()
