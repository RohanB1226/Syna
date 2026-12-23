"""Reference-faithful procedural renderer for SYNA's deep purple glowing cat.

Matches the reference character design consistently across all 9 animation states:
idle (alias: sitting), sleeping, peeking, walking, happy, curious, thinking,
talking, and waking_up.
"""

from __future__ import annotations

import math
from typing import Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

# Exact Reference Color Palette (deep velvet purple + soft lavender neon glow)
BODY_HIGHLIGHT = QColor("#3E266B")
BODY_MID = QColor("#251545")
BODY_DEEP = QColor("#150B2B")

LAVENDER_HALO = QColor(168, 85, 247, 56)
LAVENDER_RIM = QColor("#C084FC")
LAVENDER_BRIGHT = QColor("#E9D5FF")
EAR_GLOW_CENTER = QColor("#FFF0FF")
EAR_GLOW_MID = QColor("#F0B8FF")
EAR_GLOW_OUTER = QColor(192, 132, 252, 95)
STAR_CORE = QColor("#FFFFFF")

CAT_STATES = (
    "idle",
    "sleeping",
    "peeking",
    "walking",
    "happy",
    "curious",
    "thinking",
    "talking",
    "waking_up",
)


def _body_grad(x1: float, y1: float, x2: float, y2: float) -> QLinearGradient:
    grad = QLinearGradient(x1, y1, x2, y2)
    grad.setColorAt(0.0, BODY_HIGHLIGHT)
    grad.setColorAt(0.55, BODY_MID)
    grad.setColorAt(1.0, BODY_DEEP)
    return grad


def _glow_stroke(
    painter: QPainter,
    path: QPainterPath,
    core_width: float = 2.0,
    halo_extra: float = 7.5,
    color: QColor | None = None,
) -> None:
    base = color or LAVENDER_RIM
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for extra, alpha, col in (
        (halo_extra, 46, base),
        (halo_extra * 0.44, 118, base),
        (0.0, 242, LAVENDER_BRIGHT),
    ):
        pen = QPen(QColor(col.red(), col.green(), col.blue(), alpha), core_width + extra)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(path)
    painter.restore()


def _fill_with_lavender_glow(
    painter: QPainter,
    path: QPainterPath,
    fill_brush,
    core_width: float = 2.0,
    halo_extra: float = 9.0,
) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for extra, alpha in ((halo_extra, 44), (halo_extra * 0.46, 116)):
        pen = QPen(QColor(192, 132, 252, alpha), core_width + extra)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawPath(path)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(fill_brush)
    painter.drawPath(path)

    rim = QPen(QColor(224, 198, 255, 225), core_width)
    rim.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    rim.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(rim)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)
    painter.restore()


def _draw_star(painter: QPainter, cx: float, cy: float, size: float, glow: bool = True) -> None:
    painter.save()
    if glow:
        aura = QRadialGradient(cx, cy, size * 2.2)
        aura.setColorAt(0.0, QColor(245, 225, 255, 220))
        aura.setColorAt(0.45, QColor(192, 132, 252, 115))
        aura.setColorAt(1.0, QColor(168, 85, 247, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(aura)
        painter.drawEllipse(QPointF(cx, cy), size * 2.2, size * 2.2)

    star = QPainterPath()
    star.moveTo(cx, cy - size)
    star.quadTo(cx, cy, cx + size, cy)
    star.quadTo(cx, cy, cx, cy + size)
    star.quadTo(cx, cy, cx - size, cy)
    star.quadTo(cx, cy, cx, cy - size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(STAR_CORE)
    painter.drawPath(star)
    painter.restore()


def draw_neon_cat_head_icon(
    painter: QPainter,
    size: float,
    mood: str = "idle",
    t: float = 0.0,
) -> None:
    """Signature glowing lavender-outline cat-head icon matching the reference UI."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 64.0
    painter.scale(s, s)

    bg = QRadialGradient(32, 34, 30)
    bg.setColorAt(0.0, QColor(168, 85, 247, 88))
    bg.setColorAt(0.65, QColor(124, 58, 237, 26))
    bg.setColorAt(1.0, QColor(124, 58, 237, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(bg)
    painter.drawEllipse(QPointF(32, 34), 30, 30)

    head = QPainterPath()
    head.moveTo(14, 29)
    head.lineTo(13, 12)
    head.quadTo(13, 9, 17, 11)
    head.lineTo(25, 19)
    head.quadTo(32, 17, 39, 19)
    head.lineTo(47, 11)
    head.quadTo(51, 9, 51, 12)
    head.lineTo(50, 29)
    head.cubicTo(55, 43, 46, 53, 32, 53)
    head.cubicTo(18, 53, 9, 43, 14, 29)
    head.closeSubpath()

    _fill_with_lavender_glow(painter, head, _body_grad(32, 12, 32, 54), core_width=2.2, halo_extra=7.0)

    # Inner ears nestled cleanly inside outline
    painter.setPen(Qt.PenStyle.NoPen)
    for ex, sign in ((19.6, -1), (44.4, 1)):
        ear = QPainterPath()
        ear.moveTo(ex - sign * 2.4, 22.8)
        ear.lineTo(ex - sign * 2.6, 16.8)
        ear.lineTo(ex + sign * 2.1, 21.2)
        ear.closeSubpath()
        painter.setBrush(QColor(245, 208, 254, 175))
        painter.drawPath(ear)

    # Whiskers
    whisk = QPainterPath()
    whisk.moveTo(15, 37); whisk.lineTo(7, 35.5)
    whisk.moveTo(15, 41); whisk.lineTo(7, 42.5)
    whisk.moveTo(49, 37); whisk.lineTo(57, 35.5)
    whisk.moveTo(49, 41); whisk.lineTo(57, 42.5)
    _glow_stroke(painter, whisk, core_width=1.4, halo_extra=3.0)

    # Eyes
    if mood == "sleeping":
        eyes = QPainterPath()
        eyes.moveTo(20, 35); eyes.quadTo(24.5, 39.5, 29, 35)
        eyes.moveTo(35, 35); eyes.quadTo(39.5, 39.5, 44, 35)
        _glow_stroke(painter, eyes, core_width=2.0, halo_extra=3.8)
    elif mood == "happy":
        eyes = QPainterPath()
        eyes.moveTo(20, 36); eyes.quadTo(24.5, 30.5, 29, 36)
        eyes.moveTo(35, 36); eyes.quadTo(39.5, 30.5, 44, 36)
        _glow_stroke(painter, eyes, core_width=2.1, halo_extra=4.0)
    else:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(LAVENDER_BRIGHT)
        painter.drawEllipse(QPointF(24.5, 34.5), 3.1, 3.6)
        painter.drawEllipse(QPointF(39.5, 34.5), 3.1, 3.6)

    mouth = QPainterPath()
    mouth.moveTo(29.2, 41.0); mouth.quadTo(30.6, 43.2, 32.0, 41.0)
    mouth.quadTo(33.4, 43.2, 34.8, 41.0)
    _glow_stroke(painter, mouth, core_width=1.4, halo_extra=2.8)
    painter.restore()


class CatRenderer:
    """Renders SYNA consistently inside a 180x180 logical coordinate space."""

    LOGICAL_SIZE = 180.0

    def render(
        self,
        painter: QPainter,
        state: str,
        t: float,
        blink: float = 0.0,
        mouth_open: float = 0.0,
        facing: int = 1,
        hovered: bool = False,
        transition_pop: float = 1.0,
        look_offset: Tuple[float, float] = (0.0, 0.0),
        progress: float = 0.0,
    ) -> None:
        norm_state = "idle" if state == "sitting" else state
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if abs(transition_pop - 1.0) > 0.002:
            cx, cy = 92.0, 152.0 if norm_state != "peeking" else 179.0
            painter.translate(cx, cy)
            painter.scale(
                transition_pop,
                2.0 - transition_pop if transition_pop < 1.0 else transition_pop,
            )
            painter.translate(-cx, -cy)

        if norm_state == "sleeping":
            self._draw_sleeping(painter, t)
        elif norm_state == "waking_up":
            self._draw_waking_up(painter, t, progress)
        elif norm_state == "peeking":
            self._draw_peeking(painter, t, blink, look_offset, progress)
        elif norm_state == "walking":
            self._draw_walking(painter, t, blink, facing)
        elif norm_state == "happy":
            bounce = abs(math.sin(t * 5.8))
            self._draw_front_cat(
                painter,
                t,
                blink=0.0,
                mouth_open=0.0,
                head_tilt=math.sin(t * 4.4) * 3.8,
                look_offset=(0.0, 0.0),
                hop_y=-bounce * 11.5,
                paw_mode="sit",
                tail_speed=6.2,
                happy_eyes=True,
                smile_wide=True,
            )
            self._draw_energy_ticks(painter, t)
        elif norm_state == "curious":
            self._draw_front_cat(
                painter,
                t,
                blink=blink,
                mouth_open=0.0,
                head_tilt=12.5 + math.sin(t * 2.2) * 1.8,
                look_offset=(look_offset[0] + 1.5, look_offset[1] - 1.0),
                hop_y=0.0,
                paw_mode="curious",
                tail_speed=2.4,
                happy_eyes=False,
            )
            self._draw_question_mark(painter, t)
        elif norm_state == "thinking":
            self._draw_front_cat(
                painter,
                t,
                blink=blink,
                mouth_open=0.0,
                head_tilt=-8.5 + math.sin(t * 1.6) * 1.8,
                look_offset=(2.4, -3.4),
                hop_y=0.0,
                paw_mode="thinking",
                tail_speed=1.7,
                happy_eyes=False,
            )
            self._draw_thought_dots(painter, t)
        elif norm_state == "talking":
            bob = math.sin(t * 9.0) * 1.6
            self._draw_front_cat(
                painter,
                t,
                blink=blink,
                mouth_open=max(0.22, mouth_open),
                head_tilt=math.sin(t * 3.8) * 3.0,
                look_offset=look_offset,
                hop_y=bob,
                paw_mode="sit",
                tail_speed=3.8,
                happy_eyes=False,
            )
            self._draw_sound_arcs(painter, t)
        else:
            # idle
            self._draw_front_cat(
                painter,
                t,
                blink=blink,
                mouth_open=0.0,
                head_tilt=math.sin(t * 1.1) * 1.4,
                look_offset=look_offset,
                hop_y=0.0,
                paw_mode="sit",
                tail_speed=2.0,
                happy_eyes=False,
            )

        if hovered and norm_state not in ("happy", "sleeping", "waking_up"):
            self._draw_energy_ticks(painter, t)

        painter.restore()

    # ------------------------------------------------------------------
    # Shared Reference Anatomy
    # ------------------------------------------------------------------
    def _draw_ground_aura(self, painter: QPainter, cx: float, cy: float, rx: float, ry: float, scale: float = 1.0) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        glow = QRadialGradient(cx, cy, rx * scale * 1.42)
        glow.setColorAt(0.0, QColor(192, 132, 252, int(105 * scale)))
        glow.setColorAt(0.55, QColor(147, 51, 234, int(44 * scale)))
        glow.setColorAt(1.0, QColor(147, 51, 234, 0))
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(cx, cy), rx * scale * 1.42, ry * scale * 2.0)

        painter.setBrush(QColor(9, 4, 22, int(125 * scale)))
        painter.drawEllipse(QPointF(cx, cy), rx * scale * 0.85, ry * scale * 0.85)
        painter.restore()

    def _draw_ear(self, painter: QPainter, bx: float, by: float, side: int, twitch: float = 0.0) -> None:
        painter.save()
        painter.translate(bx, by)
        painter.rotate(side * 12.0 + twitch)

        outer = QPainterPath()
        outer.moveTo(-17, 11)
        outer.quadTo(-13, -19, 0, -29)
        outer.quadTo(13, -18, 17, 11)
        outer.closeSubpath()
        _fill_with_lavender_glow(painter, outer, _body_grad(0, -28, 0, 12), core_width=2.0, halo_extra=8.0)

        # Signature radiant glowing lavender-white inner ear triangle
        inner_glow = QRadialGradient(0, -2, 17)
        inner_glow.setColorAt(0.0, EAR_GLOW_CENTER)
        inner_glow.setColorAt(0.45, EAR_GLOW_MID)
        inner_glow.setColorAt(0.88, EAR_GLOW_OUTER)
        inner_glow.setColorAt(1.0, QColor(192, 132, 252, 0))

        inner = QPainterPath()
        inner.moveTo(-10, 6)
        inner.quadTo(-6, -13, 0, -19)
        inner.quadTo(6.5, -12.5, 10, 6)
        inner.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(inner_glow)
        painter.drawPath(inner)
        painter.restore()

    def _draw_star_pendant(self, painter: QPainter, cx: float, cy: float, t: float) -> None:
        painter.save()
        band = QPainterPath()
        band.addRoundedRect(QRectF(cx - 21.5, cy - 3.0, 43.0, 6.8), 3.4, 3.4)
        painter.setBrush(QColor("#1D1038"))
        painter.setPen(QPen(QColor(216, 180, 254, 195), 1.5))
        painter.drawPath(band)

        pulse = 1.0 + 0.08 * math.sin(t * 3.8)
        aura = QRadialGradient(cx, cy + 9.0, 17 * pulse)
        aura.setColorAt(0.0, QColor(250, 232, 255, 230))
        aura.setColorAt(0.42, QColor(192, 132, 252, 130))
        aura.setColorAt(1.0, QColor(168, 85, 247, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(aura)
        painter.drawEllipse(QPointF(cx, cy + 9.0), 17 * pulse, 17 * pulse)

        painter.setBrush(QColor("#C084FC"))
        painter.setPen(QPen(QColor("#FDF4FF"), 1.4))
        painter.drawEllipse(QPointF(cx, cy + 8.5), 7.2, 7.2)
        _draw_star(painter, cx, cy + 8.5, 5.2 * pulse, glow=False)
        painter.restore()

    def _draw_face(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        blink: float,
        mouth_open: float,
        look_offset: Tuple[float, float],
        happy_eyes: bool = False,
        sleeping: bool = False,
        sleepy_ratio: float = 0.0,
        smile_wide: bool = False,
    ) -> None:
        # Soft luminous cheeks
        painter.save()
        for side in (-1, 1):
            blush = QRadialGradient(cx + side * 24, cy + 8, 12)
            blush.setColorAt(0.0, QColor(232, 121, 249, 108))
            blush.setColorAt(1.0, QColor(232, 121, 249, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(blush)
            painter.drawEllipse(QPointF(cx + side * 24, cy + 8), 12, 6.8)
        painter.restore()

        effective_blink = max(blink, sleepy_ratio)
        if sleeping:
            arc = QPainterPath()
            arc.moveTo(cx - 22, cy + 1); arc.quadTo(cx - 13, cy + 8.0, cx - 4, cy + 1)
            arc.moveTo(cx + 4, cy + 1); arc.quadTo(cx + 13, cy + 8.0, cx + 22, cy + 1)
            _glow_stroke(painter, arc, core_width=2.5, halo_extra=4.8)
        elif happy_eyes:
            arc = QPainterPath()
            arc.moveTo(cx - 25, cy + 2.5); arc.quadTo(cx - 15.5, cy - 11.5, cx - 6, cy + 2.5)
            arc.moveTo(cx + 6, cy + 2.5); arc.quadTo(cx + 15.5, cy - 11.5, cx + 25, cy + 2.5)
            _glow_stroke(painter, arc, core_width=2.9, halo_extra=5.8)
        elif effective_blink >= 0.85:
            arc = QPainterPath()
            arc.moveTo(cx - 23, cy + 1); arc.quadTo(cx - 15, cy + 6.5, cx - 7, cy + 1)
            arc.moveTo(cx + 7, cy + 1); arc.quadTo(cx + 15, cy + 6.5, cx + 23, cy + 1)
            _glow_stroke(painter, arc, core_width=2.6, halo_extra=5.0)
        else:
            open_r = max(0.22, 1.0 - effective_blink)
            lx, ly = look_offset
            for side in (-1, 1):
                ex = cx + side * 16.0 + max(-2.0, min(2.0, lx * 0.7))
                ey = cy - 1.0 + max(-1.8, min(1.8, ly * 0.7))
                eg = QRadialGradient(ex, ey, 14)
                eg.setColorAt(0.0, QColor(245, 215, 255, 165))
                eg.setColorAt(0.6, QColor(192, 132, 252, 62))
                eg.setColorAt(1.0, QColor(168, 85, 247, 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(eg)
                painter.drawEllipse(QPointF(ex, ey), 14, 14 * open_r)

                iris = QRadialGradient(ex, ey + 2, 9.5)
                iris.setColorAt(0.0, QColor("#FFFFFF"))
                iris.setColorAt(0.55, QColor("#EAD8FF"))
                iris.setColorAt(1.0, QColor("#C084FC"))
                painter.setBrush(iris)
                painter.drawEllipse(QPointF(ex, ey), 7.9, 9.0 * open_r)

                px = ex + max(-2.0, min(2.0, lx))
                py = ey + max(-1.8, min(1.8, ly)) * open_r
                painter.setBrush(QColor("#1B0D35"))
                painter.drawEllipse(QPointF(px, py), 4.7, 5.7 * open_r)

                painter.setBrush(QColor(255, 255, 255, 252))
                painter.drawEllipse(QPointF(px - 2.1, py - 2.6 * open_r), 2.3, max(1.0, 2.3 * open_r))
                painter.drawEllipse(QPointF(px + 2.0, py + 2.0 * open_r), 1.15, max(0.7, 1.15 * open_r))

        # Tiny glowing nose
        painter.save()
        nose = QPainterPath()
        nose.moveTo(cx - 2.8, cy + 5.8)
        nose.quadTo(cx, cy + 4.4, cx + 2.8, cy + 5.8)
        nose.quadTo(cx, cy + 8.8, cx - 2.8, cy + 5.8)
        painter.setBrush(QColor("#F5D0FE"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(nose)
        painter.restore()

        # Tiny expressive mouth
        if mouth_open > 0.08:
            mh = 2.6 + mouth_open * 6.5
            m = QPainterPath()
            m.moveTo(cx - 6.0, cy + 10.2)
            m.quadTo(cx, cy + 10.2 + mh * 1.32, cx + 6.0, cy + 10.2)
            m.quadTo(cx, cy + 8.6, cx - 6.0, cy + 10.2)
            painter.save()
            painter.setBrush(QColor("#C084FC"))
            painter.setPen(QPen(QColor("#FDF4FF"), 1.3))
            painter.drawPath(m)
            painter.restore()
        else:
            mw = 7.2 if smile_wide else 6.0
            m = QPainterPath()
            m.moveTo(cx - mw, cy + 9.4)
            m.quadTo(cx - mw * 0.48, cy + 13.6, cx, cy + 9.6)
            m.quadTo(cx + mw * 0.48, cy + 13.6, cx + mw, cy + 9.4)
            _glow_stroke(painter, m, core_width=1.6, halo_extra=2.8)

        # Delicate glowing whiskers
        whisk = QPainterPath()
        for side in (-1, 1):
            whisk.moveTo(cx + side * 28, cy + 3)
            whisk.lineTo(cx + side * 44, cy + 0.5)
            whisk.moveTo(cx + side * 28, cy + 8)
            whisk.lineTo(cx + side * 45, cy + 9.8)
        _glow_stroke(painter, whisk, core_width=1.1, halo_extra=2.4)

    def _draw_tail_front(self, painter: QPainter, t: float, speed: float = 2.0) -> None:
        sway = math.sin(t * speed) * 9.5
        painter.save()
        tail = QPainterPath()
        tail.moveTo(64, 138)
        tail.cubicTo(20, 132 + sway * 0.35, 18 - sway * 0.5, 82, 42 - sway * 0.75, 72)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for alpha, w in ((44, 27.0), (114, 20.5)):
            p = QPen(QColor(192, 132, 252, alpha), w)
            p.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(p)
            painter.drawPath(tail)

        p_rim = QPen(QColor(224, 198, 255, 215), 17.0)
        p_rim.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(p_rim)
        painter.drawPath(tail)

        p_body = QPen(BODY_MID, 12.6)
        p_body.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(p_body)
        painter.drawPath(tail)

        tip_x, tip_y = 42 - sway * 0.75, 72
        tip_g = QRadialGradient(tip_x, tip_y, 12)
        tip_g.setColorAt(0.0, QColor(245, 215, 255, 215))
        tip_g.setColorAt(1.0, QColor(192, 132, 252, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tip_g)
        painter.drawEllipse(QPointF(tip_x, tip_y), 12, 12)
        painter.restore()

    def _draw_front_cat(
        self,
        painter: QPainter,
        t: float,
        blink: float,
        mouth_open: float,
        head_tilt: float,
        look_offset: Tuple[float, float],
        hop_y: float,
        paw_mode: str,
        tail_speed: float,
        happy_eyes: bool,
        smile_wide: bool = False,
        sleepy_ratio: float = 0.0,
    ) -> None:
        breath = math.sin(t * 2.2) * 1.4
        scale_sh = max(0.68, 1.0 + hop_y / 40.0)
        self._draw_ground_aura(painter, 92, 155, 45, 10, scale=scale_sh)

        painter.save()
        painter.translate(0, hop_y)

        self._draw_tail_front(painter, t, speed=tail_speed)

        body = QPainterPath()
        body.addRoundedRect(QRectF(58, 95 - breath * 0.4, 68, 57 + breath * 0.4), 30, 29)
        _fill_with_lavender_glow(painter, body, _body_grad(92, 92, 92, 154), core_width=2.1, halo_extra=9.5)

        chest = QRadialGradient(92, 118, 23)
        chest.setColorAt(0.0, QColor(192, 132, 252, 68))
        chest.setColorAt(1.0, QColor(192, 132, 252, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(chest)
        painter.drawEllipse(QPointF(92, 118), 23, 22)

        # Paws
        if paw_mode == "thinking":
            p_l = QPainterPath(); p_l.addEllipse(QPointF(78, 148), 9.5, 7.6)
            _fill_with_lavender_glow(painter, p_l, _body_grad(78, 140, 78, 156), core_width=1.8, halo_extra=5.2)
            tap = math.sin(t * 5.6) * 1.8
            p_r = QPainterPath(); p_r.addEllipse(QPointF(108, 114 + tap), 8.2, 9.6)
            _fill_with_lavender_glow(painter, p_r, _body_grad(108, 104, 108, 124), core_width=1.8, halo_extra=5.2)
        elif paw_mode == "curious":
            p_l = QPainterPath(); p_l.addEllipse(QPointF(78, 148), 9.5, 7.6)
            _fill_with_lavender_glow(painter, p_l, _body_grad(78, 140, 78, 156), core_width=1.8, halo_extra=5.2)
            p_r = QPainterPath(); p_r.addEllipse(QPointF(110, 134 + math.sin(t * 3.0) * 1.8), 8.6, 10.2)
            _fill_with_lavender_glow(painter, p_r, _body_grad(110, 124, 110, 144), core_width=1.8, halo_extra=5.2)
        elif paw_mode == "stretch":
            for px in (74, 110):
                paw = QPainterPath()
                paw.addEllipse(QPointF(px, 146), 11.5, 7.2)
                _fill_with_lavender_glow(painter, paw, _body_grad(px, 139, px, 153), core_width=1.9, halo_extra=5.6)
        else:
            for px in (79, 105):
                paw = QPainterPath()
                paw.addEllipse(QPointF(px, 148), 9.5, 7.6)
                _fill_with_lavender_glow(painter, paw, _body_grad(px, 140, px, 156), core_width=1.9, halo_extra=5.8)

        painter.save()
        painter.translate(92, 74 - breath * 0.6)
        painter.rotate(head_tilt)

        ear_l = math.sin(t * 7.2) * 3.0 if math.sin(t * 0.85) > 0.94 else 0.0
        ear_r = -math.sin(t * 7.5) * 3.0 if math.sin(t * 0.72 + 1.4) > 0.94 else 0.0
        self._draw_ear(painter, -27, -23, side=-1, twitch=ear_l)
        self._draw_ear(painter, 27, -23, side=1, twitch=ear_r)

        head = QPainterPath()
        head.addEllipse(QPointF(0, 0), 40.5, 33.5)
        _fill_with_lavender_glow(painter, head, _body_grad(0, -34, 0, 34), core_width=2.2, halo_extra=10.0)

        crown = QRadialGradient(-10, -18, 22)
        crown.setColorAt(0.0, QColor(233, 213, 255, 76))
        crown.setColorAt(1.0, QColor(233, 213, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(crown)
        painter.drawEllipse(QPointF(-10, -18), 22, 12)

        self._draw_face(
            painter,
            0,
            2,
            blink=blink,
            mouth_open=mouth_open,
            look_offset=look_offset,
            happy_eyes=happy_eyes,
            sleepy_ratio=sleepy_ratio,
            smile_wide=smile_wide,
        )
        painter.restore()

        # Draw collar star pendant cleanly above chin edge so it glows prominently
        self._draw_star_pendant(painter, 92, 105 - breath * 0.25, t)
        painter.restore()

    # ------------------------------------------------------------------
    # Sleeping & Waking Up
    # ------------------------------------------------------------------
    def _draw_sleeping(self, painter: QPainter, t: float, z_opacity: float = 1.0) -> None:
        breath = math.sin(t * 1.45) * 2.4
        self._draw_ground_aura(painter, 92, 152, 54, 11, scale=1.0)

        painter.save()
        tail = QPainterPath()
        tail.moveTo(132, 134)
        tail.cubicTo(155, 136, 155, 113, 130, 115)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for alpha, w in ((44, 24.0), (112, 18.0)):
            p = QPen(QColor(192, 132, 252, alpha), w)
            p.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(p)
            painter.drawPath(tail)
        p_rim = QPen(QColor(224, 198, 255, 205), 14.5)
        p_rim.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(p_rim)
        painter.drawPath(tail)
        p_body = QPen(BODY_MID, 10.5)
        p_body.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(p_body)
        painter.drawPath(tail)
        painter.restore()

        torso = QPainterPath()
        torso.addEllipse(QPointF(94, 126 - breath * 0.4), 48, 28 + breath * 0.45)
        _fill_with_lavender_glow(painter, torso, _body_grad(94, 96, 94, 154), core_width=2.1, halo_extra=9.5)

        paw = QPainterPath()
        paw.addEllipse(QPointF(68, 146), 16, 8.2)
        _fill_with_lavender_glow(painter, paw, _body_grad(68, 138, 68, 154), core_width=1.8, halo_extra=5.2)

        painter.save()
        painter.translate(72, 118 - breath * 0.25)
        painter.rotate(-6)
        self._draw_ear(painter, -22, -20, side=-1)
        self._draw_ear(painter, 21, -22, side=1)
        head = QPainterPath()
        head.addEllipse(QPointF(0, 0), 34, 27)
        _fill_with_lavender_glow(painter, head, _body_grad(0, -28, 0, 28), core_width=2.1, halo_extra=9.0)
        self._draw_face(painter, 0, 2, blink=1.0, mouth_open=0.0, look_offset=(0, 0), sleeping=True)
        painter.restore()

        # Glowing star pendant nestled softly beneath sleeping chin
        self._draw_star_pendant(painter, 80, 138, t)

        if z_opacity > 0.05:
            for i in range(3):
                phase = (t * 0.44 + i * 0.33) % 1.0
                zx = 108 + phase * 30 + math.sin(phase * 5.0 + i) * 4.0
                zy = 94 - phase * 58
                alpha = int(math.sin(phase * math.pi) * 250 * z_opacity)
                sz = 8.5 + phase * 9.5

                z_path = QPainterPath()
                z_path.moveTo(zx - sz * 0.48, zy - sz * 0.52)
                z_path.lineTo(zx + sz * 0.48, zy - sz * 0.52)
                z_path.lineTo(zx - sz * 0.48, zy + sz * 0.52)
                z_path.lineTo(zx + sz * 0.48, zy + sz * 0.52)

                painter.save()
                painter.setBrush(Qt.BrushStyle.NoBrush)
                for w_extra, a_scale, col in ((6.0, 0.38, LAVENDER_RIM), (2.6, 0.72, LAVENDER_RIM), (0.0, 1.0, LAVENDER_BRIGHT)):
                    pen = QPen(QColor(col.red(), col.green(), col.blue(), int(alpha * a_scale)), 2.8 + phase * 1.0 + w_extra)
                    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                    painter.setPen(pen)
                    painter.drawPath(z_path)
                painter.restore()

    def _draw_waking_up(self, painter: QPainter, t: float, progress: float) -> None:
        """Smooth curled-sleeping -> sleepy stretch -> bright awake transition."""
        p = max(0.0, min(1.0, progress))
        if p < 0.28:
            # Fading Z's, slight stir
            self._draw_sleeping(painter, t, z_opacity=max(0.0, 1.0 - p / 0.28))
            return
        if p < 0.68:
            # Rising with cute sleepy half-closed eyes & tiny paw stretch
            sub = (p - 0.28) / 0.40
            sleepy = 0.72 * (1.0 - sub * 0.65)
            mouth = 0.45 * math.sin(sub * math.pi)  # cute little yawn!
            hop = -4.0 * math.sin(sub * math.pi)
            self._draw_front_cat(
                painter,
                t,
                blink=0.0,
                mouth_open=mouth,
                head_tilt=-6.0 * (1.0 - sub),
                look_offset=(0.0, -1.0),
                hop_y=hop,
                paw_mode="stretch",
                tail_speed=2.6,
                happy_eyes=False,
                sleepy_ratio=sleepy,
            )
            return
        # Bright perk-up awake finale with happy sparkle
        sub = (p - 0.68) / 0.32
        hop = -6.0 * math.sin(sub * math.pi)
        self._draw_front_cat(
            painter,
            t,
            blink=0.0,
            mouth_open=0.0,
            head_tilt=math.sin(sub * math.pi) * 4.0,
            look_offset=(0.0, 0.0),
            hop_y=hop,
            paw_mode="sit",
            tail_speed=4.2,
            happy_eyes=(sub < 0.65),
        )
        _draw_star(painter, 142, 42 - sub * 6.0, 5.5, glow=True)

    # ------------------------------------------------------------------
    # Peeking & Walking
    # ------------------------------------------------------------------
    def _draw_peeking(
        self,
        painter: QPainter,
        t: float,
        blink: float,
        look_offset: Tuple[float, float],
        progress: float = 1.0,
    ) -> None:
        bob = math.sin(t * 2.0) * 2.5
        rise = (1.0 - max(0.0, min(1.0, progress))) * 28.0 if 0.0 < progress < 1.0 else 0.0
        auto_lx = math.sin(t * 0.9) * 2.2 + look_offset[0]
        auto_ly = -1.4 + look_offset[1]

        painter.save()
        painter.setClipRect(QRectF(0, 0, 180, 179))
        painter.translate(90, 160 + bob + rise)

        ear_l = math.sin(t * 7.8) * 3.5 if math.sin(t * 0.75) > 0.93 else 0.0
        self._draw_ear(painter, -30, -34, side=-1, twitch=ear_l)
        self._draw_ear(painter, 30, -34, side=1)

        head = QPainterPath()
        head.addEllipse(QPointF(0, -2), 45, 37)
        _fill_with_lavender_glow(painter, head, _body_grad(0, -40, 0, 32), core_width=2.3, halo_extra=10.0)
        self._draw_face(painter, 0, -2, blink=blink, mouth_open=0.0, look_offset=(auto_lx, auto_ly))

        paw_y = 14 - bob * 0.7
        for px in (-27, 27):
            paw = QPainterPath()
            paw.addEllipse(QPointF(px, paw_y), 11.5, 8.2)
            _fill_with_lavender_glow(painter, paw, _body_grad(px, paw_y - 8, px, paw_y + 8), core_width=2.0, halo_extra=5.5)
        painter.restore()

    def _draw_walking(self, painter: QPainter, t: float, blink: float, facing: int) -> None:
        stride = math.sin(t * 8.6)
        stride_opp = math.sin(t * 8.6 + math.pi)
        bob = abs(math.cos(t * 8.6)) * 3.8

        self._draw_ground_aura(painter, 90, 154, 46, 10, scale=0.95 - bob * 0.02)

        painter.save()
        if facing < 0:
            painter.translate(180, 0)
            painter.scale(-1, 1)
        painter.translate(0, -bob)

        sway = math.sin(t * 6.5) * 11.0
        tail = QPainterPath()
        tail.moveTo(52, 114)
        tail.cubicTo(22, 106, 18 + sway * 0.5, 68, 36 + sway, 58)
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for alpha, w in ((44, 24.0), (112, 18.0)):
            p = QPen(QColor(192, 132, 252, alpha), w)
            p.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(p)
            painter.drawPath(tail)
        p_rim = QPen(QColor(224, 198, 255, 210), 15.0)
        p_rim.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(p_rim)
        painter.drawPath(tail)
        p_body = QPen(BODY_MID, 11.0)
        p_body.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(p_body)
        painter.drawPath(tail)
        painter.restore()

        for lx, ang in ((66, stride_opp * 23.0), (104, stride * 23.0)):
            painter.save()
            painter.translate(lx, 129)
            painter.rotate(ang)
            leg = QPainterPath(); leg.addRoundedRect(QRectF(-7, 0, 14, 24), 7, 7)
            _fill_with_lavender_glow(painter, leg, BODY_DEEP, core_width=1.6, halo_extra=4.0)
            painter.restore()

        torso = QPainterPath()
        torso.addRoundedRect(QRectF(48, 99, 76, 37), 19, 18)
        _fill_with_lavender_glow(painter, torso, _body_grad(86, 98, 86, 138), core_width=2.1, halo_extra=9.0)

        for lx, ang in ((60, stride * 25.0), (98, stride_opp * 25.0)):
            painter.save()
            painter.translate(lx, 127)
            painter.rotate(ang)
            leg = QPainterPath(); leg.addRoundedRect(QRectF(-7.5, 0, 15, 25), 7.5, 7.5)
            _fill_with_lavender_glow(painter, leg, _body_grad(0, 0, 0, 25), core_width=1.9, halo_extra=5.0)
            painter.restore()

        self._draw_star_pendant(painter, 108, 106, t)

        painter.save()
        painter.translate(114, 77 + math.sin(t * 8.6) * 1.4)
        painter.rotate(4.0 + math.sin(t * 4.5) * 2.2)
        self._draw_ear(painter, -20, -22, side=-1)
        self._draw_ear(painter, 18, -22, side=1)
        head = QPainterPath(); head.addEllipse(QPointF(0, 0), 34, 29)
        _fill_with_lavender_glow(painter, head, _body_grad(0, -30, 0, 30), core_width=2.1, halo_extra=9.5)
        self._draw_face(painter, 4, 2, blink=blink, mouth_open=0.0, look_offset=(2.0, 0.0))
        painter.restore()
        painter.restore()

    # ------------------------------------------------------------------
    # Luminous FX
    # ------------------------------------------------------------------
    def _draw_energy_ticks(self, painter: QPainter, t: float) -> None:
        pulse = math.sin(t * 5.0) * 1.8
        ticks = QPainterPath()
        ticks.moveTo(46, 30 + pulse); ticks.lineTo(35, 16 + pulse)
        ticks.moveTo(39, 41 + pulse * 0.6); ticks.lineTo(25, 33 + pulse * 0.6)
        ticks.moveTo(38, 53); ticks.lineTo(24, 51)
        _glow_stroke(painter, ticks, core_width=2.8, halo_extra=6.0)
        _draw_star(painter, 146, 40 + math.sin(t * 4.2) * 3.5, 6.2, glow=True)

    def _draw_question_mark(self, painter: QPainter, t: float) -> None:
        fy = math.sin(t * 3.4) * 4.2
        qx, qy = 152.0, 29.0 + fy
        q_path = QPainterPath()
        q_path.moveTo(qx - 6.5, qy - 5.0)
        q_path.cubicTo(qx - 6.5, qy - 15.0, qx + 8.5, qy - 15.0, qx + 7.5, qy - 5.0)
        q_path.cubicTo(qx + 7.0, qy, qx + 0.5, qy + 0.5, qx + 0.5, qy + 6.0)
        _glow_stroke(painter, q_path, core_width=3.4, halo_extra=6.5)
        _draw_star(painter, qx + 0.5, qy + 14.0, 3.6, glow=True)

    def _draw_thought_dots(self, painter: QPainter, t: float) -> None:
        painter.save()
        for idx, (x, y, r) in enumerate(((130, 68, 4.0), (139, 55, 5.4))):
            glow = QPainterPath()
            glow.addEllipse(QPointF(x, y + math.sin(t * 3.0 + idx) * 2.0), r, r)
            _fill_with_lavender_glow(painter, glow, QColor(42, 26, 74, 225), core_width=1.4, halo_extra=4.5)

        cy = 32 + math.sin(t * 2.6) * 2.2
        cloud = QPainterPath()
        cloud.addRoundedRect(QRectF(126, cy - 11, 42, 22), 11, 11)
        _fill_with_lavender_glow(painter, cloud, QColor(28, 18, 52, 235), core_width=1.6, halo_extra=6.0)
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            bounce = max(0.0, math.sin(t * 6.0 - i * 1.1)) * 3.0
            painter.setBrush(LAVENDER_BRIGHT if i == 1 else LAVENDER_RIM)
            painter.drawEllipse(QPointF(137 + i * 10, cy - bounce), 2.8, 2.8)
        painter.restore()

    def _draw_sound_arcs(self, painter: QPainter, t: float) -> None:
        painter.save()
        cx, cy = 136.0, 58.0
        for i in range(3):
            phase = (t * 2.4 + i * 0.33) % 1.0
            radius = 10 + phase * 24
            alpha = int((1.0 - phase * 0.85) * 240)
            arc = QPainterPath()
            rect = QRectF(cx - radius * 0.25, cy - radius * 0.6, radius, radius * 1.2)
            arc.arcMoveTo(rect, -38)
            arc.arcTo(rect, -38, 76)
            _glow_stroke(painter, arc, core_width=2.2, halo_extra=4.5, color=QColor(192, 132, 252, alpha))
        painter.restore()
