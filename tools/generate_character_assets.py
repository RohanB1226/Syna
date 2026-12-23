"""Generate consistent transparent 256x256 RGBA PNG sprite frames for SYNA.

Exports organized animation sequences into assets/character/<state>/ along with
a manifest.json. Re-run anytime to regenerate or customize frames.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap

from syna.ui.cat_renderer import CatRenderer

ASSETS_ROOT = ROOT / "assets" / "character"
FRAME_SIZE = 256

# State -> (num_frames, fps, loop, next_state)
STATE_SPECS: Dict[str, Dict[str, Any]] = {
    "idle": {"frames": 8, "fps": 6, "loop": True, "next": "idle"},
    "sleeping": {"frames": 6, "fps": 4, "loop": True, "next": "sleeping"},
    "peeking": {"frames": 4, "fps": 4, "loop": True, "next": "peeking"},
    "walking": {"frames": 6, "fps": 10, "loop": True, "next": "walking"},
    "happy": {"frames": 6, "fps": 10, "loop": True, "next": "happy"},
    "curious": {"frames": 4, "fps": 5, "loop": True, "next": "curious"},
    "thinking": {"frames": 6, "fps": 7, "loop": True, "next": "thinking"},
    "talking": {"frames": 4, "fps": 8, "loop": True, "next": "talking"},
    "waking_up": {"frames": 6, "fps": 6, "loop": False, "next": "idle"},
}


def _render_frame(renderer: CatRenderer, state: str, idx: int, total: int) -> QPixmap:
    pm = QPixmap(FRAME_SIZE, FRAME_SIZE)
    pm.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    scale = FRAME_SIZE / CatRenderer.LOGICAL_SIZE
    painter.scale(scale, scale)

    phase = idx / max(1, total)
    t = phase * 2.0 * math.pi / 2.2
    blink = 0.0
    mouth_open = 0.0
    look = (0.0, 0.0)
    progress = idx / max(1, total - 1) if total > 1 else 1.0

    if state == "idle":
        # Natural gentle look-around & a smooth blink on frame 5
        look = (math.sin(phase * 2.0 * math.pi) * 2.0, -0.4)
        blink = 1.0 if idx == 5 else (0.45 if idx == 4 else 0.0)
        t = phase * 3.1
    elif state == "sleeping":
        t = phase * 2.25
        blink = 1.0
    elif state == "peeking":
        look = (math.sin(phase * 2.0 * math.pi) * 2.4, -1.2)
        t = phase * 3.1
        progress = 1.0
    elif state == "walking":
        # Seamless 1-cycle stride loop (t * 8.6 == 2*pi)
        t = (phase * 2.0 * math.pi) / 8.6
    elif state == "happy":
        t = (phase * 2.0 * math.pi) / 5.8
    elif state == "curious":
        t = phase * 2.8
    elif state == "thinking":
        t = phase * 2.4
    elif state == "talking":
        mouth_open = (0.20, 0.78, 0.42, 0.88)[idx % 4]
        t = phase * 2.0
    elif state == "waking_up":
        t = phase * 2.5

    renderer.render(
        painter,
        state=state,
        t=t,
        blink=blink,
        mouth_open=mouth_open,
        facing=1,
        hovered=False,
        transition_pop=1.0,
        look_offset=look,
        progress=progress,
    )
    painter.end()
    return pm


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication([])
    _ = app
    renderer = CatRenderer()
    ASSETS_ROOT.mkdir(parents=True, exist_ok=True)

    manifest: Dict[str, Any] = {
        "character": "SYNA",
        "frame_size": FRAME_SIZE,
        "format": "PNG RGBA (transparent)",
        "states": {},
    }

    total_written = 0
    for state, spec in STATE_SPECS.items():
        state_dir = ASSETS_ROOT / state
        state_dir.mkdir(parents=True, exist_ok=True)
        # Clean previous generated frames in this folder
        for old in state_dir.glob("frame_*.png"):
            old.unlink()

        files: List[str] = []
        count = int(spec["frames"])
        for idx in range(count):
            pm = _render_frame(renderer, state, idx, count)
            fname = f"frame_{idx:02d}.png"
            out = state_dir / fname
            if not pm.save(str(out), "PNG"):
                raise RuntimeError(f"Failed to save {out}")
            files.append(fname)
            total_written += 1

        manifest["states"][state] = {
            "fps": spec["fps"],
            "loop": spec["loop"],
            "next": spec["next"],
            "frames": files,
        }
        print(f"[OK] assets/character/{state}/ -> {count} transparent PNG frames")

    manifest_path = ASSETS_ROOT / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[DONE] Exported {total_written} frames + manifest.json to {ASSETS_ROOT}")


if __name__ == "__main__":
    main()
