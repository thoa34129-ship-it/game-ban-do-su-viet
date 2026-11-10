"""Single source of every content length, list size and numeric range (plan.md §3 M1).

Stdlib only. Consumed by schema_gen.py (JSON Schema), validation.py (E-LIMITS / E-RANGE),
the Pydantic admin schemas and the model column-length test.
"""

ID_PATTERN = r"^[a-z0-9_]{3,64}$"

# (min_length, max_length) for every content string.
TEXT: dict[str, tuple[int, int]] = {
    "chapter.title": (1, 150),
    "chapter.subtitle": (0, 200),
    "chapter.period_label": (1, 50),
    "chapter.intro": (1, 2000),
    "location.name": (1, 100),
    "location.description": (1, 1000),
    "npc.name": (1, 100),
    "npc.title": (1, 150),
    "dialogue.speaker": (1, 100),
    "dialogue.text": (1, 400),
    "document.title": (1, 150),
    "document.body": (1, 2000),
    "fragment.name": (1, 100),
    "fragment.description": (1, 400),
    "event.date_label": (1, 60),
    "event.title": (1, 150),
    "event.summary": (1, 1200),
    "event.source_note": (0, 600),
    "source_ref.locator": (1, 200),
    "source.title": (1, 300),
    "source.author": (1, 200),
    "source.publisher": (0, 200),  # nullable
    "source.url": (0, 500),  # nullable, must start with "https://"
    "source.note": (0, 1000),  # nullable
    "character.name": (1, 100),
    "character.title": (1, 150),
    "character.lifespan": (0, 50),  # nullable
    "character.bio": (1, 1200),
    "character.alt_name": (1, 100),
    "question.prompt": (1, 400),
    "question.option": (1, 200),
    "question.hint": (1, 600),
    "question.explanation": (1, 600),
}

# Text keys whose value may be null (the key must still be present).
NULLABLE_TEXT: frozenset[str] = frozenset(
    {"source.publisher", "source.url", "source.note", "character.lifespan"}
)

URL_PREFIX = "https://"

# (min_items, max_items) for every content list.
LISTS: dict[str, tuple[int, int]] = {
    "character.alt_names": (0, 10),
    "location.dialogue": (1, 12),
    "location.documents": (1, 2),
    "document.source_refs": (1, 5),
    "event.sources": (0, 10),  # admin API; the file schema uses minItems 2
    "event.character_ids": (0, 10),
    "location.unlock_requires": (0, 7),
    "question.options.mcq": (4, 4),
    "question.options.order": (3, 5),
}

# Minimum number of sources per event in the /data files (schema minItems).
FILE_EVENT_MIN_SOURCES = 2

# (min, max) events per chapter, E-COUNTS (semantic rule; the JSON Schema has no chapter-level counts).
CHAPTER_EVENTS: tuple[int, int] = (6, 12)

# Inclusive (min, max) numeric ranges. start_year <= end_year is checked separately.
RANGES: dict[str, tuple[float, float]] = {
    "year": (-3000, 2100),
    "lon": (102.0, 117.5),
    "lat": (6.5, 23.5),
    "map_offset": (-60, 60),
    "difficulty": (1, 3),
    "position": (0, 20),
    "chapter.order": (1, 99),
}

# ---------------------------------------------------------------- NPC portraits (location.npc.appearance)
# Optional description of the procedurally drawn NPC portrait (game/ui/npc_portrait.py keeps the same values,
# checked by game/tests/test_npc_portrait.py). Every key is optional; the game derives a missing key from the
# npc name and title. Values are ASCII slugs, documented in docs/DATA_SCHEMA.md (npcAppearance).
NPC_APPEARANCE: dict[str, tuple[str, ...]] = {
    "age": ("young", "adult", "old"),
    "gender": ("male", "female"),
    "headwear": ("none", "khan_dong", "khan_van", "khan_quan", "non_la", "non_chop", "bui_toc"),
    "hair": ("den", "muoi_tieu", "bac"),
    "beard": ("none", "ria", "chom", "dai"),
    "outfit": ("ao_nau", "ao_ngan", "ao_dai", "ao_giap", "ao_tu_than"),
    "outfit_color": ("nau", "cham", "den", "xanh_reu", "do_tram", "vang_dat", "trang_nga"),
    "accessory": (
        "none", "gay", "giao", "kiem", "cung", "co", "luoi", "mai_cheo", "riu", "bo_cui", "bo_lua", "gio",
        "am_tra", "sach", "but_long", "tu_va",
    ),
}

# ---------------------------------------------------------------- images (data/images.json)
# Kept apart from TEXT on purpose: TEXT must match the DB columns exactly, and images never reach the DB.

IMAGE_TEXT: dict[str, tuple[int, int]] = {
    "image.title": (1, 200),
    "image.author": (1, 300),
    "image.modifications": (1, 400),
    "image.commons_title": (6, 255),
    "image.url": (1, 500),
    "image.site_name": (1, 200),
    "image.note": (1, 200),
}

# Images whose license is unclear (license "unknown", license_status "unclear"): a second entry shape
# in images.json, accepted with the warning W-UNLICENSED-IMAGE and removable in one command
# (game/tools/remove_unclear_images.py). IMAGE_LICENSES below stays free-only.
IMAGE_UNKNOWN_LICENSE = "unknown"
IMAGE_LICENSE_STATUS_UNCLEAR = "unclear"
IMAGE_UNCLEAR_NOTE = "Chưa rõ giấy phép – sử dụng cho mục đích học tập phi thương mại"
IMAGE_UNCLEAR_BUDGET_BYTES = 1 * 1024 * 1024
IMAGE_RETRIEVED_PATTERN = r"^\d{4}-\d{2}-\d{2}$"

# Only free licenses: public domain, CC0, CC BY and CC BY-SA.
IMAGE_LICENSES: tuple[str, ...] = (
    "Public domain",
    "CC0",
    "CC BY 2.0",
    "CC BY 2.5",
    "CC BY 3.0",
    "CC BY 4.0",
    "CC BY-SA 2.0",
    "CC BY-SA 2.5",
    "CC BY-SA 3.0",
    "CC BY-SA 4.0",
)
IMAGE_CC_LICENSE_URL_PREFIX = "https://creativecommons.org/licenses/"

# Which roles a subject kind may use, and the directory (under game/assets/img/) of each role.
IMAGE_ROLES: dict[str, tuple[str, ...]] = {
    "character": ("portrait",),
    "location": ("document", "background"),
    "event": ("thumbnail",),
}
IMAGE_ROLE_DIR: dict[str, str] = {
    "portrait": "portraits",
    "document": "documents",
    "thumbnail": "documents",
    "background": "backgrounds",
}
IMAGE_FILE_PATTERN = r"^(portraits|documents|backgrounds)/[a-z0-9_]{3,64}\.(jpg|png)$"

# Maximum pixel size (w, h) and byte size per directory, and the total budget of all images.
IMAGE_MAX_PX: dict[str, tuple[int, int]] = {
    "portraits": (256, 256),
    "documents": (640, 640),
    "backgrounds": (1280, 720),
}
IMAGE_MAX_BYTES: dict[str, int] = {
    "portraits": 40_000,
    "documents": 160_000,
    "backgrounds": 320_000,
}
IMAGE_BUDGET_BYTES = 3 * 1024 * 1024
IMAGE_BUDGET_WARN_BYTES = 2 * 1024 * 1024
IMAGE_SUBJECTS_MAX = 6
