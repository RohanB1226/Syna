"""Neon-glass ChatGPT-style chat window with History panel & reference cat avatars."""

from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from syna.config import SynaConfig
from syna.core.paths import PROJECT_ROOT
from syna.ui.cat_renderer import draw_neon_cat_head_icon
from syna.ui.theme import STATUS_GREEN, STATUS_RED, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY

_AVATAR_CACHE: Dict[str, QPixmap] = {}


def _load_reference_avatar(size: int, mood: str = "idle") -> Optional[QPixmap]:
    """Load the cropped head from SYNA's actual extracted reference poses."""
    key = f"{mood}_{size}"
    if key in _AVATAR_CACHE:
        return _AVATAR_CACHE[key]

    candidates = {
        "happy": ["assets/character/_extracted/happy_1.png"],
        "thinking": ["assets/character/_extracted/mini_think_up.png"],
        "sleeping": ["assets/character/_extracted/sleep_1.png"],
        "talking": ["assets/character/_extracted/happy_2.png"],
        "idle": ["assets/character/_extracted/hero_idle.png", "assets/character/idle/frame_00.png"],
    }.get(mood, ["assets/character/_extracted/hero_idle.png"])

    for rel in candidates:
        path = PROJECT_ROOT / rel
        if path.exists():
            src = QPixmap(str(path))
            if not src.isNull():
                w, h = src.width(), src.height()
                if "hero_idle" in rel:
                    crop = src.copy(int(w * 0.14), 0, int(w * 0.86), int(h * 0.72))
                elif "happy_" in rel:
                    crop = src.copy(int(w * 0.04), 0, int(w * 0.86), int(h * 0.68))
                else:
                    crop = src.copy(0, 0, w, int(h * 0.78))
                scaled = crop.scaled(
                    size,
                    size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                _AVATAR_CACHE[key] = scaled
                return scaled
    return None


def _markdown_to_html(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(
        r"```[a-zA-Z0-9_-]*\n?(.*?)```",
        lambda m: (
            '<pre style="background:#0F091D; padding:8px; border-radius:8px; '
            'color:#E9D5FF; font-family:Consolas,monospace; font-size:11.5px; '
            f'white-space:pre-wrap; margin:4px 0;">{m.group(1).strip()}</pre>'
        ),
        escaped,
        flags=re.DOTALL,
    )
    escaped = re.sub(
        r"`([^`\n]+)`",
        r'<code style="background:rgba(168,85,247,0.22); padding:1px 5px; '
        r'border-radius:4px; color:#F3E8FF; font-family:Consolas,monospace;">\1</code>',
        escaped,
    )
    escaped = re.sub(r"\*\*([^\*\n]+)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^\*\n]+)\*(?!\*)", r"<i>\1</i>", escaped)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
        r'<a href="\2" style="color:#D8B4FE;">\1</a>',
        escaped,
    )
    escaped = re.sub(
        r"(?<!href=\")(?<!>)(https?://[^\s<]+)",
        r'<a href="\1" style="color:#D8B4FE;">\1</a>',
        escaped,
    )
    return escaped.replace("\n", "<br>")


def _friendly_date(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str)
        now = datetime.now()
        if dt.date() == now.date():
            return f"Today, {dt.strftime('%I:%M %p').lstrip('0')}"
        if (now.date() - dt.date()).days == 1:
            return f"Yesterday, {dt.strftime('%I:%M %p').lstrip('0')}"
        return dt.strftime("%b %d, %Y · %I:%M %p")
    except Exception:
        return iso_str


class MiniCatAvatar(QWidget):
    """Uses SYNA's actual extracted reference cat artwork in header & chat bubbles."""

    def __init__(self, size: int = 34, mood: str = "idle", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._state = mood

    def set_state(self, state: str) -> None:
        self._state = "idle" if state == "sitting" else state
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        pm = _load_reference_avatar(self.width(), self._state)
        if pm is not None:
            p.drawPixmap((self.width() - pm.width()) // 2, (self.height() - pm.height()) // 2, pm)
        else:
            draw_neon_cat_head_icon(p, float(self.width()), mood=self._state)
        p.end()


class UserAvatar(QWidget):
    def __init__(self, size: int = 28, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(139, 92, 246, 58))
        p.drawEllipse(QRectF(1, 1, w - 2, w - 2))
        p.setBrush(QColor(216, 180, 254, 210))
        p.drawEllipse(QPointF(w * 0.5, w * 0.38), w * 0.17, w * 0.17)
        clip = QPainterPath()
        clip.addEllipse(QRectF(1, 1, w - 2, w - 2))
        p.setClipPath(clip)
        shoulders = QPainterPath()
        shoulders.addEllipse(QPointF(w * 0.5, w * 0.84), w * 0.30, w * 0.22)
        p.drawPath(shoulders)
        p.end()


class SparkleIcon(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(20, 20)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy, s = 10.0, 10.0, 7.2
        star = QPainterPath()
        star.moveTo(cx, cy - s)
        star.quadTo(cx, cy, cx + s, cy)
        star.quadTo(cx, cy, cx, cy + s)
        star.quadTo(cx, cy, cx - s, cy)
        star.quadTo(cx, cy, cx, cy - s)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(216, 180, 254, 230))
        p.drawPath(star)
        p.end()


class _PaperPlaneButton(QPushButton):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._stop_mode = False
        self.setFixedSize(36, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def set_stop_mode(self, stop: bool) -> None:
        self._stop_mode = stop
        self.setToolTip("Stop" if stop else "Send")
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor("#F3E8FF") if self.underMouse() else QColor("#C4B5FD")
        if self._stop_mode:
            p.setPen(QPen(QColor("#FDA4AF"), 1.8))
            p.setBrush(QColor(251, 113, 133, 95))
            p.drawRoundedRect(QRectF(12, 12, 12, 12), 2.5, 2.5)
        else:
            plane = QPainterPath()
            plane.moveTo(9, 10)
            plane.lineTo(28, 18)
            plane.lineTo(9, 26)
            plane.lineTo(13, 18)
            plane.closeSubpath()
            pen = QPen(color, 1.8)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(QColor(168, 85, 247, 55) if self.underMouse() else Qt.BrushStyle.NoBrush)
            p.drawPath(plane)
            p.drawLine(QPointF(13, 18), QPointF(21, 18))
        p.end()


class _GlowingShell(QWidget):
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(8, 8, self.width() - 16, self.height() - 16)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for w, alpha in ((11.0, 20), (6.5, 42), (3.4, 88)):
            p.setPen(QPen(QColor(168, 85, 247, alpha), w))
            p.drawPath(path)

        bg = QLinearGradient(0, 0, 0, self.height())
        bg.setColorAt(0.0, QColor(22, 14, 38, 240))
        bg.setColorAt(0.55, QColor(14, 10, 26, 242))
        bg.setColorAt(1.0, QColor(18, 12, 34, 244))
        p.setBrush(bg)
        p.setPen(QPen(QColor(192, 132, 252, 188), 1.4))
        p.drawPath(path)
        p.end()


class _ChatInput(QPlainTextEdit):
    send_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setPlaceholderText("Ask me anything...")
        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            f"""
            QPlainTextEdit {{
                background: transparent;
                border: none;
                padding: 8px 4px;
                font-size: 13px;
                color: {TEXT_PRIMARY};
            }}
            """
        )
        self.textChanged.connect(self._auto_resize)

    def _auto_resize(self) -> None:
        line_count = max(1, min(3, int(self.document().blockCount())))
        self.setFixedHeight(36 if line_count == 1 else 36 + (line_count - 1) * 19)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.send_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class ConfirmationCard(QFrame):
    decided = Signal(str, bool)

    def __init__(
        self,
        req_id: str,
        title: str,
        details: str,
        items: List[str],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.req_id = req_id
        self.setObjectName("confirmCard")
        self.setStyleSheet(
            """
            QFrame#confirmCard {
                background-color: rgba(42, 24, 72, 234);
                border: 1px solid rgba(192, 132, 252, 0.72);
                border-radius: 14px;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        lbl_title = QLabel(f"🛡️ {title}")
        lbl_title.setWordWrap(True)
        lbl_title.setStyleSheet(f"font-weight: 600; font-size: 12.5px; color: {TEXT_PRIMARY}; border:none; background:transparent;")
        layout.addWidget(lbl_title)

        if details:
            lbl_details = QLabel(details)
            lbl_details.setWordWrap(True)
            lbl_details.setStyleSheet(f"font-size: 11.3px; color: {TEXT_SECONDARY}; border:none; background:transparent;")
            layout.addWidget(lbl_details)

        if items:
            lbl_items = QLabel("\n".join(items[:14]))
            lbl_items.setWordWrap(True)
            lbl_items.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lbl_items.setStyleSheet(
                """
                background-color: rgba(12, 8, 22, 210);
                border: 1px solid rgba(168, 85, 247, 0.28);
                border-radius: 8px;
                padding: 7px 9px;
                font-family: Consolas, monospace;
                font-size: 10.6px;
                color: #E9D5FF;
                """
            )
            layout.addWidget(lbl_items)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setObjectName("dangerBtn")
        self.btn_cancel.clicked.connect(lambda: self._choose(False))
        self.btn_approve = QPushButton("Approve")
        self.btn_approve.setObjectName("primaryBtn")
        self.btn_approve.clicked.connect(lambda: self._choose(True))
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_approve)
        layout.addLayout(btn_row)

        self._result_lbl = QLabel("")
        self._result_lbl.setVisible(False)
        layout.addWidget(self._result_lbl)

    def _choose(self, approved: bool) -> None:
        self.btn_approve.hide()
        self.btn_cancel.hide()
        self._result_lbl.setText("✓ Approved" if approved else "✕ Cancelled")
        self._result_lbl.setStyleSheet(
            f"font-size: 11.5px; font-weight: 600; color: {STATUS_GREEN if approved else STATUS_RED}; "
            "border:none; background:transparent;"
        )
        self._result_lbl.setVisible(True)
        self.decided.emit(self.req_id, approved)


class _HistoryRow(QFrame):
    """Clickable saved conversation card inside the History panel."""

    opened = Signal(str)
    deleted = Signal(str)

    def __init__(self, conv: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.conv_id = str(conv["id"])
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("histRow")
        self.setStyleSheet(
            """
            QFrame#histRow {
                background-color: rgba(38, 26, 62, 185);
                border: 1px solid rgba(168, 85, 247, 0.25);
                border-radius: 12px;
            }
            QFrame#histRow:hover {
                background-color: rgba(58, 38, 92, 215);
                border: 1px solid rgba(192, 132, 252, 0.65);
            }
            """
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 9, 8, 9)
        row.setSpacing(8)

        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel(str(conv.get("title") or "Untitled Chat"))
        title.setStyleSheet(f"font-size: 12.6px; font-weight: 600; color: {TEXT_PRIMARY}; background:transparent; border:none;")
        title.setWordWrap(True)
        count = int(conv.get("message_count", 0))
        meta = QLabel(f"{_friendly_date(str(conv.get('updated_at', '')))} · {count} msg{'s' if count != 1 else ''}")
        meta.setStyleSheet(f"font-size: 10.6px; color: {TEXT_MUTED}; background:transparent; border:none;")
        col.addWidget(title)
        col.addWidget(meta)
        row.addLayout(col, 1)

        btn_del = QPushButton("🗑")
        btn_del.setObjectName("iconBtn")
        btn_del.setToolTip("Delete conversation")
        btn_del.setFixedSize(28, 28)
        btn_del.clicked.connect(lambda: self.deleted.emit(self.conv_id))
        row.addWidget(btn_del)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.opened.emit(self.conv_id)
        super().mouseReleaseEvent(event)


class ChatWindow(QWidget):
    """ChatGPT-style popup: clears & saves on close, browse past threads in History."""

    message_submitted = Signal(str)
    cancel_requested = Signal()
    confirmation_decided = Signal(str, bool)
    settings_requested = Signal()
    tts_toggled = Signal(bool)
    chat_closed = Signal()
    new_chat_requested = Signal()
    history_open_requested = Signal(str)           # search query
    conversation_selected = Signal(str)            # conversation_id
    conversation_delete_requested = Signal(str)    # conversation_id
    clear_all_history_requested = Signal()

    def __init__(self, config: SynaConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.config = config
        self._busy = False
        self._drag_pos: Optional[QPoint] = None
        self._active_confirm_cards: dict[str, ConfirmationCard] = {}
        self._streaming_label: Optional[QLabel] = None
        self._expanded = False
        self._showing_history = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(456, 510)
        self.setMinimumSize(368, 400)

        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._shell = _GlowingShell(self)
        outer.addWidget(self._shell)

        root = QVBoxLayout(self._shell)
        root.setContentsMargins(9, 9, 9, 10)
        root.setSpacing(0)

        # ---- Header ----
        header = QWidget()
        header.setStyleSheet("background: transparent;")
        hdr = QHBoxLayout(header)
        hdr.setContentsMargins(12, 8, 10, 8)
        hdr.setSpacing(7)

        self.avatar = MiniCatAvatar(size=36, mood="idle")
        hdr.addWidget(self.avatar)

        lbl_name = QLabel("SYNA")
        lbl_name.setStyleSheet(
            f"font-size: 14.5px; font-weight: 700; color: {TEXT_PRIMARY}; letter-spacing: 0.5px;"
        )
        hdr.addWidget(lbl_name)

        self.lbl_status_dot = QLabel("●")
        self.lbl_status_dot.setStyleSheet("font-size: 10px; color: #C084FC;")
        hdr.addWidget(self.lbl_status_dot)

        self.lbl_status = QLabel("Connecting...")
        self.lbl_status.setStyleSheet(f"font-size: 11.2px; color: {TEXT_MUTED};")
        hdr.addWidget(self.lbl_status)
        hdr.addStretch(1)

        self.btn_history = QPushButton("History")
        self.btn_history.setObjectName("chipBtn")
        self.btn_history.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_history.setToolTip("Browse conversation history")
        self.btn_history.clicked.connect(self._toggle_history_view)
        hdr.addWidget(self.btn_history)

        self.btn_new_chat = QPushButton("+")
        self.btn_new_chat.setObjectName("iconBtn")
        self.btn_new_chat.setToolTip("New empty chat")
        self.btn_new_chat.setStyleSheet("font-size: 16px; font-weight: 700; padding: 2px 7px;")
        self.btn_new_chat.clicked.connect(self._on_new_chat_clicked)
        hdr.addWidget(self.btn_new_chat)

        self.btn_tts = QPushButton("🔊" if self.config.tts_enabled else "🔇")
        self.btn_tts.setObjectName("iconBtn")
        self.btn_tts.setToolTip("Toggle speaking voice")
        self.btn_tts.clicked.connect(self._toggle_tts)
        hdr.addWidget(self.btn_tts)

        btn_settings = QPushButton("⚙")
        btn_settings.setObjectName("iconBtn")
        btn_settings.setToolTip("Settings, Voice & Memory")
        btn_settings.clicked.connect(self.settings_requested.emit)
        hdr.addWidget(btn_settings)

        btn_expand = QPushButton("□")
        btn_expand.setObjectName("iconBtn")
        btn_expand.setToolTip("Expand / Compact")
        btn_expand.clicked.connect(self._toggle_expand)
        hdr.addWidget(btn_expand)

        btn_close = QPushButton("✕")
        btn_close.setObjectName("iconBtn")
        btn_close.setToolTip("Save & close chat")
        btn_close.clicked.connect(self.close_and_reset)
        hdr.addWidget(btn_close)

        root.addWidget(header)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background: rgba(168, 85, 247, 0.25); border: none;")
        root.addWidget(divider)

        # ---- Stacked Body: Page 0 = Active Chat, Page 1 = Conversation History ----
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_chat_page())
        self.stack.addWidget(self._build_history_page())
        root.addWidget(self.stack, 1)

    def _build_chat_page(self) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Optional subtle banner shown when viewing an archived thread
        self._viewing_banner = QFrame()
        self._viewing_banner.setVisible(False)
        self._viewing_banner.setStyleSheet(
            "background-color: rgba(139, 92, 246, 0.16); border-bottom: 1px solid rgba(168, 85, 247, 0.24);"
        )
        vb_l = QHBoxLayout(self._viewing_banner)
        vb_l.setContentsMargins(14, 5, 10, 5)
        self._lbl_viewing_title = QLabel("Viewing saved chat")
        self._lbl_viewing_title.setStyleSheet(f"font-size: 11px; color: {TEXT_SECONDARY}; font-weight: 600;")
        btn_back_new = QPushButton("New Chat")
        btn_back_new.setObjectName("chipBtn")
        btn_back_new.clicked.connect(self._on_new_chat_clicked)
        vb_l.addWidget(self._lbl_viewing_title, 1)
        vb_l.addWidget(btn_back_new)
        layout.addWidget(self._viewing_banner)

        # Scrollable chat messages
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        self._msg_container = QWidget()
        self._msg_container.setStyleSheet("background: transparent;")
        self._msg_layout = QVBoxLayout(self._msg_container)
        self._msg_layout.setContentsMargins(14, 14, 14, 10)
        self._msg_layout.setSpacing(12)

        # Clean empty-state prompt (completely empty chat until user sends a message!)
        self._empty_placeholder = QLabel("Ask SYNA anything to start a fresh chat ✨")
        self._empty_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_placeholder.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 12.5px; padding: 36px 18px; background: transparent;"
        )
        self._msg_layout.addWidget(self._empty_placeholder)
        self._msg_layout.addStretch(1)

        self.scroll.setWidget(self._msg_container)
        layout.addWidget(self.scroll, 1)

        self.lbl_activity = QLabel("")
        self.lbl_activity.setVisible(False)
        self.lbl_activity.setStyleSheet(
            "color: #C084FC; font-size: 11px; font-style: italic; padding: 2px 18px 4px 18px;"
        )
        layout.addWidget(self.lbl_activity)

        # Pill composer
        bar_wrap = QWidget()
        bar_wrap.setStyleSheet("background: transparent;")
        wrap_layout = QHBoxLayout(bar_wrap)
        wrap_layout.setContentsMargins(14, 6, 14, 10)

        pill = QFrame()
        pill.setObjectName("inputPill")
        pill.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        pill.setMinimumHeight(46)
        pill.setMaximumHeight(92)
        pill.setStyleSheet(
            """
            QFrame#inputPill {
                background-color: rgba(34, 24, 54, 198);
                border: 1px solid rgba(168, 85, 247, 0.48);
                border-radius: 23px;
            }
            """
        )
        pill_layout = QHBoxLayout(pill)
        pill_layout.setContentsMargins(14, 4, 6, 4)
        pill_layout.setSpacing(6)
        pill_layout.addWidget(SparkleIcon())

        self.input = _ChatInput()
        self.input.send_requested.connect(self._on_send_clicked)
        pill_layout.addWidget(self.input, 1)

        self.btn_send = _PaperPlaneButton()
        self.btn_send.clicked.connect(self._on_send_clicked)
        pill_layout.addWidget(self.btn_send)

        wrap_layout.addWidget(pill)
        layout.addWidget(bar_wrap)
        return page

    def _build_history_page(self) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(9)

        top_row = QHBoxLayout()
        lbl = QLabel("Conversation History")
        lbl.setStyleSheet(f"font-size: 13.5px; font-weight: 700; color: {TEXT_PRIMARY};")
        top_row.addWidget(lbl, 1)

        btn_back = QPushButton("Back to Chat")
        btn_back.setObjectName("chipBtn")
        btn_back.clicked.connect(self.show_chat_view)
        top_row.addWidget(btn_back)
        layout.addLayout(top_row)

        self.search_history = QLineEdit()
        self.search_history.setPlaceholderText("Search past conversations...")
        self.search_history.setClearButtonEnabled(True)
        self.search_history.textChanged.connect(
            lambda txt: self.history_open_requested.emit(txt)
        )
        layout.addWidget(self.search_history)

        self.hist_scroll = QScrollArea()
        self.hist_scroll.setWidgetResizable(True)
        self.hist_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.hist_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        self._hist_container = QWidget()
        self._hist_container.setStyleSheet("background: transparent;")
        self._hist_layout = QVBoxLayout(self._hist_container)
        self._hist_layout.setContentsMargins(0, 2, 2, 2)
        self._hist_layout.setSpacing(7)
        self._hist_layout.addStretch(1)
        self.hist_scroll.setWidget(self._hist_container)
        layout.addWidget(self.hist_scroll, 1)

        footer = QHBoxLayout()
        btn_new = QPushButton("+ New Chat")
        btn_new.setObjectName("primaryBtn")
        btn_new.clicked.connect(self._on_new_chat_clicked)

        btn_clear_all = QPushButton("Clear All History")
        btn_clear_all.setObjectName("dangerBtn")
        btn_clear_all.clicked.connect(self._confirm_clear_all)
        footer.addWidget(btn_new)
        footer.addStretch()
        footer.addWidget(btn_clear_all)
        layout.addLayout(footer)
        return page

    # ------------------------------------------------------------------
    # History UI controls
    # ------------------------------------------------------------------
    def _toggle_history_view(self) -> None:
        if self._showing_history:
            self.show_chat_view()
        else:
            self.show_history_view()

    def show_history_view(self) -> None:
        self._showing_history = True
        self.stack.setCurrentIndex(1)
        self.btn_history.setText("Chat")
        self.history_open_requested.emit(self.search_history.text())

    def show_chat_view(self) -> None:
        self._showing_history = False
        self.stack.setCurrentIndex(0)
        self.btn_history.setText("History")
        self.input.setFocus()

    def populate_history(self, conversations: List[Dict[str, Any]]) -> None:
        while self._hist_layout.count() > 1:
            item = self._hist_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if not conversations:
            empty = QLabel("No saved conversations yet.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 12px; padding: 36px 0;")
            self._hist_layout.insertWidget(0, empty)
            return

        for idx, conv in enumerate(conversations):
            card = _HistoryRow(conv)
            card.opened.connect(self.conversation_selected.emit)
            card.deleted.connect(self.conversation_delete_requested.emit)
            self._hist_layout.insertWidget(idx, card)

    def _confirm_clear_all(self) -> None:
        answer = QMessageBox.question(
            self,
            "Clear All History",
            "Permanently delete ALL saved conversations? (Your remembered preferences will stay safe.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.clear_all_history_requested.emit()

    def set_viewing_saved_banner(self, title: Optional[str]) -> None:
        if title:
            self._lbl_viewing_title.setText(f"📜 {title}")
            self._viewing_banner.setVisible(True)
        else:
            self._viewing_banner.setVisible(False)

    # ------------------------------------------------------------------
    # Window Lifecycle (ChatGPT-style Save & Clear on Close!)
    # ------------------------------------------------------------------
    def _toggle_expand(self) -> None:
        self._expanded = not self._expanded
        self.resize(580, 640) if self._expanded else self.resize(456, 510)

    def close_and_reset(self) -> None:
        """Close the chat panel, emit signal to save & clear active session."""
        self.hide()
        self.chat_closed.emit()

    def closeEvent(self, event) -> None:
        # Ensure Alt+F4 / programmatic close also hides & resets instead of quitting app!
        event.ignore()
        self.close_and_reset()

    def show_near(self, anchor: QRect) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        gap = 14
        x = anchor.left() - self.width() - gap
        if x < avail.left() + 8:
            x = anchor.right() + gap
        if x + self.width() > avail.right() - 8:
            x = avail.right() - self.width() - 12

        y = anchor.bottom() - self.height()
        y = max(avail.top() + 12, min(y, avail.bottom() - self.height() - 12))

        self.move(x, y)
        self.show_chat_view()
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 60:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        self._drag_pos = None

    # ------------------------------------------------------------------
    # Status helpers
    # ------------------------------------------------------------------
    def set_connection_status(self, connected: bool, text: str) -> None:
        self.lbl_status_dot.setStyleSheet(
            f"font-size: 10px; color: {'#C084FC' if connected else STATUS_RED};"
        )
        self.lbl_status.setText("Online" if connected else text)
        self.lbl_status.setStyleSheet(
            f"font-size: 11.2px; color: {'#D8B4FE' if connected else STATUS_RED};"
        )

    def set_busy(self, busy: bool, status_text: str = "") -> None:
        self._busy = busy
        self.btn_send.set_stop_mode(busy)
        if busy:
            self.lbl_activity.setText(status_text or "Thinking...")
            self.lbl_activity.setVisible(True)
        else:
            self.lbl_activity.setVisible(False)
            self.lbl_activity.setText("")

    def update_activity(self, text: str) -> None:
        if self._busy:
            self.lbl_activity.setText(text)
            self.lbl_activity.setVisible(True)

    def update_tts_icon(self, enabled: bool) -> None:
        self.btn_tts.setText("🔊" if enabled else "🔇")

    def _toggle_tts(self) -> None:
        new_val = not self.config.tts_enabled
        self.config.tts_enabled = new_val
        self.update_tts_icon(new_val)
        self.tts_toggled.emit(new_val)

    def _on_new_chat_clicked(self) -> None:
        self.show_chat_view()
        self.new_chat_requested.emit()

    # ------------------------------------------------------------------
    # Message Feed & Streaming
    # ------------------------------------------------------------------
    def _scroll_to_bottom(self) -> None:
        QTimer.singleShot(
            18,
            lambda: self.scroll.verticalScrollBar().setValue(
                self.scroll.verticalScrollBar().maximum()
            ),
        )

    def _insert_widget(self, widget: QWidget) -> None:
        self._empty_placeholder.setVisible(False)
        idx = max(0, self._msg_layout.count() - 1)
        self._msg_layout.insertWidget(idx, widget)
        self._scroll_to_bottom()

    def clear_messages(self) -> None:
        self._streaming_label = None
        while self._msg_layout.count() > 2:
            item = self._msg_layout.takeAt(1)  # keep index 0 placeholder + last stretch
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._active_confirm_cards.clear()
        self._empty_placeholder.setVisible(True)
        self.set_viewing_saved_banner(None)

    def visible_message_count(self) -> int:
        # Placeholder (idx 0) + trailing stretch (idx -1)
        return max(0, self._msg_layout.count() - 2)

    def _make_syna_row(self, html_text: str) -> tuple[QWidget, QLabel]:
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        rl.setAlignment(Qt.AlignmentFlag.AlignTop)

        rl.addWidget(MiniCatAvatar(size=30, mood="idle"))

        bubble = QLabel(html_text)
        bubble.setWordWrap(True)
        bubble.setOpenExternalLinks(True)
        bubble.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        bubble.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        bubble.setMaximumWidth(320)
        bubble.setStyleSheet(
            f"""
            QLabel {{
                background-color: rgba(46, 36, 66, 218);
                border: 1px solid rgba(168, 85, 247, 0.22);
                color: {TEXT_PRIMARY};
                border-radius: 14px;
                padding: 10px 13px;
                font-size: 12.6px;
            }}
            """
        )
        rl.addWidget(bubble)
        rl.addStretch(1)
        return row, bubble

    def add_message(self, role: str, text: str) -> None:
        if role == "assistant" and self._streaming_label is not None:
            self._streaming_label.setText(_markdown_to_html(text))
            self._streaming_label = None
            self._scroll_to_bottom()
            return

        if role == "user":
            row = QWidget()
            row.setStyleSheet("background: transparent;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(9)
            rl.addStretch(1)

            bubble = QLabel(html.escape(text).replace("\n", "<br>"))
            bubble.setWordWrap(True)
            bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            bubble.setMaximumWidth(285)
            bubble.setStyleSheet(
                """
                QLabel {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                        stop:0 #8B5CF6, stop:1 #6366F1);
                    color: #FFFFFF;
                    border-radius: 16px;
                    padding: 9px 15px;
                    font-size: 12.6px;
                    font-weight: 500;
                }
                """
            )
            rl.addWidget(bubble)
            rl.addWidget(UserAvatar(size=28))
            self._insert_widget(row)
        elif role == "system":
            row, bubble = self._make_syna_row(_markdown_to_html(text))
            bubble.setStyleSheet(
                """
                QLabel {
                    background-color: rgba(251, 113, 133, 0.14);
                    border: 1px solid rgba(251, 113, 133, 0.38);
                    color: #FECDD3;
                    border-radius: 12px;
                    padding: 8px 12px;
                    font-size: 11.8px;
                }
                """
            )
            self._insert_widget(row)
        else:
            row, _ = self._make_syna_row(_markdown_to_html(text))
            self._insert_widget(row)

    def update_streaming_message(self, partial_text: str) -> None:
        if self._streaming_label is None:
            row, bubble = self._make_syna_row(_markdown_to_html(partial_text))
            self._streaming_label = bubble
            self._insert_widget(row)
        else:
            self._streaming_label.setText(_markdown_to_html(partial_text))
            self._scroll_to_bottom()

    def add_tool_chip(self, tool_name: str, summary: str = "", success: Optional[bool] = None) -> None:
        if success is None:
            return
        icon = "✓" if success else "!"
        color = STATUS_GREEN if success else STATUS_RED
        chip = QLabel(f"  {icon} {tool_name.replace('_', ' ')}: {summary}"[:115])
        chip.setWordWrap(True)
        chip.setStyleSheet(
            f"color: {color}; font-size: 10.6px; padding: 0px 42px; background: transparent;"
        )
        self._insert_widget(chip)

    def add_confirmation_card(
        self, req_id: str, title: str, details: str, items: List[str]
    ) -> None:
        card = ConfirmationCard(req_id, title, details, items)
        card.decided.connect(self._on_confirm_decided)
        self._active_confirm_cards[req_id] = card
        self._insert_widget(card)

    def _on_confirm_decided(self, req_id: str, approved: bool) -> None:
        self._active_confirm_cards.pop(req_id, None)
        self.confirmation_decided.emit(req_id, approved)

    def _on_send_clicked(self) -> None:
        if self._busy:
            self.cancel_requested.emit()
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.input.clear()
        self.message_submitted.emit(text)
