"""Smooth state-machine animator coordinating SYNA's PNG sprites & transitions."""

from __future__ import annotations

import time
from typing import Optional, Tuple

from PySide6.QtGui import QPixmap

from syna.character.assets import AnimationClip, CharacterAssetManager


class CharacterAnimator:
    """Manages state playback, one-shot transitions (e.g. waking_up -> idle),
    and smooth cross-fades between character animation clips."""

    CROSSFADE_DURATION = 0.22  # seconds

    def __init__(self, assets: CharacterAssetManager) -> None:
        self.assets = assets
        self.state = "idle"
        self.locked = False

        self._frame_idx = 0
        self._frame_timer = 0.0
        self._revert_at: Optional[float] = None
        self._revert_state = "idle"

        # Cross-fade state
        self._prev_pixmap: Optional[QPixmap] = None
        self._fade_elapsed = self.CROSSFADE_DURATION

    def _current_clip(self) -> Optional[AnimationClip]:
        return self.assets.get_clip(self.state)

    def current_pixmap(self) -> Optional[QPixmap]:
        clip = self._current_clip()
        if clip is None or not clip.frames:
            return None
        return clip.frames[self._frame_idx % len(clip.frames)]

    def render_pair(self) -> Tuple[Optional[QPixmap], Optional[QPixmap], float]:
        """Return (previous_frame, current_frame, current_alpha) for smooth cross-fade."""
        curr = self.current_pixmap()
        if self._prev_pixmap is None or self._fade_elapsed >= self.CROSSFADE_DURATION:
            return None, curr, 1.0
        alpha = max(0.0, min(1.0, self._fade_elapsed / self.CROSSFADE_DURATION))
        return self._prev_pixmap, curr, alpha

    def transition_to(
        self,
        new_state: str,
        *,
        locked: bool = False,
        revert_after: Optional[float] = None,
        revert_to: str = "idle",
        allow_wake: bool = True,
    ) -> bool:
        """Switch animation state smoothly, inserting waking_up when rousing from sleep."""
        target = "idle" if new_state == "sitting" else new_state

        # Smooth sleeping -> waking_up -> target sequence
        if allow_wake and self.state == "sleeping" and target not in ("sleeping", "waking_up"):
            self._begin_state("waking_up", locked=locked, revert_after=None, revert_to=target)
            return True

        if target == self.state:
            self.locked = locked
            if revert_after is not None:
                self._revert_at = time.monotonic() + revert_after
                self._revert_state = revert_to
            else:
                self._revert_at = None
            return False

        self._begin_state(target, locked=locked, revert_after=revert_after, revert_to=revert_to)
        return True

    def _begin_state(
        self,
        state: str,
        *,
        locked: bool,
        revert_after: Optional[float],
        revert_to: str,
    ) -> None:
        self._prev_pixmap = self.current_pixmap()
        self._fade_elapsed = 0.0
        self.state = state
        self.locked = locked
        self._frame_idx = 0
        self._frame_timer = 0.0
        self._revert_at = (time.monotonic() + revert_after) if revert_after else None
        self._revert_state = revert_to

    def tick(self, dt: float) -> None:
        now = time.monotonic()
        if self._fade_elapsed < self.CROSSFADE_DURATION:
            self._fade_elapsed = min(self.CROSSFADE_DURATION, self._fade_elapsed + dt)

        if self._revert_at is not None and now >= self._revert_at and not self.locked:
            target = self._revert_state
            self._revert_at = None
            self._begin_state(target, locked=False, revert_after=None, revert_to="idle")
            return

        clip = self._current_clip()
        if clip is None or not clip.frames:
            return

        frame_interval = 1.0 / max(1.0, clip.fps)
        self._frame_timer += dt
        if self._frame_timer >= frame_interval:
            self._frame_timer -= frame_interval
            next_idx = self._frame_idx + 1
            if next_idx >= len(clip.frames):
                if clip.loop:
                    self._frame_idx = 0
                else:
                    # One-shot finished (e.g. waking_up -> queued state / idle)
                    next_target = self._revert_state if self._revert_state else clip.next_state
                    self._begin_state(
                        next_target,
                        locked=self.locked and next_target not in ("idle",),
                        revert_after=None,
                        revert_to="idle",
                    )
            else:
                self._frame_idx = next_idx
