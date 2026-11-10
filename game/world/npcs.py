"""NPCs standing next to their location node on the world map (ui/sprites.py, same look as the portrait).

Placement is computed once per chapter: the first of a few feet positions beside the node (right, left, further
right, further left) whose sprite rect overlaps the least with node markers, other nodes' pulsing rings, other NPCs
and the name labels, and whose feet stand on land. The node marker ("!", padlock, check) is never covered. Then
the labels are placed again keeping off the sprites (NodeLayer.avoid), so a label moves where the sprite took
its place; labels are drawn after the sprites anyway.

Locked locations show a grey, faceless, still silhouette (the NPC is waiting, unlock to meet them); other states
show the NPC with a breathing idle, each NPC with its own phase and period so they do not bob in sync. The NPC of
the location the player is next to turns to face the player. Clicking/tapping an NPC counts as clicking its node."""

import random

import pygame

from logic import unlocks
from logic.geo import is_land
from ui import sprites
from world.nodes import CLICK_RADIUS, DRAW_RADIUS

# feet offsets from the node centre, in order of preference (beside the node first, lower/further out in clusters)
CANDIDATES = ((40, 20), (-40, 20), (56, 20), (-56, 20), (40, 52), (-40, 52), (64, 52), (-64, 52), (72, 20),
              (-72, 20), (40, 36), (-40, 36), (88, 20), (-88, 20), (88, 52), (-88, 52), (24, 80), (-24, 80),
              (40, -8), (-40, -8))
MARKER_WEIGHT = 40
LABEL_WEIGHT = 8
HIT_PAD = 4
OFF_LAND_PENALTY = 3000   # standing in the sea / abroad is worse than a label drawn over the sprite


def _circle_rect(pos, radius):
    return pygame.Rect(int(pos[0] - radius), int(pos[1] - radius), 2 * radius, 2 * radius)


def _overlap(a, b):
    c = a.clip(b)
    return c.w * c.h


def sprite_rect(feet):
    """World rect of a sprite frame whose feet stand at `feet`."""
    return pygame.Rect(int(round(feet[0] - sprites.FEET[0])), int(round(feet[1] - sprites.FEET[1])),
                       sprites.FRAME_W, sprites.FRAME_H)


class NpcSpot:
    __slots__ = ("node", "key", "feet", "rect", "facing", "phase", "period")

    def __init__(self, node, key, feet, phase, period):
        self.node = node
        self.key = key
        self.feet = feet
        self.rect = sprite_rect(feet)
        self.facing = "down"
        self.phase = phase
        self.period = period


class NpcLayer:
    def __init__(self, node_layer, mask):
        self.layer = node_layer
        nodes = node_layer.nodes
        markers = [_circle_rect(n.pos, DRAW_RADIUS + 2) for n in nodes]
        rings = [_circle_rect(n.pos, CLICK_RADIUS) for n in nodes]
        labels = [node_layer.label_rect(n) for n in nodes]
        self.spots = []
        for idx, n in enumerate(nodes):
            best = None
            for dx, dy in CANDIDATES:
                feet = (n.pos[0] + dx, n.pos[1] + dy)
                rect = sprite_rect(feet)
                score = MARKER_WEIGHT * sum(_overlap(rect, m) for m in markers)
                score += sum(_overlap(rect, r) for j, r in enumerate(rings) if j != idx)
                score += MARKER_WEIGHT * sum(_overlap(rect, s.rect) for s in self.spots)
                score += LABEL_WEIGHT * sum(_overlap(rect, lb) for lb in labels)
                if not is_land(mask, feet[0], feet[1]):
                    score += OFF_LAND_PENALTY
                if best is None or score < best[0]:
                    best = (score, feet)
            npc = n.location.npc
            rng = random.Random("sprite:" + str(getattr(npc, "name", n.id)))
            period = rng.uniform(1.5, 2.1)
            phase = rng.uniform(0.0, period)
            self.spots.append(NpcSpot(n, sprites.npc_key(npc), best[1], phase, period))
        self.by_id = {s.node.id: s for s in self.spots}
        node_layer.avoid([s.rect for s in self.spots])  # labels move off the sprites where there is room

    def spot(self, node_id):
        """Feet position (world) of the NPC of `node_id`."""
        return self.by_id[node_id].feet

    def hit(self, world_pos):
        for s in self.spots:
            if s.rect.inflate(2 * HIT_PAD, 2 * HIT_PAD).collidepoint(int(world_pos[0]), int(world_pos[1])):
                return s.node
        return None

    def update(self, dt, player_pos, near_node=None):
        for s in self.spots:
            s.facing = "down"
            if near_node is not None and s.node is near_node:
                s.facing = sprites.facing_for(player_pos[0] - s.feet[0], player_pos[1] - s.feet[1], None)

    def draw(self, surf, camera, t, split_y=None, front=None):
        """Draw the NPCs; with `split_y`/`front` only those behind (feet_y <= split_y, front=False) or in front of
        (front=True) the player, so the player is y-sorted between them."""
        view = surf.get_rect().inflate(80, 80)
        sh = sprites.shadow()
        for s in self.spots:
            if front is not None and split_y is not None and front == (s.feet[1] <= split_y):
                continue
            sx, sy = camera.to_screen(s.feet)
            fx, fy = int(round(sx)), int(round(sy))
            if not view.collidepoint(fx, fy):
                continue
            surf.blit(sh, sh.get_rect(center=(fx, fy)))
            if s.node.state == unlocks.LOCKED:
                img = sprites.silhouette(s.key)
            else:
                img = sprites.frame(s.key, s.facing, "idle", sprites.idle_index(t, s.period, s.phase))
            surf.blit(img, (fx - int(sprites.FEET[0]), fy - int(sprites.FEET[1])))
