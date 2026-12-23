"""Extract clean, transparent RGBA PNG poses from the user's uploaded reference sheet.

Removes the JPEG checkerboard background, thin panel border lines, and soft white
mattes while preserving the midnight-purple fur, whiskers, glowing lavender rim,
star pendant, and sleeping Z symbols.

Exports organized 256x256 RGBA frames into assets/character/<state>/ + manifest.json.
"""

from __future__ import annotations

import json
import sys
from collections import deque
from pathlib import Path
from typing import Dict, List, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REF = Path(
    r"C:\Users\User\.gemini\antigravity\brain\49f175a5-9d90-4e4c-a1d9-9bb507bed90e\.user_uploaded\media_1798027379751_080da00e.jpg"
)
ASSETS_ROOT = ROOT / "assets" / "character"
CANVAS_SIZE = 256

# Exact bounding boxes in the 1024x1024 reference sheet (x0, y0, x1, y1)
POSES: Dict[str, Tuple[int, int, int, int]] = {
    "hero_idle": (4, 16, 366, 362),
    "peeking": (18, 368, 286, 488),
    "blink_1": (382, 38, 546, 256),
    "blink_2": (550, 38, 702, 256),
    "sleep_1": (410, 280, 688, 484),
    "sleep_2": (726, 280, 1006, 484),
    "walk_l1": (32, 508, 190, 678),
    "walk_l2": (196, 508, 342, 678),
    "walk_l3": (342, 508, 478, 678),
    "walk_r1": (580, 508, 718, 678),
    "walk_r2": (720, 508, 864, 678),
    "walk_r3": (866, 508, 1008, 678),
    "happy_1": (52, 696, 332, 1008),
    "happy_2": (380, 696, 658, 1008),
    "mini_look_l": (676, 696, 780, 842),
    "mini_think_up": (784, 696, 888, 842),
    "mini_sleepy": (892, 696, 998, 842),
    "mini_talk_o": (678, 860, 784, 1002),
    "mini_curious_up": (786, 860, 890, 1002),
    "mini_look_r": (892, 860, 998, 1002),
}

# Organize extracted poses into SYNA's animation states
STATE_PLAN: Dict[str, Dict] = {
    "idle": {
        "fps": 2.4,
        "loop": True,
        "next": "idle",
        "align": "bottom",
        "frames": ["hero_idle", "hero_idle", "hero_idle", "blink_1", "blink_2", "hero_idle"],
    },
    "sleeping": {
        "fps": 1.6,
        "loop": True,
        "next": "sleeping",
        "align": "bottom",
        "frames": ["sleep_1", "sleep_2"],
    },
    "peeking": {
        "fps": 1.0,
        "loop": True,
        "next": "peeking",
        "align": "bottom_flush",
        "frames": ["peeking"],
    },
    "looking_left": {
        "fps": 2.0,
        "loop": True,
        "next": "idle",
        "align": "bottom",
        "frames": ["walk_l1", "mini_look_l"],
    },
    "looking_right": {
        "fps": 2.0,
        "loop": True,
        "next": "idle",
        "align": "bottom",
        "frames": ["walk_r2", "mini_look_r"],
    },
    "curious": {
        "fps": 2.2,
        "loop": True,
        "next": "idle",
        "align": "bottom",
        "frames": ["mini_curious_up", "walk_r1"],
    },
    "happy": {
        "fps": 3.5,
        "loop": True,
        "next": "idle",
        "align": "bottom",
        "frames": ["happy_1", "happy_2"],
    },
    "talking": {
        "fps": 4.5,
        "loop": True,
        "next": "idle",
        "align": "bottom",
        "frames": ["happy_1", "mini_talk_o", "happy_2"],
    },
    "thinking": {
        "fps": 2.0,
        "loop": True,
        "next": "idle",
        "align": "bottom",
        "frames": ["mini_think_up", "mini_look_r"],
    },
    "walking": {
        "fps": 6.0,
        "loop": True,
        "next": "idle",
        "align": "bottom",
        "frames": ["walk_l1", "walk_l2", "walk_l3", "walk_l2"],
    },
    "waking_up": {
        "fps": 2.4,
        "loop": False,
        "next": "idle",
        "align": "bottom",
        "frames": ["sleep_1", "mini_sleepy", "blink_1", "hero_idle"],
    },
}


def _is_neutral_bg(r: int, g: int, b: int) -> bool:
    """True for the JPEG checkerboard tiles, white backdrop, faint border lines, and pale floor cast."""
    mx = max(r, g, b)
    mn = min(r, g, b)
    sat = mx - mn
    lum = (r + g + b) / 3.0
    # Bright neutral grey/white checkerboard or faint panel border line
    if lum >= 208 and sat <= 28:
        return True
    # Soft pale-lavender floor cast / white outer halo directly bordering the background
    if lum >= 202 and sat <= 44 and mn >= 182:
        return True
    # Slight darker checkerboard grey squares (~192-212, near-zero saturation)
    if lum >= 192 and sat <= 16 and b <= r + 12:
        return True
    return False


def _remove_checkerboard(crop: QImage, keep_floating_z: bool = False) -> QImage:
    """Isolate the glowing purple cat from a light checkerboard JPEG backdrop."""
    img = crop.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = img.width(), img.height()
    stride = img.bytesPerLine()
    raw = bytearray(bytes(img.bits()))

    def get_rgb(x: int, y: int) -> Tuple[int, int, int]:
        i = y * stride + x * 4
        return raw[i], raw[i + 1], raw[i + 2]

    # 1. Strip 2px outer frame if it contains a light grey panel border line
    visited = bytearray(w * h)
    bg_mask = bytearray(w * h)
    queue: deque[Tuple[int, int]] = deque()

    def seed(x: int, y: int) -> None:
        idx = y * w + x
        if visited[idx]:
            return
        r, g, b = get_rgb(x, y)
        if _is_neutral_bg(r, g, b):
            visited[idx] = 1
            bg_mask[idx] = 1
            queue.append((x, y))

    for x in range(w):
        seed(x, 0)
        seed(x, h - 1)
    for y in range(h):
        seed(0, y)
        seed(w - 1, y)

    # Also seed thin inner corners just inside panel frames
    for y in range(min(6, h)):
        for x in range(w):
            seed(x, y)
    for x in range(min(4, w)):
        for y in range(h):
            seed(x, y)
            seed(w - 1 - x, y)

    # 2. BFS flood-fill connected neutral background
    while queue:
        cx, cy = queue.popleft()
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                nidx = ny * w + nx
                if not visited[nidx]:
                    r, g, b = get_rgb(nx, ny)
                    if _is_neutral_bg(r, g, b):
                        visited[nidx] = 1
                        bg_mask[nidx] = 1
                        queue.append((nx, ny))

    # 3. Catch ONLY pure-neutral enclosed checkerboard holes (e.g., between tail curve and body),
    #    NEVER touching pink-violet inner ears, glossy eyes, or glowing star pendants!
    hole_seen = bytearray(w * h)
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            idx = y * w + x
            if bg_mask[idx] or hole_seen[idx]:
                continue
            r, g, b = get_rgb(x, y)
            if (r + g + b) / 3.0 >= 230 and (max(r, g, b) - min(r, g, b)) <= 22:
                comp_h: List[int] = []
                qh = deque([(x, y)])
                hole_seen[idx] = 1
                sum_y = 0
                while qh:
                    cx, cy = qh.popleft()
                    comp_h.append(cy * w + cx)
                    sum_y += cy
                    for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            nidx = ny * w + nx
                            if not bg_mask[nidx] and not hole_seen[nidx]:
                                rr, gg, bb = get_rgb(nx, ny)
                                if (rr + gg + bb) / 3.0 >= 216 and (max(rr, gg, bb) - min(rr, gg, bb)) <= 28:
                                    hole_seen[nidx] = 1
                                    qh.append((nx, ny))
                avg_y = sum_y / max(1, len(comp_h))
                # Only remove bright gaps in the LOWER half (between curved tail & body),
                # never touching inner ears or eyes in the upper half or star pendants!
                if avg_y > h * 0.52 and len(comp_h) >= 45:
                    # Protect the tiny centered glowing star pendant
                    xs = [c % w for c in comp_h]
                    avg_x = sum(xs) / max(1, len(xs))
                    in_pendant_zone = (w * 0.36 <= avg_x <= w * 0.64) and (h * 0.52 <= avg_y <= h * 0.78)
                    if not in_pendant_zone:
                        for cidx in comp_h:
                            bg_mask[cidx] = 1

    # 4. Suppress stray isolated thin border pixels (panel edges) via tiny-component cleanup
    fg_seen = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            idx = y * w + x
            if bg_mask[idx] or fg_seen[idx]:
                continue
            comp: List[int] = []
            q = deque([(x, y)])
            fg_seen[idx] = 1
            while q:
                cx, cy = q.popleft()
                cidx = cy * w + cx
                comp.append(cidx)
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        nidx = ny * w + nx
                        if not bg_mask[nidx] and not fg_seen[nidx]:
                            fg_seen[nidx] = 1
                            q.append((nx, ny))
            # Remove tiny speckles; keep larger Z symbols on sleeping poses
            min_keep = 45 if keep_floating_z else 180
            if len(comp) < min_keep:
                for cidx in comp:
                    bg_mask[cidx] = 1

    # 5. Build soft anti-aliased RGBA output & decontaminate white fringe on purple glow edges
    out = QImage(w, h, QImage.Format.Format_RGBA8888)
    out.fill(QColor(0, 0, 0, 0))
    out_bytes = bytearray(bytes(out.bits()))
    out_stride = out.bytesPerLine()

    for y in range(h):
        for x in range(w):
            idx = y * w + x
            oi = y * out_stride + x * 4
            if bg_mask[idx]:
                out_bytes[oi : oi + 4] = b"\x00\x00\x00\x00"
                continue

            r, g, b = get_rgb(x, y)
            # Check distance to background within 2px for smooth glow feathering
            near_bg = False
            near_bg_1 = False
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < w and 0 <= yy < h and bg_mask[yy * w + xx]:
                        near_bg_1 = True
                        near_bg = True
                        break
                if near_bg_1:
                    break
            if not near_bg:
                for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < w and 0 <= yy < h and bg_mask[yy * w + xx]:
                        near_bg = True
                        break

            lum = (r + g + b) / 3.0
            sat = max(r, g, b) - min(r, g, b)

            alpha = 255
            # Softly fade pale white-lavender floor reflections at the bottom edge
            if y > h * 0.76 and lum > 172 and sat < 58 and (r > 165 and g > 155):
                alpha = int(max(0, min(255, (215 - lum) * 3.2)))
            elif near_bg_1 and lum > 158:
                # Feather lavender/white rim smoothly so there's zero jagged white edge!
                if sat <= 24:
                    alpha = int(max(0, min(255, (226 - lum) * 3.8)))
                else:
                    # Purple outer glow — softly un-matte against white background
                    t = max(0.08, min(1.0, (242 - min(r, g)) / 115.0))
                    alpha = int(t * 242)
                    r = int(max(0, min(255, (r - (1.0 - t) * 245) / t)))
                    g = int(max(0, min(255, (g - (1.0 - t) * 245) / t)))
                    b = int(max(0, min(255, (b - (1.0 - t) * 252) / t)))
            elif near_bg and lum > 196 and sat <= 30:
                alpha = int(max(0, min(255, (232 - lum) * 4.2)))

            out_bytes[oi] = r
            out_bytes[oi + 1] = g
            out_bytes[oi + 2] = b
            out_bytes[oi + 3] = alpha

    final = QImage(bytes(out_bytes), w, h, out_stride, QImage.Format.Format_RGBA8888).copy()
    return final


def _trim_and_place(img: QImage, canvas_size: int = CANVAS_SIZE, align: str = "bottom") -> QImage:
    """Tight-crop to non-transparent bounds and scale proportionally onto a consistent canvas."""
    w, h = img.width(), img.height()
    stride = img.bytesPerLine()
    raw = memoryview(img.constBits())

    min_x, min_y, max_x, max_y = w, h, 0, 0
    found = False
    for y in range(h):
        for x in range(w):
            if raw[y * stride + x * 4 + 3] > 28:
                found = True
                if x < min_x: min_x = x
                if y < min_y: min_y = y
                if x > max_x: max_x = x
                if y > max_y: max_y = y

    canvas = QImage(canvas_size, canvas_size, QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(0, 0, 0, 0))
    if not found:
        return canvas

    cropped = img.copy(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)
    pad = 12 if align == "bottom" else 4
    max_w = canvas_size - pad * 2
    max_h = canvas_size - (pad * 2 if align == "bottom" else pad)
    scaled = cropped.scaled(
        max_w,
        max_h,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

    p = QPainter(canvas)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    x_pos = (canvas_size - scaled.width()) // 2
    if align == "bottom_flush":
        y_pos = canvas_size - scaled.height()
    else:
        y_pos = canvas_size - scaled.height() - 10
    p.drawImage(x_pos, y_pos, scaled)
    p.end()
    return canvas


def main(src_path: Path = DEFAULT_REF) -> None:
    app = QGuiApplication.instance() or QGuiApplication([])
    _ = app
    if not src_path.exists():
        raise FileNotFoundError(f"Reference image not found: {src_path}")

    sheet = QImage(str(src_path)).convertToFormat(QImage.Format.Format_RGBA8888)
    ASSETS_ROOT.mkdir(parents=True, exist_ok=True)

    # Extract each unique pose once into memory
    extracted_dir = ASSETS_ROOT / "_extracted"
    extracted_dir.mkdir(parents=True, exist_ok=True)
    pose_images: Dict[str, QImage] = {}

    for name, (x0, y0, x1, y1) in POSES.items():
        crop = sheet.copy(x0, y0, x1 - x0, y1 - y0)
        keep_z = name.startswith("sleep_")
        cutout = _remove_checkerboard(crop, keep_floating_z=keep_z)
        pose_images[name] = cutout
        cutout.save(str(extracted_dir / f"{name}.png"), "PNG")
        print(f"[EXTRACT] {name:16s} -> {cutout.width()}x{cutout.height()}")

    # Export consistent 256x256 animation folders + manifest.json
    manifest: Dict = {
        "character": "SYNA",
        "source": "user_reference_sheet",
        "frame_size": CANVAS_SIZE,
        "format": "PNG RGBA (transparent)",
        "states": {},
    }

    for state, spec in STATE_PLAN.items():
        state_dir = ASSETS_ROOT / state
        state_dir.mkdir(parents=True, exist_ok=True)
        for old in state_dir.glob("*.png"):
            old.unlink()

        files: List[str] = []
        for idx, pose_name in enumerate(spec["frames"]):
            placed = _trim_and_place(pose_images[pose_name], CANVAS_SIZE, spec["align"])
            fname = f"frame_{idx:02d}.png"
            out_path = state_dir / fname
            if not placed.save(str(out_path), "PNG"):
                raise RuntimeError(f"Failed saving {out_path}")
            files.append(fname)

        manifest["states"][state] = {
            "fps": spec["fps"],
            "loop": spec["loop"],
            "next": spec["next"],
            "frames": files,
        }
        print(f"[STATE] assets/character/{state}/ -> {len(files)} frame(s)")

    (ASSETS_ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[DONE] Saved organized reference character assets to {ASSETS_ROOT}")


if __name__ == "__main__":
    arg = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_REF
    main(arg)
