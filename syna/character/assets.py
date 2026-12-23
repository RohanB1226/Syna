"""Dedicated loader for SYNA's transparent PNG character animation frames."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtGui import QPixmap

from syna.core.logger import get_logger
from syna.core.paths import PROJECT_ROOT

log = get_logger("character.assets")

CHARACTER_ASSETS_DIR = PROJECT_ROOT / "assets" / "character"


@dataclass
class AnimationClip:
    """One loaded animation sequence (transparent RGBA PNG frames)."""

    state: str
    frames: List[QPixmap] = field(default_factory=list)
    fps: float = 6.0
    loop: bool = True
    next_state: str = "idle"


class CharacterAssetManager:
    """Loads transparent PNG sequences organized under assets/character/<state>/."""

    def __init__(self, assets_root: Path = CHARACTER_ASSETS_DIR) -> None:
        self.assets_root = assets_root
        self._clips: Dict[str, AnimationClip] = {}
        self.reload()

    def reload(self) -> None:
        """Scan assets/character/ and load all valid PNG frame sequences."""
        self._clips.clear()
        if not self.assets_root.exists():
            log.warning("Character assets folder missing: %s", self.assets_root)
            return

        manifest: Dict[str, dict] = {}
        manifest_file = self.assets_root / "manifest.json"
        if manifest_file.exists():
            try:
                data = json.loads(manifest_file.read_text(encoding="utf-8"))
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

            pixmaps: List[QPixmap] = []
            for p in paths:
                pm = QPixmap(str(p))
                if not pm.isNull():
                    pixmaps.append(pm)

            if pixmaps:
                self._clips[state] = AnimationClip(
                    state=state,
                    frames=pixmaps,
                    fps=float(meta.get("fps", 6.0) or 6.0),
                    loop=bool(meta.get("loop", True)),
                    next_state=str(meta.get("next", "idle")),
                )

        # Backwards-compatible alias
        if "idle" in self._clips and "sitting" not in self._clips:
            self._clips["sitting"] = self._clips["idle"]

        log.info(
            "Loaded %d character animation states (%d total PNG frames) from %s",
            len([k for k in self._clips if k != "sitting"]),
            sum(len(c.frames) for k, c in self._clips.items() if k != "sitting"),
            self.assets_root,
        )

    def get_clip(self, state: str) -> Optional[AnimationClip]:
        normalized = "idle" if state == "sitting" else state
        return self._clips.get(normalized) or self._clips.get("idle")

    def available_states(self) -> List[str]:
        return sorted(k for k in self._clips if k != "sitting")

    @property
    def has_assets(self) -> bool:
        return bool(self._clips)
