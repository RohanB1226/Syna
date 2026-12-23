"""Shared color palette, QSS styles, and programmatic icon helpers for SYNA."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

# Brand Palette
BG_DARK = "#130D21"
BG_PANEL = "#1B1230"
BG_ELEVATED = "#261942"
BG_INPUT = "#1E1535"
BORDER_SUBTLE = "rgba(167, 139, 250, 0.24)"
BORDER_STRONG = "rgba(167, 139, 250, 0.45)"

ACCENT = "#8B5CF6"
ACCENT_BRIGHT = "#A78BFA"
ACCENT_DEEP = "#6D28D9"
ACCENT_PINK = "#F472B6"
ACCENT_GOLD = "#FBBF24"
STATUS_GREEN = "#34D399"
STATUS_RED = "#FB7185"

TEXT_PRIMARY = "#F5F3FF"
TEXT_SECONDARY = "#C4B5FD"
TEXT_MUTED = "#8B7AAA"


MAIN_QSS = f"""
QWidget {{
    font-family: "Segoe UI", "Inter", sans-serif;
    color: {TEXT_PRIMARY};
}}

QScrollArea {{
    background: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 7px;
    margin: 2px 0;
}}
QScrollBar::handle:vertical {{
    background: rgba(167, 139, 250, 0.32);
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(167, 139, 250, 0.55);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}

QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{
    background-color: {BG_INPUT};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 10px;
    padding: 6px 10px;
    color: {TEXT_PRIMARY};
    selection-background-color: {ACCENT};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {ACCENT_BRIGHT};
}}

QPushButton {{
    background-color: {BG_ELEVATED};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 9px;
    padding: 6px 12px;
    color: {TEXT_PRIMARY};
    font-weight: 500;
}}
QPushButton:hover {{
    background-color: #322156;
    border-color: {BORDER_STRONG};
}}
QPushButton:pressed {{
    background-color: {ACCENT_DEEP};
}}
QPushButton#primaryBtn {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT}, stop:1 {ACCENT_DEEP});
    border: 1px solid rgba(196, 181, 253, 0.35);
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton#primaryBtn:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT_BRIGHT}, stop:1 {ACCENT});
}}
QPushButton#dangerBtn {{
    background-color: rgba(251, 113, 133, 0.16);
    border: 1px solid rgba(251, 113, 133, 0.45);
    color: #FECDD3;
}}
QPushButton#dangerBtn:hover {{
    background-color: rgba(251, 113, 133, 0.3);
}}
QPushButton#iconBtn {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 4px 6px;
    color: {TEXT_SECONDARY};
    font-size: 13px;
}}
QPushButton#iconBtn:hover {{
    background-color: rgba(167, 139, 250, 0.18);
    border-color: {BORDER_SUBTLE};
    color: {TEXT_PRIMARY};
}}
QPushButton#chipBtn {{
    background-color: rgba(139, 92, 246, 0.16);
    border: 1px solid rgba(167, 139, 250, 0.28);
    border-radius: 12px;
    padding: 4px 10px;
    font-size: 11px;
    color: {TEXT_SECONDARY};
}}
QPushButton#chipBtn:hover {{
    background-color: rgba(139, 92, 246, 0.32);
    border-color: {ACCENT_BRIGHT};
    color: {TEXT_PRIMARY};
}}

QMenu {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER_STRONG};
    border-radius: 10px;
    padding: 6px;
    color: {TEXT_PRIMARY};
}}
QMenu::item {{
    padding: 6px 18px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background-color: {ACCENT_DEEP};
    color: #FFFFFF;
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER_SUBTLE};
    margin: 4px 8px;
}}

QTabWidget::pane {{
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 12px;
    background-color: {BG_PANEL};
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {TEXT_MUTED};
    padding: 8px 14px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 500;
}}
QTabBar::tab:selected {{
    background: {BG_PANEL};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_SUBTLE};
    border-bottom: none;
}}
QTabBar::tab:hover {{
    color: {TEXT_SECONDARY};
}}

QCheckBox {{
    spacing: 8px;
    color: {TEXT_PRIMARY};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid {BORDER_STRONG};
    background-color: {BG_INPUT};
}}
QCheckBox::indicator:checked {{
    background-color: {ACCENT};
    border-color: {ACCENT_BRIGHT};
}}

QSlider::groove:horizontal {{
    height: 6px;
    background: {BG_ELEVATED};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: {ACCENT_BRIGHT};
    border: 2px solid #FFFFFF;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}}

QTableWidget {{
    background-color: {BG_INPUT};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 10px;
    gridline-color: rgba(167, 139, 250, 0.14);
    color: {TEXT_PRIMARY};
}}
QHeaderView::section {{
    background-color: {BG_ELEVATED};
    color: {TEXT_SECONDARY};
    border: none;
    padding: 6px;
    font-weight: 600;
}}
"""


def build_cat_icon(size: int = 64) -> QIcon:
    """Render tray/taskbar icon directly from the extracted reference cat artwork."""
    from syna.core.paths import PROJECT_ROOT

    ref_candidates = [
        PROJECT_ROOT / "assets" / "character" / "_extracted" / "hero_idle.png",
        PROJECT_ROOT / "assets" / "character" / "idle" / "frame_00.png",
    ]
    for path in ref_candidates:
        if path.exists():
            src = QPixmap(str(path))
            if not src.isNull():
                # Crop comfortably to the adorable head & star pendant for sharp small icons
                w, h = src.width(), src.height()
                head_crop = src.copy(int(w * 0.14), 0, int(w * 0.86), int(h * 0.78))
                scaled = head_crop.scaled(
                    size,
                    size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                canvas = QPixmap(size, size)
                canvas.fill(QColor(0, 0, 0, 0))
                painter = QPainter(canvas)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                painter.drawPixmap(
                    (size - scaled.width()) // 2,
                    (size - scaled.height()) // 2,
                    scaled,
                )
                painter.end()
                return QIcon(canvas)

    from syna.ui.cat_renderer import draw_neon_cat_head_icon

    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw_neon_cat_head_icon(painter, float(size), mood="sitting")
    painter.end()
    return QIcon(pixmap)
