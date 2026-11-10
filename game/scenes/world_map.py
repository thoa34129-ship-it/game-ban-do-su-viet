"""World map (FR-2.3/2.4, §B11.4): scrolling map, player movement (WASD/arrows or click/tap-to-move with A*),
location nodes, HUD (chapter, fragments x/N, 'Dòng thời gian', 'Menu', mode badge), minimap 220x238.

Node states, fragments and timeline availability read only `run`. A chapter whose record is completed and has
no run, or whose run is submitted, opens with the modal "Chương đã hoàn thành." [Chơi lại chương]
[Xem bản đồ]; "Xem bản đồ" shows record.completed_locations as completed and nodes only show a toast.
Locations played without enough evidence (run.location_attempts) show the "Chưa đủ chứng cứ" state: orange
node with a "!" icon, a "!" triangle on the minimap, a hover label, a toast and "Nhấn E để điều tra lại".
The "Cách chơi" overlay (scenes/tutorial.py) opens once, the first time a chapter map is entered.
HUD button "Hồ sơ (J)" (key J) opens the Hồ sơ điều tra overlay (scenes/dossier.py): left of "Dòng thời gian" in
the top bar, or on its own row under the bar's left end when the chapter title and the fragment pill leave no
room. Entered from the UI (brief=True), a chapter shows the "Nhiệm vụ" briefing once (SaveManager.needs_briefing),
followed by "Cách chơi" when that was never seen."""

import pygame

from core import input as inp
from core.scene import Scene
from logic import unlocks
from logic.geo import nearest_land
from logic.pathfinding import find_path
from ui import text, theme
from ui.widgets import Button, Modal, draw_badge, draw_icon, draw_tooltip
from world.camera import Camera
from world.map_renderer import MINIMAP_SIZE
from world.nodes import ATTEMPTED_LABEL, INTERACT_RADIUS, NodeLayer
from world.npcs import NpcLayer
from world.player import Player

TOPBAR_H = 64
CANT_REACH = "Không thể đến đó"
VIEW_ONLY_TOAST = "Đã điều tra – chọn Chơi lại chương để làm lại"
COMPLETED_TEXT = "Chương đã hoàn thành."
START_OFFSET_Y = 50   # below the node: the 44 px sprite does not cover the marker, still inside INTERACT_RADIUS
BADGE_MAX_W = 360     # mode badge ("Trực tuyến · <tên>") incl. its padding; longer names end with "…"
BADGE_PAD = 24        # draw_badge adds 24 px around the text
DOSSIER_W = 112
DOSSIER_LABEL = "Hồ sơ (J)"
HUD_GAP = 8


def dossier_rect(pill, timeline):
    """Rect of "Hồ sơ (J)": in the top bar left of "Dòng thời gian" when the fragment pill leaves room, otherwise a
    row under the bar's left end (free: the badge row is right-aligned, toasts are centred, the hint is at the
    bottom and the minimap bottom-right)."""
    x = timeline.x - HUD_GAP - DOSSIER_W
    if pill.right + HUD_GAP <= x:
        return pygame.Rect(x, 8, DOSSIER_W, 48)
    return pygame.Rect(16, TOPBAR_H + 8, DOSSIER_W, 44)


class WorldMapScene(Scene):
    active_time = True

    def __init__(self, app, chapter_id, brief=False):
        super().__init__(app)
        self.cid = chapter_id
        self.brief = brief    # opened from the UI: show the "Nhiệm vụ" briefing the first time
        self.chapter = app.session.content.chapter(chapter_id)
        self.world = app.world()
        self.nodes = NodeLayer(self.chapter, self.world.proj)
        self.npcs = NpcLayer(self.nodes, self.world.mask)  # each node's NPC standing beside it
        self.camera = Camera(app.size[0], app.size[1], self.world.size[0], self.world.size[1])
        self.player = Player((0, 0), self.world.mask, on_step=lambda: app.play("footstep", 0.25))
        self.modal = None
        self.view_only = False
        self.pending_node = None
        self.prompt_node = None
        self.hover_node = None
        self.cam_focus = None
        self.timeline_was_available = False
        self._placed = False
        self.hud_rects = {}   # last drawn HUD rects (pill, badge, unsynced icon, dossier) for layout checks
        self.minimap_rect = pygame.Rect(app.size[0] - MINIMAP_SIZE[0] - 16, app.size[1] - MINIMAP_SIZE[1] - 16,
                                        MINIMAP_SIZE[0], MINIMAP_SIZE[1])
        self.btn_timeline = Button((app.size[0] - 430, 8, 220, 48), "Dòng thời gian (T)", self.open_timeline,
                                   size=theme.FONT_SMALL)
        self.btn_menu = Button((app.size[0] - 200, 8, 184, 48), "Menu (Esc)", self.go_menu, size=theme.FONT_SMALL)
        self.btn_dossier = Button((app.size[0] - 430 - HUD_GAP - DOSSIER_W, 8, DOSSIER_W, 48), DOSSIER_LABEL,
                                  self.open_dossier, size=theme.FONT_SMALL)
        self.btn_investigate = Button((440, app.size[1] - 84, 400, 56), "Điều tra", self._investigate_prompt,
                                      primary=True)

    # ------------------------------------------------------------------ state

    @property
    def save(self):
        return self.app.session.save

    def counts_active_time(self):
        return not self.view_only and self.modal is None

    def on_enter(self):
        self.app.chapter_id = self.cid
        self._load_state()
        if self.brief and not self.view_only and self.save.needs_briefing(self.cid):
            from scenes.dossier import BriefingScene

            self.app.scenes.push(BriefingScene(self.app, self.cid))  # then "Cách chơi" if never seen
        elif not self.app.settings.get("tutorial_seen"):
            from scenes.tutorial import TutorialScene

            self.app.scenes.push(TutorialScene(self.app))  # shown once; reopen from Cài đặt → "Cách chơi"

    def on_resume(self):
        self.app.chapter_id = self.cid
        self._load_state()

    def _load_state(self):
        had_run = self.save.run(self.cid) is not None
        run = self.save.ensure_run(self.cid)
        if run is not None and not had_run:
            self.app.track("chapter_start", self.cid, {"run_id": run["run_id"]})
        if run is None or run.get("submitted"):
            self._enter_view_only(show_modal=True)
        else:
            self.view_only = False
        self._refresh()
        if not self._placed:
            self._place_player()

    def _enter_view_only(self, show_modal):
        self.view_only = True
        self.pending_node = None
        self.player.path = []
        if show_modal and self.modal is None:
            self.modal = Modal(self.chapter.title, COMPLETED_TEXT,
                               [("Chơi lại chương", self.replay), ("Xem bản đồ", self._close_modal)], cancel=1)

    def _close_modal(self):
        self.modal = None

    def replay(self):
        """'Chơi lại chương': a fresh run only; record, dirty flags and review are untouched (H1)."""
        self.app.play("click")
        run = self.save.replay(self.cid)
        self.app.track("chapter_start", self.cid, {"run_id": run["run_id"], "replay": True})
        self.modal = None
        self.view_only = False
        self.timeline_was_available = False
        self._refresh()
        self._place_player()

    def completed_ids(self):
        view = self.save.view(self.cid)
        part = view["record"] if self.view_only else view["run"]
        return list((part or {}).get("completed_locations") or [])

    def attempted_ids(self):
        """Locations of the current run played without enough evidence ("Chưa đủ chứng cứ"), not completed."""
        if self.view_only:
            return []
        run = self.save.view(self.cid)["run"] or {}
        return sorted((run.get("location_attempts") or {}).keys())

    def fragment_ids(self):
        view = self.save.view(self.cid)
        part = view["record"] if self.view_only else view["run"]
        return list((part or {}).get("fragments") or [])

    def fragments(self):
        return len(self.fragment_ids())

    def timeline_available(self):
        return not self.view_only and unlocks.timeline_available(self.chapter, self.completed_ids())

    def _refresh(self):
        self.nodes.set_states(self.completed_ids(), view_only=self.view_only, attempted_ids=self.attempted_ids())
        available = self.timeline_available()
        if available and not self.timeline_was_available and self._placed:
            self.app.toast("Đã mở khóa Dòng thời gian!")
        self.timeline_was_available = available
        self.btn_timeline.enabled = available
        left = len(unlocks.remaining_locations(self.chapter, self.completed_ids()))
        tip = "Còn %d địa điểm cần điều tra" % left
        attempted = len(self.attempted_ids())
        if attempted:
            tip += " (%d %s)" % (attempted, ATTEMPTED_LABEL.lower())
        self.btn_timeline.tooltip = None if available else tip

    def _place_player(self):
        first = unlocks.first_available(self.chapter, self.completed_ids(), self.attempted_ids())
        node = self.nodes.by_id.get(first.id) if first else self.nodes.nodes[0]
        x, y = node.pos
        p = nearest_land(self.world.mask, x, y + START_OFFSET_Y, 6)
        if p is None:
            p = nearest_land(self.world.mask, x, y, 6) or node.pos
        self.player.place(p)
        self.camera.snap(p)
        self._placed = True

    # ------------------------------------------------------------------ actions

    def go_menu(self):
        self.app.play("click")
        if not self.view_only:
            self.save.menu_return(self.cid)  # merge the run (play time) into record + sync trigger
        self.app.chapter_id = None
        self.app.scenes.pop()

    def open_timeline(self):
        if not self.timeline_available():
            if self.view_only:
                self.app.toast(VIEW_ONLY_TOAST)
            else:
                self.app.toast(self.btn_timeline.tooltip or "Chưa mở khóa Dòng thời gian")
            return
        from scenes.timeline import TimelineScene

        self.app.play("click")
        self.app.scenes.push(TimelineScene(self.app, self.cid))

    def open_dossier(self):
        """"Hồ sơ (J)": the dossier of this chapter (also in view-only mode: it then shows the record)."""
        from scenes.dossier import DossierScene

        self.pending_node = None
        self.player.path = []
        self.app.play("click")
        self.app.scenes.push(DossierScene(self.app, self.cid, self.completed_ids(), self.attempted_ids(),
                                          self.fragment_ids()))

    def open_quest(self, location_id):
        from scenes.quest import QuestScene

        self.pending_node = None
        self.player.path = []
        self.app.play("click")
        self.app.scenes.push(QuestScene(self.app, self.cid, location_id))

    def interact(self, node):
        self.pending_node = None
        if self.view_only:
            self.app.toast(VIEW_ONLY_TOAST)
            return
        loc = node.location
        if node.state == unlocks.LOCKED:
            done = self.completed_ids()
            names = [self.chapter.location_by_id[r].name for r in unlocks.missing_requirements(loc, done)
                     if r in self.chapter.location_by_id]
            self.app.toast("Cần điều tra trước: " + ", ".join(names) if names else "Địa điểm đang khóa")
        elif node.state == unlocks.COMPLETED:
            self.app.toast("Đã điều tra: " + loc.name)
        else:
            # attempted: no toast here (it would cover the quest header); the quest shows "Điều tra lại (lần n)"
            self.open_quest(loc.id)

    def _investigate_prompt(self):
        if self.prompt_node is not None:
            self.interact(self.prompt_node)

    def click_world(self, world_pos):
        """Click/tap on the map: a node -> walk there and open it on arrival; land or near-coast sea -> walk;
        sea more than 3 cells from land -> toast only (AC 11). Clicking a node's NPC counts as clicking the node."""
        node = self.nodes.hit(world_pos) or self.npcs.hit(world_pos)
        self.cam_focus = None
        if node is not None:
            if self._dist(node.pos, self.player.pos) <= INTERACT_RADIUS:
                self.interact(node)
                return True
            target = self.nodes.approach_point(node, self.world.mask)
            path = find_path(self.world.mask, self.player.pos, target)
            if path is None:
                self.app.toast(CANT_REACH)
                return False
            self.player.set_path(path)
            self.pending_node = node
            return True
        path = find_path(self.world.mask, self.player.pos, world_pos)
        if path is None:
            self.app.toast(CANT_REACH)
            return False
        self.pending_node = None
        self.player.set_path(path)
        return True

    @staticmethod
    def _dist(a, b):
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5

    def _minimap_scale(self):
        return (MINIMAP_SIZE[0] / float(self.world.size[0]), MINIMAP_SIZE[1] / float(self.world.size[1]))

    # ------------------------------------------------------------------ events

    def handle_event(self, ev):
        if self.modal is not None:
            self.modal.handle(ev)
            if not self.modal.open:
                self.modal = None
            return
        for btn in (self.btn_dossier, self.btn_timeline, self.btn_menu):
            if btn.handle(ev):
                if not btn.enabled and ev.kind == inp.POINTER_UP:
                    self.open_timeline()  # explains why it is disabled
                return
        if self.prompt_node is not None and self.app.input.last_touch and self.btn_investigate.handle(ev):
            return
        if ev.kind == inp.KEY_DOWN:
            if ev.is_("back"):
                self.go_menu()
            elif ev.is_("timeline"):
                self.open_timeline()
            elif ev.is_("dossier"):
                self.open_dossier()
            elif ev.is_("interact") and self.prompt_node is not None:
                self.cam_focus = None
                self.interact(self.prompt_node)
            elif (ev.key in (pygame.K_c, pygame.K_SPACE)) and self.cam_focus is not None:
                self.cam_focus = None
            return
        if ev.kind == inp.POINTER_MOVE:
            world = self.camera.to_world(ev.pos)
            self.hover_node = self.nodes.hit(world) if ev.pos[1] > TOPBAR_H else None
            return
        if ev.kind == inp.POINTER_DOWN:
            if ev.pos[1] <= TOPBAR_H:
                return
            if self.cam_focus is not None:
                recenter_rect = pygame.Rect(self.minimap_rect.x, self.minimap_rect.y - 38, self.minimap_rect.w, 34)
                if recenter_rect.collidepoint(ev.pos):
                    self.cam_focus = None
                    return
            if self.minimap_rect.collidepoint(ev.pos):
                sx, sy = self._minimap_scale()
                self.cam_focus = ((ev.pos[0] - self.minimap_rect.x) / sx, (ev.pos[1] - self.minimap_rect.y) / sy)
                return
            self.click_world(self.camera.to_world(ev.pos))

    # ------------------------------------------------------------------ frame

    def update(self, dt):
        if self.modal is not None:
            return
        move = self.app.input.move_vector()
        if move != (0, 0) or self.player.path:
            self.cam_focus = None
            if move != (0, 0):
                self.pending_node = None
        self.player.update(dt, move)
        self.camera.update(self.cam_focus or self.player.pos, dt)
        node = self.nodes.nearest(self.player.pos, INTERACT_RADIUS)
        if self.cam_focus is not None:
            cx, cy = self.cam_focus
            if self._dist((cx, cy), self.player.pos) > 600:
                node = None
        self.prompt_node = node
        self.npcs.update(dt, self.player.pos, node)  # that node's NPC turns to the player ...
        if node is not None and not self.player.moving:
            self.player.face_towards(self.npcs.spot(node.id))  # ... and the player turns to the NPC
        if self.pending_node is not None and node is self.pending_node:
            self.interact(node)
        elif self.pending_node is not None and not self.player.path:
            self.pending_node = None  # arrived as close as land allows but still outside the radius

    def draw(self, surf):
        surf.blit(self.world.surface, (0, 0), self.camera.rect)
        if self.player.path:
            for p in self.player.path[-1:]:
                sx, sy = self.camera.to_screen(p)
                pygame.draw.circle(surf, theme.ACCENT, (int(sx), int(sy)), 6, 2)
        self.nodes.draw(surf, self.camera, self.app.time, self.hover_node, labels=False)
        # NPCs y-sorted around the player (feet above the player's feet are drawn behind it)
        self.npcs.draw(surf, self.camera, self.app.time, split_y=self.player.y, front=False)
        self.player.draw(surf, self.camera)
        self.npcs.draw(surf, self.camera, self.app.time, split_y=self.player.y, front=True)
        self.nodes.draw_labels(surf, self.camera, self.hover_node)  # above the sprites
        self._draw_hud(surf)
        if self.modal is not None:
            self.modal.draw(surf)

    def _draw_hud(self, surf):
        w, h = surf.get_size()
        bar = pygame.Surface((w, TOPBAR_H), pygame.SRCALPHA)
        bar.fill((18, 29, 41, 230))
        surf.blit(bar, (0, 0))
        text.draw(surf, self.chapter.title, (16, 6), theme.FONT_BODY, theme.TEXT, "bold")
        text.draw(surf, self.chapter.period_label, (16, 36), theme.FONT_SMALL, theme.TEXT_MUTED)
        title_w = text.text_width(self.chapter.title, theme.FONT_BODY, "bold")
        period_w = text.text_width(self.chapter.period_label, theme.FONT_SMALL)
        fx = 16 + max(title_w, period_w) + 20
        frag_str = "Mảnh ghép %d/%d" % (self.fragments(), len(self.chapter.locations))
        frag_w = text.text_width(frag_str, theme.FONT_BODY)
        pill_rect = pygame.Rect(fx, 14, frag_w + 48, 36)
        pill_surf = pygame.Surface(pill_rect.size, pygame.SRCALPHA)
        pill_surf.fill((28, 42, 60, 210))
        surf.blit(pill_surf, pill_rect.topleft)
        pygame.draw.rect(surf, (70, 96, 126), pill_rect, 1, border_radius=6)
        draw_icon(surf, "fragment", (pill_rect.x + 16, pill_rect.centery), 22, theme.ACCENT)
        text.draw(surf, frag_str, (pill_rect.x + 32, pill_rect.centery),
                  theme.FONT_BODY, theme.TEXT, anchor="midleft")
        # Mode badge: its own row just under the top bar, right-aligned with "Menu", so it never shares space with
        # the chapter title or "Mảnh ghép" (a long title leaves too little room in the bar, e.g. chapter 2);
        # a long display name is cut with "…" (names may be 50 characters long).
        label = text.ellipsize(self.app.session.badge, BADGE_MAX_W - BADGE_PAD, theme.FONT_SMALL, "bold")
        badge = draw_badge(surf, label, (self.btn_menu.rect.right, TOPBAR_H + 8))
        unsynced = None
        if self.save.show_unsynced:
            unsynced = pygame.Rect(0, 0, 20, 20)
            unsynced.center = (badge.left - 18, badge.centery)
            draw_icon(surf, "unsynced", unsynced.center, 20, theme.DANGER_TEXT)
        self.btn_dossier.rect = dossier_rect(pill_rect, self.btn_timeline.rect)
        self.hud_rects = {"pill": pill_rect, "badge": badge, "unsynced": unsynced, "dossier": self.btn_dossier.rect}
        self.btn_dossier.draw(surf)
        self.btn_timeline.draw(surf)
        self.btn_menu.draw(surf)
        if self.btn_timeline.hovered and self.btn_timeline.tooltip:
            draw_tooltip(surf, self.btn_timeline.tooltip, (self.btn_timeline.rect.centerx, badge.bottom + 40))
        # minimap
        mm = self.minimap_rect
        if self.cam_focus is not None:
            recenter_rect = pygame.Rect(mm.x, mm.y - 36, mm.w, 30)
            rc_surf = pygame.Surface(recenter_rect.size, pygame.SRCALPHA)
            rc_surf.fill((28, 42, 60, 230))
            surf.blit(rc_surf, recenter_rect.topleft)
            pygame.draw.rect(surf, theme.ACCENT, recenter_rect, 1, border_radius=6)
            text.draw(surf, "◎ Về nhân vật (C)", (recenter_rect.centerx, recenter_rect.centery),
                      theme.FONT_SMALL, theme.ACCENT, "bold", anchor="center")
        pygame.draw.rect(surf, theme.BG_DEEP, mm.inflate(6, 6), border_radius=6)
        surf.blit(self.world.minimap, mm)
        sx, sy = self._minimap_scale()
        view = self.camera.rect
        pygame.draw.rect(surf, theme.TEXT, pygame.Rect(mm.x + int(view.x * sx), mm.y + int(view.y * sy),
                                                        max(2, int(view.w * sx)), max(2, int(view.h * sy))), 1)
        px, py = self.player.pos
        # the player dot goes under the "!" triangles of attempted nodes (draw_minimap)
        self.nodes.draw_minimap(surf, mm.topleft, (sx, sy), player=(mm.x + int(px * sx), mm.y + int(py * sy)),
                                player_color=theme.DANGER_TEXT)
        pygame.draw.rect(surf, theme.BORDER, mm.inflate(6, 6), 2, border_radius=6)
        # bottom prompt
        if self.prompt_node is not None:
            name = self.prompt_node.location.name
            again = self.prompt_node.state == unlocks.ATTEMPTED
            if self.app.input.last_touch:
                self.btn_investigate.label = ("Điều tra lại: " if again else "Điều tra: ") + name
                self.btn_investigate.draw(surf)
            else:
                label = ("Nhấn E để điều tra lại (%s): %s" % (ATTEMPTED_LABEL.lower(), name) if again
                         else "Nhấn E để điều tra: " + name)
                img = text.render(label, theme.FONT_BODY, theme.TEXT, "bold")
                rect = img.get_rect(midbottom=(w // 2, h - 24)).inflate(28, 14)
                pygame.draw.rect(surf, theme.BG_DEEP, rect, border_radius=10)
                pygame.draw.rect(surf, theme.ACCENT, rect, 2, border_radius=10)
                surf.blit(img, img.get_rect(center=rect.center))
        else:
            if self.cam_focus is not None:
                hint = "Đang xem bản đồ · Nhấn C, Space hoặc nhấp vào bản đồ để về nhân vật"
            else:
                hint = "WASD/mũi tên để đi, nhấp chuột hoặc chạm để di chuyển, E/Enter để điều tra · J: hồ sơ"
            text.draw_outlined(surf, hint, (16, h - 34), theme.FONT_SMALL, theme.TEXT, theme.MAP_LABEL_OUTLINE,
                               anchor="topleft", width=1)
