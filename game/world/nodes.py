"""Location nodes of the selected chapter (§B11.4, M2).

Position = logic.geo.node_world_pos (project(lon, lat) + map_offset); it is used for drawing, the 56 px interact
radius, click targets, the player start and the minimap. States: locked (grey + padlock), available (gold,
pulsing ring), attempted "Chưa đủ chứng cứ" (orange, pulsing ring, "!" icon; a "!" triangle on the minimap),
completed (green + check). Every state differs by icon/shape, not only by colour."""

import math

import pygame

from logic import unlocks
from logic.geo import nearest_land, node_world_pos
from ui import text, theme
from ui.widgets import draw_icon

ATTEMPTED_LABEL = "Chưa đủ chứng cứ"
DRAW_RADIUS = 18
INTERACT_RADIUS = 56
CLICK_RADIUS = 28


class Node:
    __slots__ = ("location", "pos", "state")

    def __init__(self, location, pos, state=unlocks.LOCKED):
        self.location = location
        self.pos = pos
        self.state = state

    @property
    def id(self):
        return self.location.id


class NodeLayer:
    def __init__(self, chapter, proj):
        self.chapter = chapter
        self.nodes = [Node(loc, node_world_pos(loc, proj)) for loc in chapter.locations]
        self.by_id = {n.id: n for n in self.nodes}

    def set_states(self, completed_ids, view_only=False, attempted_ids=()):
        states = unlocks.location_states(self.chapter, completed_ids, () if view_only else attempted_ids)
        for n in self.nodes:
            st = states[n.id]
            if view_only and st != unlocks.COMPLETED:
                st = unlocks.LOCKED
            n.state = st

    @staticmethod
    def _dist(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def nearest(self, pos, radius=INTERACT_RADIUS):
        best = None
        for n in self.nodes:
            d = self._dist(n.pos, pos)
            if d <= radius and (best is None or d < best[0]):
                best = (d, n)
        return best[1] if best else None

    def hit(self, world_pos, radius=CLICK_RADIUS):
        return self.nearest(world_pos, radius)

    def approach_point(self, node, mask):
        """Walk target for a node: the node itself if on land, else the nearest land point."""
        p = nearest_land(mask, node.pos[0], node.pos[1], 6)
        return p if p is not None else node.pos

    def draw(self, surf, camera, t, hover=None, labels=True):
        """Node markers, then (with `labels`) the name labels. The world map draws the labels itself with
        draw_labels after the player, so the sprite never covers a label (e.g. "· Chưa đủ chứng cứ")."""
        view = surf.get_rect().inflate(80, 80)
        for n in self.nodes:
            sx, sy = camera.to_screen(n.pos)
            sx, sy = int(sx), int(sy)
            if not view.collidepoint(sx, sy):
                continue
            if n.state == unlocks.AVAILABLE:
                ring = DRAW_RADIUS + 4 + int(6 * (0.5 + 0.5 * math.sin(t * 4.0)))
                pygame.draw.circle(surf, theme.ACCENT, (sx, sy), ring, 3)
                pygame.draw.circle(surf, theme.SHADOW, (sx, sy + 2), DRAW_RADIUS)
                pygame.draw.circle(surf, theme.ACCENT, (sx, sy), DRAW_RADIUS)
                pygame.draw.circle(surf, theme.TEXT_DARK, (sx, sy), DRAW_RADIUS, 2)
                pygame.draw.circle(surf, theme.TEXT_DARK, (sx, sy), 5)
            elif n.state == unlocks.ATTEMPTED:
                ring = DRAW_RADIUS + 4 + int(6 * (0.5 + 0.5 * math.sin(t * 4.0)))
                pygame.draw.circle(surf, theme.ATTEMPT, (sx, sy), ring, 3)
                pygame.draw.circle(surf, theme.SHADOW, (sx, sy + 2), DRAW_RADIUS)
                pygame.draw.circle(surf, theme.ATTEMPT, (sx, sy), DRAW_RADIUS)
                pygame.draw.circle(surf, theme.TEXT_DARK, (sx, sy), DRAW_RADIUS, 2)
                draw_icon(surf, "alert", (sx, sy), 24, theme.TEXT_DARK, 4)
            elif n.state == unlocks.COMPLETED:
                pygame.draw.circle(surf, theme.SHADOW, (sx, sy + 2), DRAW_RADIUS)
                pygame.draw.circle(surf, theme.SUCCESS, (sx, sy), DRAW_RADIUS)
                pygame.draw.circle(surf, theme.TEXT_DARK, (sx, sy), DRAW_RADIUS, 2)
                draw_icon(surf, "check", (sx, sy), 22, theme.TEXT, 4)
            else:
                pygame.draw.circle(surf, theme.SHADOW, (sx, sy + 2), DRAW_RADIUS)
                pygame.draw.circle(surf, theme.LOCKED, (sx, sy), DRAW_RADIUS)
                pygame.draw.circle(surf, theme.TEXT_DARK, (sx, sy), DRAW_RADIUS, 2)
                draw_icon(surf, "lock", (sx, sy), 20, theme.TEXT_DARK, 3)
        if labels:
            self.draw_labels(surf, camera, hover)

    def draw_labels(self, surf, camera, hover=None):
        view = surf.get_rect().inflate(80, 80)
        for n in self.nodes:
            sx, sy = camera.to_screen(n.pos)
            sx, sy = int(sx), int(sy)
            if not view.collidepoint(sx, sy):
                continue
            label = n.location.name
            if hover is n and n.state == unlocks.LOCKED:
                label = n.location.name + " · Khóa"
            elif hover is n and n.state == unlocks.ATTEMPTED:
                label = n.location.name + " · " + ATTEMPTED_LABEL
            dy = self._label_offsets().get(n.id, DRAW_RADIUS + 14)
            text.draw_outlined(surf, label, (sx, sy + dy), theme.FONT_SMALL, theme.MAP_LABEL,
                               theme.MAP_LABEL_OUTLINE, "bold", width=2)

    def _label_offsets(self):
        """Label below the node, or above it when it would overlap a label placed earlier (close nodes)."""
        if getattr(self, "_offsets", None) is None:
            placed, out = [], {}
            for n in self.nodes:
                w = text.text_width(n.location.name, theme.FONT_SMALL, "bold") + 8
                h = text.line_height(theme.FONT_SMALL, "bold")
                for dy in (DRAW_RADIUS + 14, -(DRAW_RADIUS + 14), DRAW_RADIUS + 14 + h):
                    rect = pygame.Rect(0, 0, w, h)
                    rect.center = (int(n.pos[0]), int(n.pos[1] + dy))
                    if not any(rect.colliderect(p) for p in placed):
                        break
                placed.append(rect)
                out[n.id] = dy
            self._offsets = out
        return self._offsets

    def draw_minimap(self, surf, origin, scale, player=None, player_color=None):
        """Minimap markers. With `player` (minimap point) the player dot is drawn above the round markers but
        below the attempted "!" triangles, so the "!" stays readable when the player stands on that node."""
        alerts = []
        for n in self.nodes:
            p = (int(origin[0] + n.pos[0] * scale[0]), int(origin[1] + n.pos[1] * scale[1]))
            if n.state == unlocks.ATTEMPTED:
                alerts.append(p)
                continue
            color = {unlocks.AVAILABLE: theme.ACCENT, unlocks.COMPLETED: theme.SUCCESS}.get(n.state, theme.LOCKED)
            pygame.draw.circle(surf, color, p, 4)
            pygame.draw.circle(surf, theme.TEXT_DARK, p, 4, 1)
        if player is not None:
            pygame.draw.circle(surf, player_color or theme.DANGER_TEXT, player, 4)
        for p in alerts:
            draw_minimap_alert(surf, p)


def draw_minimap_alert(surf, p):
    """Minimap marker of an attempted location: an orange warning triangle with a dark "!" (shape + icon)."""
    x, y = p
    pts = [(x, y - 7), (x + 7, y + 5), (x - 7, y + 5)]
    pygame.draw.polygon(surf, theme.ATTEMPT, pts)
    pygame.draw.polygon(surf, theme.TEXT_DARK, pts, 1)
    pygame.draw.line(surf, theme.TEXT_DARK, (x, y - 3), (x, y + 1), 2)
    pygame.draw.rect(surf, theme.TEXT_DARK, pygame.Rect(x - 1, y + 2, 2, 2))
