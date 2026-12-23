"""Frameless transparent desktop character driven by organized PNG sprite assets."""

from __future__ import annotations

import math
import random
import time
from typing import Optional

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QGuiApplication,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QLabel, QMenu, QWidget

from syna.character import CharacterAnimator, CharacterAssetManager
from syna.config import SynaConfig
from syna.ui.cat_renderer import CatRenderer


class StatusBubble(QWidget):
    """Sleek smoked-glass speech bubble with a neon lavender rim and downward tail."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._label = QLabel(self)
        self._label.setWordWrap(True)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setMaximumWidth(235)
        self._label.setStyleSheet(
            """
            QLabel {
                background: transparent;
                color: #F3E8FF;
                border: none;
                padding: 8px 14px;
                font-family: "Segoe UI", sans-serif;
                font-size: 12px;
                font-weight: 500;
            }
            """
        )
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h, tail_h, r = float(self.width()), float(self.height()), 8.0, 12.0
        body = QRectF(4.0, 4.0, w - 8.0, h - tail_h - 6.0)
        cx = w * 0.5

        path = QPainterPath()
        path.moveTo(body.left() + r, body.top())
        path.lineTo(body.right() - r, body.top())
        path.quadTo(body.right(), body.top(), body.right(), body.top() + r)
        path.lineTo(body.right(), body.bottom() - r)
        path.quadTo(body.right(), body.bottom(), body.right() - r, body.bottom())
        path.lineTo(cx + 6.5, body.bottom())
        path.lineTo(cx, body.bottom() + tail_h)
        path.lineTo(cx - 6.5, body.bottom())
        path.lineTo(body.left() + r, body.bottom())
        path.quadTo(body.left(), body.bottom(), body.left(), body.bottom() - r)
        path.lineTo(body.left(), body.top() + r)
        path.quadTo(body.left(), body.top(), body.left() + r, body.top())
        path.closeSubpath()

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(168, 85, 247, 52), 5.0))
        painter.drawPath(path)
        painter.setBrush(QColor(22, 14, 42, 222))
        painter.setPen(QPen(QColor(192, 132, 252, 178), 1.3))
        painter.drawPath(path)
        painter.end()

    def show_message(self, text: str, anchor: QRect, duration_ms: int = 3200) -> None:
        clean = text.strip()
        if not clean:
            self.hide()
            return
        self._label.setText(clean)
        self._label.adjustSize()
        self.resize(self._label.width() + 8, self._label.height() + 16)
        self._label.move(4, 3)

        x = anchor.center().x() - self.width() // 2
        y = anchor.top() - self.height() + 18
        screen = QGuiApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            x = max(avail.left() + 8, min(x, avail.right() - self.width() - 8))
            y = max(avail.top() + 8, min(y, avail.bottom() - self.height() - 8))
        self.move(x, y)
        self.show()
        self.raise_()
        if duration_ms > 0:
            self._hide_timer.start(duration_ms)
        else:
            self._hide_timer.stop()


class CatWidget(QWidget):
    """SYNA's frameless transparent animated character on the Windows desktop."""

    clicked = Signal()
    double_clicked = Signal()
    open_chat_requested = Signal()
    open_settings_requested = Signal()
    open_voice_settings_requested = Signal()
    quit_requested = Signal()
    position_changed = Signal(int, int)

    def __init__(self, config: SynaConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.config = config
        self.assets = CharacterAssetManager()
        self.animator = CharacterAnimator(self.assets)
        self.fallback_renderer = CatRenderer()
        self.bubble = StatusBubble()

        self._base_size = 216
        self._cached_dpr = 0.0
        self._apply_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._last_tick = time.monotonic()
        self._t = 0.0
        self._facing = 1
        self._hovered = False

        # Idle behavior & wandering
        self._last_interaction = time.monotonic()
        self._walk_target_x: Optional[int] = None
        self._walk_speed = 90.0
        self._next_idle_action = time.monotonic() + random.uniform(14.0, 24.0)

        # Drag vs click tracking
        self._dragging = False
        self._press_global = QPoint()
        self._press_pos = QPoint()
        self._drag_moved = False

        if config.start_peeking:
            self.animator.transition_to("peeking", allow_wake=False)

        self.apply_scale(config.cat_scale)
        self._place_initial_position()

        # ~30 FPS playback with smooth cross-fade interpolation
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._on_tick)
        self._anim_timer.start(33)

    def _apply_window_flags(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        if self.config.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def apply_config(self, config: SynaConfig) -> None:
        was_top = self.config.always_on_top
        self.config = config
        self.apply_scale(config.cat_scale)
        if was_top != config.always_on_top:
            pos = self.pos()
            self._apply_window_flags()
            self.move(pos)
            self.show()

    def apply_scale(self, scale: float) -> None:
        clamped = max(0.65, min(1.6, float(scale)))
        px = int(round(self._base_size * clamped))
        self.setFixedSize(px, px)
        if self.assets.has_assets:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            self._cached_dpr = dpr
            self.assets.precache_all(px, dpr)
        self.update()

    def _available_screen(self) -> QRect:
        screen = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

    def _place_initial_position(self) -> None:
        screens = QGuiApplication.screens()
        if self.config.cat_pos_x is not None and self.config.cat_pos_y is not None:
            saved_pt = QPoint(int(self.config.cat_pos_x), int(self.config.cat_pos_y))
            target_screen = QGuiApplication.screenAt(saved_pt)
            if target_screen is None and screens:
                # Monitor layout changed — fall back safely to primary screen
                target_screen = QGuiApplication.primaryScreen()
            avail = target_screen.availableGeometry() if target_screen else QRect(0, 0, 1920, 1080)
            x = max(avail.left(), min(saved_pt.x(), avail.right() - self.width()))
            y = max(avail.top(), min(saved_pt.y(), avail.bottom() - self.height()))
            self.move(x, y)
        else:
            avail = self._available_screen()
            self.move(avail.right() - self.width() - 36, avail.bottom() - self.height() + 8)

    # ------------------------------------------------------------------
    # State API (supports all 9 animations including waking_up)
    # ------------------------------------------------------------------
    @property
    def state(self) -> str:
        return self.animator.state

    def set_state(
        self,
        new_state: str,
        *,
        locked: bool = False,
        revert_after: Optional[float] = None,
        allow_wake: bool = True,
    ) -> None:
        target = "idle" if new_state == "sitting" else new_state
        self.animator.transition_to(
            target,
            locked=locked,
            revert_after=revert_after,
            revert_to="idle",
            allow_wake=allow_wake,
        )
        if target == "peeking":
            self._snap_to_bottom_edge()
        if target != "walking":
            self._walk_target_x = None
        self.update()

    def show_bubble(self, text: str, duration_ms: int = 3200) -> None:
        self.bubble.show_message(text, self.geometry(), duration_ms=duration_ms)

    def mark_interaction(self) -> None:
        self._last_interaction = time.monotonic()
        if self.animator.state == "sleeping" and not self.animator.locked:
            # Smoothly play waking_up -> idle transition!
            self.animator.transition_to("idle", allow_wake=True)
            self.show_bubble("*yawn* Good to see you!", duration_ms=2200)

    def _snap_to_bottom_edge(self) -> None:
        avail = self._available_screen()
        x = max(avail.left(), min(self.x(), avail.right() - self.width()))
        y = avail.bottom() - self.height() + int(self.height() * 0.03)
        self.move(x, y)

    def peek_at_bottom(self) -> None:
        self.mark_interaction()
        self.set_state("peeking", locked=False, allow_wake=False)
        self._snap_to_bottom_edge()
        self.show_bubble("Peekaboo! Need a paw?", duration_ms=2600)

    def start_walk_random(self) -> None:
        avail = self._available_screen()
        min_x = avail.left() + 20
        max_x = max(min_x + 40, avail.right() - self.width() - 20)
        target = random.randint(min_x, max_x)
        if abs(target - self.x()) < 90:
            target = min_x if self.x() > avail.center().x() else max_x
        self._facing = 1 if target > self.x() else -1
        self._walk_target_x = target
        self.set_state("walking", locked=False, allow_wake=False)

    # ------------------------------------------------------------------
    # Animation tick
    # ------------------------------------------------------------------
    def _on_tick(self) -> None:
        now = time.monotonic()
        dt = min(0.08, max(0.005, now - self._last_tick))
        self._last_tick = now
        self._t += dt

        self.animator.tick(dt)

        # Walking motion
        if self.animator.state == "walking" and self._walk_target_x is not None and not self._dragging:
            diff = self._walk_target_x - self.x()
            step = self._walk_speed * dt
            if abs(diff) <= step + 2:
                self.move(self._walk_target_x, self.y())
                self._walk_target_x = None
                self.set_state("idle", locked=False, allow_wake=False)
                self._next_idle_action = now + random.uniform(18.0, 32.0)
                self.position_changed.emit(self.x(), self.y())
            else:
                direction = 1 if diff > 0 else -1
                self._facing = direction
                self.move(self.x() + int(round(direction * step)), self.y())
                if self.bubble.isVisible():
                    self.bubble.move(
                        self.geometry().center().x() - self.bubble.width() // 2,
                        self.geometry().top() - self.bubble.height() + 18,
                    )

        # Calm, non-distracting autonomous idle behaviours
        if not self.animator.locked and not self._dragging and self.animator.state not in ("walking", "waking_up"):
            idle_for = now - self._last_interaction
            if (
                self.animator.state not in ("sleeping", "peeking")
                and self.config.auto_sleep_seconds > 0
                and idle_for >= self.config.auto_sleep_seconds
            ):
                self.set_state("sleeping", locked=False, allow_wake=False)
                self.show_bubble("Taking a short break...", duration_ms=3600)
            elif now >= self._next_idle_action and self.animator.state == "idle":
                self._next_idle_action = now + random.uniform(16.0, 30.0)
                choice = random.random()
                if self.config.idle_wandering and choice < 0.24:
                    self.start_walk_random()
                elif choice < 0.44:
                    self.set_state("looking_left", revert_after=random.uniform(2.2, 3.4))
                elif choice < 0.64:
                    self.set_state("looking_right", revert_after=random.uniform(2.2, 3.4))
                elif choice < 0.80:
                    self.set_state("curious", revert_after=random.uniform(2.4, 3.6))
                elif choice < 0.90:
                    self.set_state("happy", revert_after=2.2)

        self.update()

    # ------------------------------------------------------------------
    # Painting (fixed-size DPR-cached PNG sprites with eased cross-fade)
    # ------------------------------------------------------------------
    def _draw_sprite(self, painter: QPainter, state: str, pm, opacity: float) -> None:
        if pm is None or opacity <= 0.01:
            return
        painter.save()
        painter.setOpacity(opacity)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w = float(self.width())
        # Gentle, non-distorting life motion anchored cleanly to the floor baseline
        dy = 0.0
        if state == "idle":
            dy = math.sin(self._t * 2.0) * 1.2
        elif state == "happy":
            dy = -abs(math.sin(self._t * 5.0)) * 4.5
        elif state == "talking":
            dy = math.sin(self._t * 7.5) * 1.0
        elif state == "walking":
            dy = -abs(math.sin(self._t * 7.5)) * 2.2
        elif state == "sleeping":
            dy = math.sin(self._t * 1.2) * 0.7

        # Mirror walking frames around the normalised body_center_x so position never jumps
        if self._facing > 0 and state == "walking":
            pivot_x = (self.assets.body_center_x / max(1, self.assets.frame_size)) * w
            painter.translate(pivot_x * 2.0, dy)
            painter.scale(-1, 1)
            painter.drawPixmap(0, 0, pm)
        else:
            painter.translate(0.0, dy)
            painter.drawPixmap(0, 0, pm)
        painter.restore()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        if self.assets.has_assets:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            if abs(dpr - self._cached_dpr) > 0.01:
                self._cached_dpr = dpr
                self.assets.precache_all(self.width(), dpr)

            prev_state, prev_idx, curr_state, curr_idx, alpha = self.animator.render_indices()
            if prev_state is not None and alpha < 1.0:
                prev_pm = self.assets.get_cached_pixmap(prev_state, prev_idx, self.width(), dpr)
                self._draw_sprite(painter, prev_state, prev_pm, 1.0 - alpha)
            curr_pm = self.assets.get_cached_pixmap(curr_state, curr_idx, self.width(), dpr)
            self._draw_sprite(painter, curr_state, curr_pm, alpha)
        else:
            scale = self.width() / CatRenderer.LOGICAL_SIZE
            painter.scale(scale, scale)
            self.fallback_renderer.render(
                painter,
                state=self.animator.state,
                t=self._t,
                facing=self._facing,
                hovered=self._hovered,
            )
        painter.end()

    # ------------------------------------------------------------------
    # Mouse interaction
    # ------------------------------------------------------------------
    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.mark_interaction()
            self._dragging = True
            self._drag_moved = False
            self._press_global = event.globalPosition().toPoint()
            self._press_pos = self.pos()
            if self.animator.state == "walking":
                self.set_state("curious", revert_after=1.8, allow_wake=False)
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            delta = event.globalPosition().toPoint() - self._press_global
            if delta.manhattanLength() > 6:
                self._drag_moved = True
                target = self._press_pos + delta
                avail = self._available_screen()
                x = max(avail.left() - 20, min(target.x(), avail.right() - self.width() + 20))
                y = max(avail.top() - 10, min(target.y(), avail.bottom() - self.height() + 20))
                self.move(x, y)
                if self.bubble.isVisible():
                    self.bubble.move(
                        self.geometry().center().x() - self.bubble.width() // 2,
                        self.geometry().top() - self.bubble.height() + 18,
                    )
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            if self._drag_moved:
                self.position_changed.emit(self.x(), self.y())
                if self.animator.state == "peeking":
                    self._snap_to_bottom_edge()
            else:
                self.clicked.emit()
            event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.mark_interaction()
            self.set_state("happy", revert_after=2.4, allow_wake=False)
            self.show_bubble("Purr! Double-pets are the best!", duration_ms=2200)
            self.double_clicked.emit()
            event.accept()

    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        act_chat = QAction("Open Chat", menu)
        act_chat.triggered.connect(self.open_chat_requested.emit)
        menu.addAction(act_chat)
        menu.addSeparator()

        moods = menu.addMenu("Animations")
        for label, st in (
            ("Sitting Idle", "idle"),
            ("Sleeping", "sleeping"),
            ("Wake Up", "waking_up"),
            ("Peeking", "peeking"),
            ("Looking Left", "looking_left"),
            ("Looking Right", "looking_right"),
            ("Curious", "curious"),
            ("Happy", "happy"),
            ("Talking", "talking"),
            ("Thinking", "thinking"),
            ("Walking", "walking"),
        ):
            action = QAction(label, moods)
            if st == "peeking":
                action.triggered.connect(self.peek_at_bottom)
            elif st == "walking":
                action.triggered.connect(self.start_walk_random)
            else:
                action.triggered.connect(lambda _c=False, s=st: self._manual_state(s))
            moods.addAction(action)

        menu.addSeparator()
        act_wander = QAction("Idle Wandering", menu)
        act_wander.setCheckable(True)
        act_wander.setChecked(self.config.idle_wandering)
        act_wander.toggled.connect(self._toggle_wandering)
        menu.addAction(act_wander)

        act_voice = QAction("Voice Settings...", menu)
        act_voice.triggered.connect(self.open_voice_settings_requested.emit)
        menu.addAction(act_voice)

        act_settings = QAction("Settings && Memory...", menu)
        act_settings.triggered.connect(self.open_settings_requested.emit)
        menu.addAction(act_settings)

        menu.addSeparator()
        act_quit = QAction("Exit SYNA", menu)
        act_quit.triggered.connect(self.quit_requested.emit)
        menu.addAction(act_quit)

        menu.exec(global_pos)

    def _manual_state(self, state: str) -> None:
        self._last_interaction = time.monotonic()
        allow_wake = state not in ("sleeping", "waking_up")
        self.set_state(state, locked=False, allow_wake=allow_wake)

    def _toggle_wandering(self, enabled: bool) -> None:
        self.config.idle_wandering = enabled
