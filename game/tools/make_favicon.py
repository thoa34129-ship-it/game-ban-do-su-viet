"""Draw the original 32x32 favicon (map scroll + coastline + pin) and save it to game/web/favicon.png.

Run: python game/tools/make_favicon.py
"""

import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

NAVY = (27, 42, 58)
GOLD = (224, 184, 74)
PAPER = (240, 226, 190)
SEA = (60, 120, 170)
RED = (200, 50, 45)
OUT = Path(__file__).resolve().parent.parent / "web" / "favicon.png"


def draw():
    surf = pygame.Surface((32, 32), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    pygame.draw.rect(surf, NAVY, (0, 0, 32, 32), border_radius=6)
    pygame.draw.rect(surf, PAPER, (5, 6, 22, 20))
    pygame.draw.rect(surf, SEA, (16, 7, 10, 18))
    coast = [(12, 7), (15, 9), (14, 12), (17, 15), (18, 18), (16, 21), (13, 24), (11, 25)]
    pygame.draw.lines(surf, NAVY, False, coast, 2)
    for x, y in ((22, 12), (23, 13), (21, 19), (23, 20)):  # Hoàng Sa / Trường Sa dots
        surf.set_at((x, y), PAPER)
    pygame.draw.rect(surf, GOLD, (3, 5, 26, 3), border_radius=1)
    pygame.draw.rect(surf, GOLD, (3, 24, 26, 3), border_radius=1)
    pygame.draw.circle(surf, RED, (10, 14), 4)
    pygame.draw.polygon(surf, RED, [(7, 15), (13, 15), (10, 21)])
    pygame.draw.circle(surf, PAPER, (10, 14), 1)
    return surf


def main():
    pygame.init()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(draw(), str(OUT))
    print("wrote", OUT)
    pygame.quit()


if __name__ == "__main__":
    main()
