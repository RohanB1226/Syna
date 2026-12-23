"""Normalise all SYNA character PNG frames to one consistent apparent scale.

Uses `assets/character/_extracted/hero_idle.png` as the master visual scale
reference. Every pose is uniformly scaled (preserving aspect ratio, zero
distortion, zero cropping of ears/tail/paws/glow/Z's), aligned by its face/body
horizontal center X and a shared ground baseline Y, and exported to a fixed
256x256 RGBA PNG canvas across every animation state folder.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

ROOT = Path(__file__).resolve().parent.parent
ASSETS_ROOT = ROOT / "assets" / "character"
EXTRACTED_DIR = ASSETS_ROOT / "_extracted"

CANVAS_SIZE = 256
# Shared floor baseline & horizontal body-center on the 256x256 canvas
BASELINE_Y = 232
BODY_CENTER_X = 132

# Target upright character height (ear-tip to paw-bottom) derived from master
# `hero_idle` so the full cat (including curled tail & soft glow) fits cleanly
# inside 256x256 with generous padding on every side and zero cropping.
MASTER_TARGET_HEIGHT = 170.0


@dataclass(frozen=True)
class PoseSpec:
    """Explicit normalisation parameters for one extracted pose PNG."""

    filename: str
    # Scale multiplier relative to height-normalised master (1.0 = exact match
    # to ear-tip-to-paw height of hero_idle; used for low/wide poses like
    # sleeping and peeking so their HEAD matches hero_idle's head!)
    scale_override: float | None = None
    # Horizontal body/head center X inside the *raw* extracted image (measured
    # empirically so switching between tail-left and tail-right poses never jumps!)
    anchor_x: float | None = None
    # Bottom anchor mode: "baseline" (sits on floor) or "bottom_flush" (peeks off edge)
    align_mode: str = "baseline"
    # Optional vertical offset (in canvas px) to align peeking paws or sleeping Z's
    offset_y: int = 0


# Measured raw visible sizes (from assets/character/_extracted/*.png):
#   hero_idle : vis=342x320, face_cx≈228  (master! scale = 178/320 = 0.5563 -> 190x178)
#   blink_1   : vis=162x204, face_cx≈ 81  (scale = 178/204 = 0.8725 -> 141x178)
#   blink_2   : vis=149x199, face_cx≈ 74  (scale = 178/199 = 0.8945 -> 133x178)
#   happy_1   : vis=259x285, face_cx≈130  (scale = 178/285 = 0.6246 -> 162x178)
#   happy_2   : vis=263x292, face_cx≈128  (scale = 178/292 = 0.6096 -> 160x178)
#   sleep_1   : vis=253x194, head sits right-center; Z's add ~45px height above head
#   sleep_2   : vis=251x191
#   peeking   : vis=265x108, head right-center; tail left
#   walk_l1..3: vis=123..139 x 153..154   (scale ≈ 1.15 -> ~150x178, gentle 1.15x!)
#   walk_r1..3: vis=118..125 x 151..152   (scale ≈ 1.17 -> ~142x178, gentle 1.17x!)
#
# For sleeping & peeking, we match HEAD size directly to hero_idle's scaled
# head width (~122px) rather than stretching their low silhouettes vertically!
POSE_SPECS: Dict[str, PoseSpec] = {
    "hero_idle": PoseSpec("hero_idle.png", scale_override=170.0 / 320.0, anchor_x=236.0),
    "blink_1": PoseSpec("blink_1.png", scale_override=170.0 / 204.0, anchor_x=81.0),
    "blink_2": PoseSpec("blink_2.png", scale_override=170.0 / 199.0, anchor_x=74.0),
    "happy_1": PoseSpec("happy_1.png", scale_override=170.0 / 285.0, anchor_x=129.0),
    "happy_2": PoseSpec("happy_2.png", scale_override=170.0 / 292.0, anchor_x=128.0),
    # Sleeping head matches hero_idle's scaled head size while keeping Z's uncropped
    "sleep_1": PoseSpec("sleep_1.png", scale_override=0.86, anchor_x=136.0),
    "sleep_2": PoseSpec("sleep_2.png", scale_override=0.86, anchor_x=140.0),
    # Peeking scaled so head/ears/eyes match hero_idle's apparent head size (0.90x, uncropped!)
    "peeking": PoseSpec("peeking.png", scale_override=0.90, anchor_x=156.0, align_mode="bottom_flush"),
    # Walking poses (all ~151-154px raw height -> gentle ~1.10x scale matches upright height cleanly)
    "walk_l1": PoseSpec("walk_l1.png", scale_override=168.0 / 154.0, anchor_x=58.0),
    "walk_l2": PoseSpec("walk_l2.png", scale_override=168.0 / 153.0, anchor_x=54.0),
    "walk_l3": PoseSpec("walk_l3.png", scale_override=168.0 / 153.0, anchor_x=54.0),
    "walk_r1": PoseSpec("walk_r1.png", scale_override=168.0 / 151.0, anchor_x=60.0),
    "walk_r2": PoseSpec("walk_r2.png", scale_override=168.0 / 152.0, anchor_x=72.0),
    "walk_r3": PoseSpec("walk_r3.png", scale_override=168.0 / 151.0, anchor_x=70.0),
}

# Animation sequences preserving all existing high-res states & timings
STATE_PLAN: Dict[str, Dict] = {
    "idle": {
        "fps": 1.1,
        "loop": True,
        "next": "idle",
        "frames": ["hero_idle", "hero_idle", "hero_idle", "blink_1", "blink_2", "hero_idle"],
    },
    "sleeping": {
        "fps": 0.9,
        "loop": True,
        "next": "sleeping",
        "frames": ["sleep_1", "sleep_2"],
    },
    "peeking": {
        "fps": 1.0,
        "loop": True,
        "next": "peeking",
        "frames": ["peeking"],
    },
    "looking_left": {
        "fps": 1.0,
        "loop": True,
        "next": "idle",
        "frames": ["walk_l1"],
    },
    "looking_right": {
        "fps": 1.0,
        "loop": True,
        "next": "idle",
        "frames": ["walk_r2"],
    },
    "curious": {
        "fps": 1.2,
        "loop": True,
        "next": "idle",
        "frames": ["walk_r1", "hero_idle"],
    },
    "happy": {
        "fps": 1.8,
        "loop": True,
        "next": "idle",
        "frames": ["happy_1", "happy_2"],
    },
    "talking": {
        "fps": 2.4,
        "loop": True,
        "next": "idle",
        "frames": ["happy_1", "hero_idle", "happy_2"],
    },
    "thinking": {
        "fps": 1.0,
        "loop": True,
        "next": "idle",
        "frames": ["walk_r1", "hero_idle"],
    },
    "walking": {
        "fps": 4.2,
        "loop": True,
        "next": "idle",
        "frames": ["walk_l1", "walk_l2", "walk_l3", "walk_l2"],
    },
    "waking_up": {
        "fps": 1.4,
        "loop": False,
        "next": "idle",
        "frames": ["sleep_1", "blink_1", "hero_idle"],
    },
}


def _visible_bounds(img: QImage, alpha_threshold: int = 24) -> Tuple[int, int, int, int]:
    """Return tight visible (min_x, min_y, max_x, max_y) ignoring transparent padding."""
    w, h = img.width(), img.height()
    stride = img.bytesPerLine()
    raw = memoryview(img.constBits())
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            if raw[y * stride + x * 4 + 3] > alpha_threshold:
                if x < min_x:
                    min_x = x
                if y < min_y:
                    min_y = y
                if x > max_x:
                    max_x = x
                if y > max_y:
                    max_y = y
    if max_x < min_x:
        return (0, 0, w - 1, h - 1)
    return (min_x, min_y, max_x, max_y)


def _normalise_pose(spec: PoseSpec) -> QImage:
    """Scale one raw pose uniformly & place onto the fixed 256x256 RGBA canvas."""
    path = EXTRACTED_DIR / spec.filename
    raw_img = QImage(str(path)).convertToFormat(QImage.Format.Format_RGBA8888)
    if raw_img.isNull():
        raise FileNotFoundError(f"Missing extracted pose: {path}")

    min_x, min_y, max_x, max_y = _visible_bounds(raw_img, alpha_threshold=20)
    vis_w = max_x - min_x + 1
    vis_h = max_y - min_y + 1

    # Preserve soft glow padding around visible bounds by cropping from the full raw_img
    # with an extra 2px margin when available
    cx0 = max(0, min_x - 2)
    cy0 = max(0, min_y - 2)
    cx1 = min(raw_img.width() - 1, max_x + 2)
    cy1 = min(raw_img.height() - 1, max_y + 2)
    cropped = raw_img.copy(cx0, cy0, cx1 - cx0 + 1, cy1 - cy0 + 1)

    scale = spec.scale_override if spec.scale_override is not None else (MASTER_TARGET_HEIGHT / vis_h)
    # Clamp gently so nothing can ever exceed the 256x256 canvas (preserve ears, tail, paws & glow!)
    max_fit = min((CANVAS_SIZE - 12) / cropped.width(), (CANVAS_SIZE - 12) / cropped.height())
    scale = min(scale, max_fit)

    dst_w = max(1, int(round(cropped.width() * scale)))
    dst_h = max(1, int(round(cropped.height() * scale)))

    # Compute horizontal anchor (body/head center X) inside the cropped image
    raw_anchor_x = spec.anchor_x if spec.anchor_x is not None else (min_x + vis_w * 0.5)
    local_anchor_x = (raw_anchor_x - cx0) * scale
    dst_x = int(round(BODY_CENTER_X - local_anchor_x))
    # Keep entire pose (including long curved tail) strictly inside the canvas
    dst_x = max(6, min(dst_x, CANVAS_SIZE - dst_w - 6))

    # Align paw/floor baseline consistently across all poses
    local_bottom_y = (max_y - cy0 + 1) * scale
    if spec.align_mode == "bottom_flush":
        dst_y = int(round(CANVAS_SIZE - local_bottom_y)) + spec.offset_y
    else:
        dst_y = int(round(BASELINE_Y - local_bottom_y)) + spec.offset_y
    dst_y = max(4, min(dst_y, CANVAS_SIZE - dst_h))

    # Pre-scale with Qt SmoothTransformation onto transparent RGBA canvas
    scaled = cropped.scaled(
        dst_w,
        dst_h,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    canvas = QImage(CANVAS_SIZE, CANVAS_SIZE, QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(0, 0, 0, 0))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.drawImage(QRect(dst_x, dst_y, scaled.width(), scaled.height()), scaled)
    painter.end()
    return canvas


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication([])
    _ = app

    # Render each normalised unique pose once
    normalised: Dict[str, QImage] = {}
    print(f"Normalising {len(POSE_SPECS)} poses onto fixed {CANVAS_SIZE}x{CANVAS_SIZE} canvas (baseline Y={BASELINE_Y}, body CX={BODY_CENTER_X})...")
    for name, spec in POSE_SPECS.items():
        img = _normalise_pose(spec)
        b = _visible_bounds(img, alpha_threshold=28)
        normalised[name] = img
        print(
            f"  [NORM] {name:12s} scale={spec.scale_override:.3f} -> "
            f"vis={b[2]-b[0]+1:3d}x{b[3]-b[1]+1:3d}  box=({b[0]:3d},{b[1]:3d})-({b[2]:3d},{b[3]:3d})"
        )

    manifest: Dict = {
        "character": "SYNA",
        "source": "user_reference_sheet",
        "frame_size": CANVAS_SIZE,
        "baseline_y": BASELINE_Y,
        "body_center_x": BODY_CENTER_X,
        "master_pose": "hero_idle",
        "format": "PNG RGBA (transparent, normalised)",
        "states": {},
    }

    for state, spec in STATE_PLAN.items():
        state_dir = ASSETS_ROOT / state
        state_dir.mkdir(parents=True, exist_ok=True)
        for old in state_dir.glob("*.png"):
            old.unlink()

        files: List[str] = []
        for idx, pose_name in enumerate(spec["frames"]):
            fname = f"frame_{idx:02d}.png"
            out_path = state_dir / fname
            if not normalised[pose_name].save(str(out_path), "PNG"):
                raise RuntimeError(f"Failed saving {out_path}")
            files.append(fname)

        manifest["states"][state] = {
            "fps": spec["fps"],
            "loop": spec["loop"],
            "next": spec["next"],
            "frames": files,
        }
        print(f"[STATE] assets/character/{state}/ -> {len(files)} normalised frame(s)")

    (ASSETS_ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("[DONE] All character assets normalised cleanly!")


if __name__ == "__main__":
    main()
