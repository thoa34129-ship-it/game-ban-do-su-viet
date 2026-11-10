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
MARKER_CLEAR = DRAW_RADIUS + 4   # half size of the square around a marker (circle, outline, shadow) kept free
LABEL_BELOW = DRAW_RADIUS + 16   # default label centre below the node (clear of the NPC sprite beside it)
LABEL_PAD = 8                    # label rect = text width + LABEL_PAD (LABEL_PAD / 2 on each side)
LABEL_SIDE = MARKER_CLEAR + 4    # gap between the node centre and a label placed left/right of it


def marker_rect(pos, radius=MARKER_CLEAR):
    """World rect kept free around the marker at `pos` (labels never cover another node's marker)."""
    return pygame.Rect(int(pos[0] - radius), int(pos[1] - radius), 2 * radius, 2 * radius)


def _overlap(a, b):
    c = a.clip(b)
    return c.w * c.h


def label_candidates(w, h):
    """(anchor, dx, dy) of a w x h label relative to the node centre, in order of preference: below, above,
    small sideways nudges below/above, right, left, one line further below/above, then right/left shifted."""
    b = LABEL_BELOW
    out = [("center", 0, b), ("center", 0, -b)]
    for f in (0.25, 0.5):
        n = int(w * f)
        out += [("center", n, b), ("center", -n, b), ("center", n, -b), ("center", -n, -b)]
    out += [("midleft", LABEL_SIDE, 0), ("midright", -LABEL_SIDE, 0)]
    for dy in (b + h, -(b + h)):
        out += [("center", 0, dy), ("center", int(w * 0.5), dy), ("center", -int(w * 0.5), dy)]
    for dy in (h, -h):
        out += [("midleft", LABEL_SIDE, dy), ("midright", -LABEL_SIDE, dy)]
    return out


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
        self.obstacles = []   # extra world rects labels keep off (the NPC sprites, see avoid)
        self._places = None

    def avoid(self, rects):
        """Labels are placed again keeping off `rects` too (world/npcs.py passes the NPC sprite rects)."""
        self.obstacles = [pygame.Rect(r) for r in rects]
        self._places = None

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
            anchor, dx, dy = self._label_places()[n.id]
            # side labels grow away from the node, so the hover suffix never covers the node's own marker
            ax = dx + (LABEL_PAD // 2 if anchor == "midleft" else -(LABEL_PAD // 2) if anchor == "midright" else 0)
            text.draw_outlined(surf, label, (sx + ax, sy + dy), theme.FONT_SMALL, theme.MAP_LABEL,
                               theme.MAP_LABEL_OUTLINE, "bold", anchor=anchor, width=2)

    @staticmethod
    def _label_size(node):
        return (text.text_width(node.location.name, theme.FONT_SMALL, "bold") + LABEL_PAD,
                text.line_height(theme.FONT_SMALL, "bold"))

    @staticmethod
    def _place_rect(node, size, place):
        anchor, dx, dy = place
        rect = pygame.Rect((0, 0), size)
        setattr(rect, anchor, (int(node.pos[0]) + dx, int(node.pos[1]) + dy))
        return rect

    def label_rect(self, node):
        """World-space rect of the default name label of `node` (same placement as draw_labels)."""
        return self._place_rect(node, self._label_size(node), self._label_places()[node.id])

    def _label_places(self):
        """Per node (anchor, dx, dy): the first candidate (label_candidates) that covers no other node's marker
        and no label placed earlier; in a dense cluster the candidate with the least weighted overlap."""
        if self._places is None:
            markers = [(n, marker_rect(n.pos)) for n in self.nodes]
            placed, out = [], {}
            for n in self.nodes:
                size = self._label_size(n)
                best = None
                for place in label_candidates(*size):
                    rect = self._place_rect(n, size, place)
                    cost = 50 * sum(_overlap(rect, m) for o, m in markers if o is not n)
                    cost += 4 * sum(_overlap(rect, p) for p in placed)
                    cost += 6 * sum(_overlap(rect, r) for r in self.obstacles)
                    if best is None or cost < best[0]:
                        best = (cost, place, rect)
                    if cost == 0:
                        break
                placed.append(best[2])
                out[n.id] = best[1]
            self._places = out
        return self._places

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
