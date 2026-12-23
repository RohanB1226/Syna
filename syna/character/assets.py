"""Dedicated loader & DPR-aware fixed-size cache for SYNA's normalised PNG sprites."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from syna.core.logger import get_logger
from syna.core.paths import PROJECT_ROOT

log = get_logger("character.assets")

CHARACTER_ASSETS_DIR = PROJECT_ROOT / "assets" / "character"


@dataclass
class AnimationClip:
    """One loaded animation sequence (normalised transparent RGBA PNG frames)."""

    state: str
    frames: List[QPixmap] = field(default_factory=list)
    source_images: List[QImage] = field(default_factory=list)
    fps: float = 6.0
    loop: bool = True
    next_state: str = "idle"


class CharacterAssetManager:
    """Loads normalised PNG sequences & caches fixed-size DPR-aware QPixmaps.

    Every frame is already normalised onto the same square canvas relative to
    the master `hero_idle` pose. Caching prevents repeated resizing during
    paintEvent and guarantees zero flicker or scale shifts across states.
    """

    def __init__(self, assets_root: Path = CHARACTER_ASSETS_DIR) -> None:
        self.assets_root = assets_root
        self._clips: Dict[str, AnimationClip] = {}
        self._scaled_cache: Dict[Tuple[str, int, int], List[QPixmap]] = {}
        self.frame_size: int = 256
        self.baseline_y: int = 232
        self.body_center_x: int = 132
        self.reload()

    def reload(self) -> None:
        """Scan assets/character/ and load all valid normalised PNG sequences."""
        self._clips.clear()
        self._scaled_cache.clear()
        if not self.assets_root.exists():
            log.warning("Character assets folder missing: %s", self.assets_root)
            return

        manifest: Dict[str, dict] = {}
        manifest_file = self.assets_root / "manifest.json"
        if manifest_file.exists():
            try:
                data = json.loads(manifest_file.read_text(encoding="utf-8"))
                self.frame_size = int(data.get("frame_size", 256) or 256)
                self.baseline_y = int(data.get("baseline_y", 232) or 232)
                self.body_center_x = int(data.get("body_center_x", self.frame_size // 2))
                manifest = dict(data.get("states", {}))
            except Exception as exc:
                log.warning("Failed to parse character manifest.json: %s", exc)

        for state_dir in sorted(
            p for p in self.assets_root.iterdir() if p.is_dir() and not p.name.startswith("_")
        ):
            state = state_dir.name
            meta = manifest.get(state, {})
            frame_names = meta.get("frames")
            if isinstance(frame_names, list) and frame_names:
                paths = [state_dir / name for name in frame_names if (state_dir / name).exists()]
            else:
                paths = sorted(state_dir.glob("*.png"))

            images: List[QImage] = []
            pixmaps: List[QPixmap] = []
            for p in paths:
                img = QImage(str(p))
                if not img.isNull():
                    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
                    images.append(rgba)
                    pixmaps.append(QPixmap.fromImage(rgba))

            if pixmaps:
                self._clips[state] = AnimationClip(
                    state=state,
                    frames=pixmaps,
                    source_images=images,
                    fps=float(meta.get("fps", 6.0) or 6.0),
                    loop=bool(meta.get("loop", True)),
                    next_state=str(meta.get("next", "idle")),
                )

        if "idle" in self._clips and "sitting" not in self._clips:
            self._clips["sitting"] = self._clips["idle"]

        log.info(
            "Loaded %d normalised character states (%d total PNG frames, canvas=%dx%d) from %s",
            len([k for k in self._clips if k != "sitting"]),
            sum(len(c.frames) for k, c in self._clips.items() if k != "sitting"),
            self.frame_size,
            self.frame_size,
            self.assets_root,
        )

    def get_clip(self, state: str) -> Optional[AnimationClip]:
        normalized = "idle" if state == "sitting" else state
        return self._clips.get(normalized) or self._clips.get("idle")

    def get_cached_pixmap(
        self,
        state: str,
        index: int,
        logical_size: int,
        dpr: float = 1.0,
    ) -> Optional[QPixmap]:
        """Return a pre-scaled, DPR-aware QPixmap for fixed-size rendering (no resize per paint)."""
        normalized = "idle" if state == "sitting" else state
        if normalized not in self._clips:
            normalized = "idle"
        clip = self._clips.get(normalized)
        if clip is None or not clip.source_images:
            return None

        dpr_key = max(100, int(round(max(1.0, float(dpr)) * 100)))
        logical_px = max(32, int(logical_size))
        cache_key = (normalized, logical_px, dpr_key)

        scaled_list = self._scaled_cache.get(cache_key)
        if scaled_list is None:
            actual_dpr = dpr_key / 100.0
            phys_px = max(32, int(round(logical_px * actual_dpr)))
            scaled_list = []
            for src in clip.source_images:
                scaled = src.scaled(
                    phys_px,
                    phys_px,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                # Ensure exact square transparent canvas without ever stretching
                if scaled.width() != phys_px or scaled.height() != phys_px:
                    canvas = QImage(phys_px, phys_px, QImage.Format.Format_RGBA8888)
                    canvas.fill(QColor(0, 0, 0, 0))
                    painter = QPainter(canvas)
                    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                    painter.drawImage(
                        (phys_px - scaled.width()) // 2,
                        (phys_px - scaled.height()) // 2,
                        scaled,
                    )
                    painter.end()
                    scaled = canvas
                pm = QPixmap.fromImage(scaled)
                pm.setDevicePixelRatio(actual_dpr)
                scaled_list.append(pm)
            self._scaled_cache[cache_key] = scaled_list

        return scaled_list[index % len(scaled_list)]

    def precache_all(self, logical_size: int, dpr: float = 1.0) -> None:
        """Warm the scaled pixmap cache once for the current widget size & DPI."""
        dpr_key = max(100, int(round(max(1.0, float(dpr)) * 100)))
        # Drop stale cache entries from previous window sizes to keep memory tiny
        stale = [k for k in self._scaled_cache if k[1] != int(logical_size) or k[2] != dpr_key]
        for k in stale:
            del self._scaled_cache[k]
        for state in self.available_states():
            self.get_cached_pixmap(state, 0, logical_size, dpr)

    def available_states(self) -> List[str]:
        return sorted(k for k in self._clips if k != "sitting")

    @property
    def has_assets(self) -> bool:
        return bool(self._clips)
