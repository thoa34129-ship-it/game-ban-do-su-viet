"""Content dataclasses (shapes of §B6.0). Pure module: no pygame."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceRef:
    source_id: str
    locator: str


@dataclass(frozen=True)
class Source:
    id: str
    kind: str
    title: str
    author: str
    publisher: object
    year: object
    url: object
    note: object


@dataclass(frozen=True)
class Character:
    id: str
    name: str
    alt_names: tuple
    title: str
    lifespan: object
    bio: str


@dataclass(frozen=True)
class Npc:
    name: str
    title: str
    appearance: tuple = ()  # optional portrait description: sorted (key, value) pairs (ui/npc_portrait.py)


@dataclass(frozen=True)
class DialogueLine:
    speaker: str
    text: str


@dataclass(frozen=True)
class Document:
    title: str
    body: str
    source_refs: tuple


@dataclass(frozen=True)
class Fragment:
    id: str
    name: str
    description: str


@dataclass(frozen=True)
class Location:
    id: str
    chapter_id: str
    order: int
    name: str
    lon: float
    lat: float
    map_offset: tuple
    description: str
    unlock_requires: tuple
    reveals_event_ids: tuple
    question_ids: tuple
    npc: Npc
    dialogue: tuple
    documents: tuple
    fragment: Fragment


@dataclass(frozen=True)
class Event:
    id: str
    chapter_id: str
    revealed_by_location_id: str
    location_id: object
    year: int
    sort_key: int
    date_label: str
    title: str
    summary: str
    character_ids: tuple
    in_timeline: bool
    sources: tuple
    source_note: str
    verified: bool


@dataclass(frozen=True)
class Question:
    id: str
    chapter_id: str
    location_id: object
    event_id: object
    type: str
    prompt: str
    options: tuple
    answer: object  # int (mcq) or tuple of ints (order)
    hint: str
    explanation: str
    difficulty: int

    @property
    def scored(self):
        return self.location_id is not None


@dataclass
class Chapter:
    id: str
    order: int
    title: str
    subtitle: str
    period_label: str
    start_year: int
    end_year: int
    location_count: int
    event_count: int
    question_count: int
    max_score: int
    intro: str
    locations: list
    events: list
    questions: list
    timeline_event_ids: list
    location_by_id: dict = field(default_factory=dict)
    event_by_id: dict = field(default_factory=dict)
    question_by_id: dict = field(default_factory=dict)

    def __post_init__(self):
        self.location_by_id = {loc.id: loc for loc in self.locations}
        self.event_by_id = {ev.id: ev for ev in self.events}
        self.question_by_id = {q.id: q for q in self.questions}

    @property
    def location_ids(self):
        return [loc.id for loc in self.locations]

    @property
    def fragment_ids(self):
        return [loc.fragment.id for loc in self.locations]

    @property
    def question_ids(self):
        return {q.id for q in self.questions}

    @property
    def scored_question_ids(self):
        return [q.id for q in self.questions if q.scored]

    @property
    def scored_questions(self):
        return self.question_count

    @property
    def timeline_events(self):
        return [self.event_by_id[e] for e in self.timeline_event_ids if e in self.event_by_id]

    def sort_keys(self):
        return {ev.id: ev.sort_key for ev in self.events}


@dataclass
class Content:
    schema_version: int
    content_version: str
    chapters: list
    characters: dict
    sources: dict
    chapter_by_id: dict = field(default_factory=dict)
    question_by_id: dict = field(default_factory=dict)

    def __post_init__(self):
        self.chapters = sorted(self.chapters, key=lambda c: c.order)
        self.chapter_by_id = {c.id: c for c in self.chapters}
        self.question_by_id = {q.id: q for c in self.chapters for q in c.questions}

    def chapter(self, chapter_id):
        return self.chapter_by_id.get(chapter_id)
