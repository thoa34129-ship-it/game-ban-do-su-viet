"""SaveManager (§B8 save format v1 + H1 sync design of plan.md section 3, N9, N10).

Local save document (one JSON string per owner key "save:v1:<owner>"):
  {version:1, owner:"guest"|"u<id>", display_name, content_version,
   chapters:{<id>: {record: ChapterProgress|null, run: Run|null}}, review: ReviewState,
   dirty_chapters:[ids], dirty_review:bool, dirty_seq:{id:int}, review_seq:int, analytics_queue:[events]}

H1 rules implemented here:
- on_trigger(c): record[c] = merge_chapter_local(record[c], payload_from_run(run[c])) in EVERY mode; owner u<id>
  -> dirty + dirty_seq += 1; write immediately; then sync() (no-op unless sync_enabled, i.e. Account mode).
- sync body is always record_to_in(record[c]); a 200 replaces record only if dirty_seq is unchanged, otherwise
  the server record is merged with the local one and the chapter stays dirty.
- replay(c) replaces ONLY run.
- rule "phải đủ chứng cứ": complete_location only after every question of the location ended correct;
  attempt_location records a failed attempt (run.location_attempts, local only) and both keep the FIRST answer of
  each question in the run (retries never raise the score). Same trigger path: merge, write, sync. A quest in
  progress is written locally after every try (run.pending_attempt); leaving it early (Esc -> "Thoát", or closing
  the game) is settled as a failed attempt (settle_attempt), so a first attempt can never be thrown away.
"""

import json
import time
import uuid

from content import loader
from logic import review as review_logic
from logic import unlocks
from logic.progress_merge import merge_chapter_local, payload_from_run, record_to_in

SAVE_VERSION = 1
GUEST = "guest"
CORRUPT_TOAST = "Dữ liệu lưu bị lỗi, đã tạo bản mới"
EXPIRED_TOAST = "Phiên đăng nhập hết hạn – đăng nhập lại để đồng bộ"
ANALYTICS_QUEUE_CAP = 200
ACTIVE_TIME_WRITE_S = 30.0   # write the save after this much active play without a trigger (refresh-safe time)


def save_key(owner):
    return "save:v1:" + owner


def _now_ms():
    return int(time.time() * 1000)


def new_doc(owner, display_name=None, content_version=""):
    return {
        "version": SAVE_VERSION,
        "owner": owner,
        "display_name": display_name,
        "content_version": content_version,
        "chapters": {},
        "review": {"session": 0, "items": []},
        "dirty_chapters": [],
        "dirty_review": False,
        "dirty_seq": {},
        "review_seq": 0,
        "analytics_queue": [],
        # chapters whose "Nhiệm vụ" briefing was accepted (local only, never synced; older saves get [])
        "briefed_chapters": [],
    }


def _valid_doc(doc):
    return (
        isinstance(doc, dict)
        and doc.get("version") == SAVE_VERSION
        and isinstance(doc.get("chapters", {}), dict)
        and isinstance(doc.get("review", {}), dict)
        and isinstance(doc.get("dirty_chapters", []), list)
    )


def doc_has_progress(doc):
    """True if any chapter's record or run has >=1 completed location (guest merge offer, boot 4d)."""
    for local in (doc or {}).get("chapters", {}).values():
        for part in ("record", "run"):
            v = (local or {}).get(part)
            if v and v.get("completed_locations"):
                return True
    return False


def _copy(obj):
    return json.loads(json.dumps(obj))


class SaveManager:
    def __init__(self, storage, content, owner=GUEST, display_name=None, api=None, toast=None, now_ms=None, new_id=None):
        self.storage = storage
        self.content = content
        self.owner = owner
        self.display_name = display_name
        self.api = api
        self.toast = toast or (lambda text: None)
        self.now_ms = now_ms or _now_ms
        self.new_id = new_id or (lambda: uuid.uuid4().hex)
        self.data = new_doc(owner, display_name, getattr(content, "content_version", ""))
        self._unsaved_time_s = 0.0   # active play time added since the last write (add_active_time)
        # sync state (Account mode only)
        self.sync_enabled = False
        self.session_expired = False
        self.sync_failed = False
        self._jobs = []          # [("chapter", cid) | ("review", None)]
        self._inflight = None    # (job, seq, PendingRequest)
        self._csrf_retried = set()
        self._me_req = None

    # ------------------------------------------------------------------ persistence

    @property
    def key(self):
        return save_key(self.owner)

    @property
    def is_account_owner(self):
        return self.owner.startswith("u")

    def load(self):
        raw = self.storage.get(self.key)
        doc = None
        if raw:
            try:
                doc = json.loads(raw)
            except ValueError:
                doc = None
            if not _valid_doc(doc):
                stamp = int(self.now_ms() // 1000)
                self.storage.set(self.key + ":corrupt-%d" % stamp, raw)
                self.storage.remove(self.key)
                print("[save] corrupt save moved to", self.key + ":corrupt-%d" % stamp)
                self.toast(CORRUPT_TOAST)
                doc = None
        if doc is None:
            doc = new_doc(self.owner, self.display_name, self.content.content_version)
        base = new_doc(self.owner)
        for k, v in base.items():
            doc.setdefault(k, v)  # older saves: missing dirty_seq / review_seq mean 0
        doc["owner"] = self.owner
        if self.display_name is not None:
            doc["display_name"] = self.display_name
        else:
            self.display_name = doc.get("display_name")
        self.data = doc
        return self

    def write(self):
        self._unsaved_time_s = 0.0
        self.data["content_version"] = self.content.content_version
        self.data["display_name"] = self.display_name
        return self.storage.set(self.key, json.dumps(self.data, ensure_ascii=True, separators=(",", ":")))

    # ------------------------------------------------------------------ accessors

    def _local(self, cid, create=False):
        chapters = self.data["chapters"]
        local = chapters.get(cid)
        if local is None and create:
            local = chapters[cid] = {"record": None, "run": None}
        return local

    def record(self, cid):
        local = self._local(cid)
        return local.get("record") if local else None

    def run(self, cid):
        local = self._local(cid)
        return local.get("run") if local else None

    def set_record(self, cid, record):
        self._local(cid, True)["record"] = record

    def set_run(self, cid, run):
        self._local(cid, True)["run"] = run

    def records(self):
        return {cid: local.get("record") for cid, local in self.data["chapters"].items()}

    # ------------------------------------------------------------------ mission briefing ("Nhận nhiệm vụ")

    def needs_briefing(self, cid):
        """True the first time a chapter is opened: briefing never accepted and no progress recorded yet."""
        briefed = self.data.get("briefed_chapters") or []
        return cid not in briefed and self.record(cid) is None

    def mark_briefed(self, cid):
        briefed = self.data.setdefault("briefed_chapters", [])
        if cid not in briefed:
            briefed.append(cid)
        self.write()

    @property
    def review(self):
        return self.data["review"]

    @property
    def dirty_chapters(self):
        return list(self.data["dirty_chapters"])

    @property
    def dirty_review(self):
        return bool(self.data["dirty_review"])

    @property
    def has_dirty(self):
        return bool(self.data["dirty_chapters"]) or bool(self.data["dirty_review"])

    @property
    def show_unsynced(self):
        """True when the HUD shows the "Chưa đồng bộ" icon."""
        return self.has_dirty and (self.sync_failed or self.session_expired)

    @property
    def analytics_queue(self):
        return self.data["analytics_queue"]

    def _mark_dirty(self, cid):
        if cid not in self.data["dirty_chapters"]:
            self.data["dirty_chapters"].append(cid)
        self.data["dirty_seq"][cid] = int(self.data["dirty_seq"].get(cid, 0)) + 1

    def _discard_dirty(self, cid):
        self.data["dirty_chapters"] = [c for c in self.data["dirty_chapters"] if c != cid]

    # ------------------------------------------------------------------ runs (§B8 run-initialization rule)

    def _new_run(self, base_play_time_s=0):
        return {
            "run_id": self.new_id(),
            "started_at": int(self.now_ms()),
            "active_time_s": 0.0,
            "base_play_time_s": int(base_play_time_s),
            "completed_locations": [],
            "fragments": [],
            "answers": {},
            "timeline_order": None,
            "submitted": False,
            "result": None,
            # Rule "phải đủ chứng cứ": failed attempts per location of this run ({location_id: n}). Local only
            # (never part of the sync body); runs saved before this field existed simply lack it (= {}).
            "location_attempts": {},
        }

    def _resume_run(self, record):
        run = self._new_run(record.get("play_time_s") or 0)
        run["completed_locations"] = list(record.get("completed_locations") or [])
        run["fragments"] = list(record.get("fragments") or [])
        run["answers"] = {k: dict(v) for k, v in (record.get("answers") or {}).items()}
        # A failed attempt syncs its first-attempt answers through record.answers; a location that is not
        # completed but already has answers was attempted (e.g. on another device), so it keeps the "!" state.
        chapter = self.content.chapter(record.get("chapter_id")) if record.get("chapter_id") else None
        if chapter is not None:
            done = set(run["completed_locations"])
            for loc in chapter.locations:
                if loc.id not in done and any(q in run["answers"] for q in loc.question_ids):
                    run["location_attempts"][loc.id] = 1
        return run

    def _init_run(self, cid):
        """Apply the rule to one chapter without a run. Returns True if a run was created."""
        if self.run(cid) is not None:
            return False
        rec = self.record(cid)
        if rec is not None and not rec.get("completed"):
            self.set_run(cid, self._resume_run(rec))
            return True
        return False

    def init_runs(self):
        changed = False
        for cid in list(self.data["chapters"]):
            changed = self._init_run(cid) or changed
            # a quest left open when the game was closed (run.pending_attempt) counts as a failed attempt
            changed = self.settle_attempt(cid) is not None or changed
        if changed:
            self.write()
        return changed

    def ensure_run(self, cid):
        """Run for entering a chapter: existing run, a resume run, or a new empty run when there is no record.
        Returns None for a completed record without a run (the scene shows "Chương đã hoàn thành.")."""
        run = self.run(cid)
        if run is not None:
            return run
        rec = self.record(cid)
        if rec is not None and rec.get("completed"):
            return None
        if rec is None:
            self.set_run(cid, self._new_run(0))
        else:
            self._init_run(cid)
        self.write()
        return self.run(cid)

    def replay(self, cid):
        """'Chơi lại chương': replaces ONLY run (never record, dirty flags, dirty_seq or review)."""
        rec = self.record(cid)
        self.set_run(cid, self._new_run(rec.get("play_time_s") or 0 if rec else 0))
        self.write()
        return self.run(cid)

    # ------------------------------------------------------------------ progress changes + triggers

    def add_active_time(self, cid, dt):
        """Called every active frame. The save is also written after every ACTIVE_TIME_WRITE_S of active play (not
        only at the triggers), so a browser refresh loses at most that much play time (L3); no sync."""
        run = self.run(cid)
        if run is not None and not run.get("submitted"):
            run["active_time_s"] = float(run.get("active_time_s") or 0.0) + float(dt)
            self._unsaved_time_s += float(dt)
            if self._unsaved_time_s >= ACTIVE_TIME_WRITE_S:
                self.write()

    @staticmethod
    def _keep_first_answers(run, answers):
        """Scoring is not farmable by retrying: the answer record of the FIRST completed attempt of each question
        in this run is kept; later attempts (after "Chưa đủ chứng cứ") only serve to unlock the location."""
        for qid, a in (answers or {}).items():
            if qid not in run["answers"]:
                run["answers"][qid] = {"correct": bool(a["correct"]), "attempts": int(a["attempts"]),
                                       "hint_used": bool(a["hint_used"])}

    def location_attempts(self, cid, location_id):
        """Number of failed attempts ("Chưa đủ chứng cứ") of `location_id` in the current run."""
        run = self.run(cid)
        return int(((run or {}).get("location_attempts") or {}).get(location_id, 0))

    def complete_location(self, cid, location_id, answers=None):
        run = self.ensure_run(cid)
        if run is None:
            return
        chapter = self.content.chapter(cid)
        run.pop("pending_attempt", None)
        if location_id not in run["completed_locations"]:
            run["completed_locations"].append(location_id)
        loc = chapter.location_by_id.get(location_id) if chapter else None
        if loc is not None and loc.fragment.id not in run["fragments"]:
            run["fragments"].append(loc.fragment.id)
        self._keep_first_answers(run, answers)
        self.on_trigger(cid)

    def attempt_location(self, cid, location_id, answers=None):
        """A quest played to the end with >= 1 wrong question: no fragment, the location stays available and is
        marked attempted; the first-attempt answers are stored (and synced through record.answers)."""
        run = self.ensure_run(cid)
        if run is None or location_id in run["completed_locations"]:
            return
        run.pop("pending_attempt", None)
        attempts = run.setdefault("location_attempts", {})
        attempts[location_id] = int(attempts.get(location_id, 0)) + 1
        self._keep_first_answers(run, answers)
        self.on_trigger(cid)

    def stash_attempt(self, cid, location_id, answers, wrong_first):
        """Quest in progress: after every try the answers so far (finished questions + the open one once it has
        a try or a hint) are written locally as run.pending_attempt (no sync). Leaving the quest early with Esc,
        or closing the game, therefore cannot throw away a first attempt (settle_attempt)."""
        run = self.run(cid)
        if run is None or location_id in run["completed_locations"]:
            return
        run["pending_attempt"] = {"location_id": location_id, "answers": _copy(answers or {}),
                                  "wrong_first": list(wrong_first or [])}
        self.write()

    def settle_attempt(self, cid):
        """An attempt left before its end (Esc -> "Thoát", or the game was closed) counts as a failed attempt:
        the first-attempt answers are kept, the retry counter goes up (new arrangement, "!" state on the map) and
        wrong first tries enter the review queue once, as at the end of a quest. Returns the location id or None."""
        run = self.run(cid)
        pending = (run or {}).pop("pending_attempt", None)
        if not pending:
            return None
        lid = pending.get("location_id")
        if lid in run["completed_locations"]:
            self.write()
            return None
        if pending.get("wrong_first"):
            state = self.review
            for qid in pending["wrong_first"]:
                state = review_logic.record_quest_wrong(state, qid)
            self.set_review(state)
        chapter = self.content.chapter(cid)
        loc = chapter.location_by_id.get(lid) if chapter else None
        answers = pending.get("answers") or {}
        if loc is not None and unlocks.location_passed(answers, loc.question_ids):
            # every question already ended correct (left before "Tiếp"): the fragment is earned (rule 1)
            self.complete_location(cid, lid, answers)
        else:
            self.attempt_location(cid, lid, answers)
        return lid

    def submit_timeline(self, cid, order, result):
        run = self.run(cid)
        if run is None or run.get("submitted"):
            return
        run["timeline_order"] = list(order)
        run["submitted"] = True
        run["result"] = {"score": int(result["score"]), "breakdown": dict(result["breakdown"])}
        self.on_trigger(cid)

    def on_trigger(self, cid):
        """Location complete, timeline submit, menu return: merge run into record (all modes), write, sync."""
        chapter = self.content.chapter(cid)
        run = self.run(cid)
        if chapter is not None and run is not None:
            self.set_record(cid, merge_chapter_local(self.record(cid), payload_from_run(run, chapter), chapter))
            if self.is_account_owner:
                self._mark_dirty(cid)
        self.write()
        self.sync()

    def menu_return(self, cid=None):
        if cid is not None:
            self.on_trigger(cid)
        else:
            self.sync()

    def set_review(self, state):
        """Every local review change: store, review_seq += 1, dirty for account owners, write."""
        self.data["review"] = _copy(state)
        self.data["review_seq"] = int(self.data.get("review_seq", 0)) + 1
        if self.is_account_owner:
            self.data["dirty_review"] = True
        self.write()

    def end_review(self):
        """Review session end: the only review sync trigger."""
        self.write()
        self.sync()

    # ------------------------------------------------------------------ N10 views

    def view(self, cid):
        """{'record','run'} copies with ids filtered to the active bundle; stored lists are never mutated."""
        chapter = self.content.chapter(cid)
        out = {"record": None, "run": None}
        if chapter is None:
            return out
        act = loader.active_ids(chapter)
        for part in ("record", "run"):
            src = self.record(cid) if part == "record" else self.run(cid)
            if src is None:
                continue
            v = _copy(src)
            v["completed_locations"] = loader.filter_ids(src.get("completed_locations"), act.location_ids)
            v["fragments"] = loader.filter_ids(src.get("fragments"), act.fragment_ids)
            v["answers"] = loader.filter_answers(src.get("answers"), act.question_ids)
            v["timeline_order"] = loader.filter_timeline(src.get("timeline_order"), act.timeline_event_ids)
            if part == "run":
                done = set(v["completed_locations"])
                v["location_attempts"] = {k: int(n) for k, n in (src.get("location_attempts") or {}).items()
                                          if k in act.location_ids and k not in done and int(n) > 0}
            out[part] = v
        return out

    def review_view(self):
        return loader.filter_review(self.review, self.content.question_by_id)

    # ------------------------------------------------------------------ sync (Account mode)

    @property
    def sync_idle(self):
        return self._inflight is None and not self._jobs

    def sync(self):
        if not self.sync_enabled or self.session_expired or self.api is None:
            return
        busy = set(self._jobs)
        if self._inflight is not None:
            busy.add(self._inflight[0])
        for cid in list(self.data["dirty_chapters"]):
            if ("chapter", cid) not in busy:
                self._jobs.append(("chapter", cid))
        if self.data["dirty_review"] and ("review", None) not in busy:
            self._jobs.append(("review", None))
        self._start_next()

    def _start_next(self):
        while self._inflight is None and self._jobs:
            kind, cid = self._jobs.pop(0)
            if kind == "chapter":
                rec = self.record(cid)
                if cid not in self.data["dirty_chapters"] or rec is None:
                    continue
                seq = int(self.data["dirty_seq"].get(cid, 0))
                req = self.api.put_chapter_progress(cid, record_to_in(rec))
            else:
                if not self.data["dirty_review"]:
                    continue
                seq = int(self.data.get("review_seq", 0))
                req = self.api.put_review(_copy(self.review))
            self._inflight = ((kind, cid), seq, req)

    def pump(self):
        """Called once per frame: handle a finished sync request and start the next one."""
        if self._inflight is None:
            return
        job, seq, req = self._inflight
        if not req.done:
            return
        self._inflight = None
        if job[0] == "chapter":
            self._on_chapter_result(job[1], seq, req.result)
        else:
            self._on_review_result(seq, req.result)
        self.write()
        if self.session_expired:
            self._jobs = []
        self._start_next()

    def _title(self, cid):
        ch = self.content.chapter(cid)
        return ch.title if ch is not None else cid

    def _on_chapter_result(self, cid, seq, res):
        if res.ok and res.status == 200 and isinstance(res.data, dict):
            server = res.data
            if int(self.data["dirty_seq"].get(cid, 0)) == seq:
                self.set_record(cid, server)
                self._discard_dirty(cid)
            else:
                chapter = self.content.chapter(cid)
                local = self.record(cid)
                self.set_record(cid, merge_chapter_local(server, record_to_in(local), chapter) if chapter and local else server)
                # a trigger happened while this PUT was in flight: send the merged record next
                self._jobs.append(("chapter", cid))
            self._csrf_retried.discard(("chapter", cid))
            self.sync_failed = False
            return
        self._on_failure(("chapter", cid), res, "Không đồng bộ được chương " + self._title(cid))

    def _on_review_result(self, seq, res):
        if res.ok and res.status == 200 and isinstance(res.data, dict):
            if int(self.data.get("review_seq", 0)) == seq:
                self.data["review"] = res.data
                self.data["dirty_review"] = False
            elif ("review", None) not in self._jobs:
                self._jobs.append(("review", None))  # keep local + dirty; resend the newer state
            self._csrf_retried.discard(("review", None))
            self.sync_failed = False
            return
        self._on_failure(("review", None), res, "Không đồng bộ được dữ liệu ôn tập")

    def _discard_job(self, job):
        if job[0] == "chapter":
            self._discard_dirty(job[1])
        else:
            self.data["dirty_review"] = False

    def _on_failure(self, job, res, message):
        status = int(res.status or 0)
        if status == 404:  # N9: chapter gone on the server
            self._discard_job(job)
            print("[sync] chapter gone", job[1])
        elif status == 403 and res.error_code == "csrf_failed" and job not in self._csrf_retried:
            self._csrf_retried.add(job)  # N9: re-issue the CSRF cookie once, retry at the next trigger
            self._me_req = self.api.me()
            self.sync_failed = True
            print("[sync] csrf_failed, cookie refreshed", job)
        elif status == 401:
            self.session_expired = True
            self.toast(EXPIRED_TOAST)
        elif 400 <= status < 500:  # 422 or any other 4xx: the server will never accept this body
            self._discard_job(job)
            print("[sync] rejected", job, res.error, res.error_code)
            self.toast(message)
        else:  # network / timeout / 5xx / bridge_error / bad_json / offline: keep dirty
            self.sync_failed = True
            print("[sync] failed", job, res.error)

    # ------------------------------------------------------------------ boot merge (4c) and guest import (4d)

    def apply_server_progress(self, data):
        """Boot 4c: GET /api/progress 200 body {chapters, review, totals}."""
        for cid, server in (data.get("chapters") or {}).items():
            if cid in self.data["dirty_chapters"] and self.record(cid) is not None:
                chapter = self.content.chapter(cid)
                if chapter is not None:
                    server = merge_chapter_local(server, record_to_in(self.record(cid)), chapter)
            self.set_record(cid, server)
        if not self.data["dirty_review"] and isinstance(data.get("review"), dict):
            self.data["review"] = data["review"]
        self.write()

    def import_payload(self):
        """POST /api/progress/import-guest body built from this (guest) save's records via record_to_in."""
        chapters = {}
        for cid, local in self.data["chapters"].items():
            rec = local.get("record")
            chapter = self.content.chapter(cid)
            if rec is None and local.get("run") and chapter is not None:
                rec = merge_chapter_local(None, payload_from_run(local["run"], chapter), chapter)
            if rec is not None:
                chapters[cid] = record_to_in(rec)
        return {"chapters": chapters, "review": _copy(self.review)}

    def apply_import_response(self, data, guest):
        """Import 200: records/review from the response, copy unsubmitted guest runs, remove the guest key."""
        self.apply_server_progress(data)
        for cid, local in guest.data["chapters"].items():
            grun = local.get("run")
            mine = self.run(cid)
            if grun and not grun.get("submitted") and (mine is None or mine.get("submitted")):
                self.set_run(cid, _copy(grun))
        self.write()
        self.storage.remove(guest.key)
