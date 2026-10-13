"""SoundManager: .ogg SFX through pygame.mixer; becomes a no-op when the mixer is unavailable (§B3.6)."""

import os

import pygame

from core import config


class SoundManager:
    def __init__(self, sfx_dir=config.SFX_DIR, names=config.SFX_NAMES):
        self.enabled = False
        self.muted = False
        self.volume = 0.8
        self._sounds = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self.enabled = True
        except Exception as exc:  # no audio device, browser policy, ...
            print("[audio] mixer unavailable:", exc)
            return
        for name in names:
            path = os.path.join(sfx_dir, name + ".ogg")
            try:
                self._sounds[name] = pygame.mixer.Sound(path)
            except Exception as exc:
                print("[audio] cannot load", path, exc)

    def play(self, name, volume=1.0):
        if not self.enabled or self.muted:
            return
        snd = self._sounds.get(name)
        if snd is None:
            return
        try:
            snd.set_volume(max(0.0, min(1.0, self.volume * volume)))
            snd.play()
        except Exception as exc:
            print("[audio] play failed:", name, exc)

    def set_muted(self, muted):
        self.muted = bool(muted)

    def toggle_mute(self):
        self.muted = not self.muted
        return self.muted

    def set_volume(self, volume):
        self.volume = max(0.0, min(1.0, float(volume)))
