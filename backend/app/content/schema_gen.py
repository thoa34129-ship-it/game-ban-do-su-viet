"""Generate the structural JSON Schema (Draft 2020-12) of the /data files from limits.py (§B9.2).

Stdlib only. `data/build_schema.py` writes the result to data/schema/content.schema.json.
Every object has additionalProperties: false and lists ALL of its properties in `required`
(optional values are nullable but must be present). The only exception is the optional
`npc.appearance` (an `npcAppearance` object whose keys are all optional).
"""

from __future__ import annotations

from . import limits

SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"


def _text(key: str) -> dict:
    lo, hi = limits.TEXT[key]
    if key in limits.NULLABLE_TEXT:
        out: dict = {"type": ["string", "null"], "maxLength": hi}
        if lo:
            out["minLength"] = lo
    else:
        out = {"type": "string", "minLength": lo, "maxLength": hi}
    if key == "source.url":
        out["pattern"] = "^" + limits.URL_PREFIX
    return out


def _image_text(key: str) -> dict:
    lo, hi = limits.IMAGE_TEXT[key]
    return {"type": "string", "minLength": lo, "maxLength": hi}


def _list(key: str, items: dict, min_items: int | None = None) -> dict:
    lo, hi = limits.LISTS[key]
    return {"type": "array", "items": items, "minItems": lo if min_items is None else min_items, "maxItems": hi}


def _int_range(key: str) -> dict:
    lo, hi = limits.RANGES[key]
    return {"type": "integer", "minimum": int(lo), "maximum": int(hi)}


def _num_range(key: str) -> dict:
    lo, hi = limits.RANGES[key]
    return {"type": "number", "minimum": lo, "maximum": hi}


def _obj(properties: dict) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }


def _ref(name: str) -> dict:
    return {"$ref": f"#/$defs/{name}"}


def _nullable_ref(name: str) -> dict:
    return {"anyOf": [_ref(name), {"type": "null"}]}


def build_schema() -> dict:
    year_lo, year_hi = limits.RANGES["year"]
    off_lo, off_hi = limits.RANGES["map_offset"]
    mcq_lo, mcq_hi = limits.LISTS["question.options.mcq"]
    ord_lo, ord_hi = limits.LISTS["question.options.order"]
    _, ev_src_hi = limits.LISTS["event.sources"]

    defs: dict = {}
    defs["id"] = {"type": "string", "pattern": limits.ID_PATTERN}
    # Optional portrait description: every key is optional (the game derives missing ones), no extra keys.
    defs["npcAppearance"] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {key: {"enum": list(values)} for key, values in limits.NPC_APPEARANCE.items()},
    }
    npc = _obj({"name": _text("npc.name"), "title": _text("npc.title"), "appearance": _ref("npcAppearance")})
    npc["required"] = ["name", "title"]  # the one optional key of the content files (backward compatible)
    defs["sourceRef"] = _obj({"source_id": _ref("id"), "locator": _text("source_ref.locator")})
    defs["source"] = _obj(
        {
            "id": _ref("id"),
            "kind": {"enum": ["primary", "scholarly", "textbook", "web"]},
            "title": _text("source.title"),
            "author": _text("source.author"),
            "publisher": _text("source.publisher"),
            "year": {"type": ["integer", "null"], "minimum": int(year_lo), "maximum": int(year_hi)},
            "url": _text("source.url"),
            "note": _text("source.note"),
        }
    )
    defs["character"] = _obj(
        {
            "id": _ref("id"),
            "name": _text("character.name"),
            "alt_names": _list("character.alt_names", _text("character.alt_name")),
            "title": _text("character.title"),
            "lifespan": _text("character.lifespan"),
            "bio": _text("character.bio"),
        }
    )
    defs["location"] = _obj(
        {
            "id": _ref("id"),
            "order": {"type": "integer"},
            "name": _text("location.name"),
            "lon": _num_range("lon"),
            "lat": _num_range("lat"),
            "map_offset": {
                "type": "array",
                "items": {"type": "integer", "minimum": int(off_lo), "maximum": int(off_hi)},
                "minItems": 2,
                "maxItems": 2,
            },
            "description": _text("location.description"),
            "unlock_requires": _list("location.unlock_requires", _ref("id")),
            "npc": npc,
            "dialogue": _list(
                "location.dialogue",
                _obj({"speaker": _text("dialogue.speaker"), "text": _text("dialogue.text")}),
            ),
            "documents": _list(
                "location.documents",
                _obj(
                    {
                        "title": _text("document.title"),
                        "body": _text("document.body"),
                        "source_refs": _list("document.source_refs", _ref("sourceRef")),
                    }
                ),
            ),
            "fragment": _obj(
                {
                    "id": _ref("id"),
                    "name": _text("fragment.name"),
                    "description": _text("fragment.description"),
                }
            ),
        }
    )
    defs["event"] = _obj(
        {
            "id": _ref("id"),
            "revealed_by_location_id": _ref("id"),
            "location_id": _nullable_ref("id"),
            "year": _int_range("year"),
            "sort_key": {"type": "integer"},
            "date_label": _text("event.date_label"),
            "title": _text("event.title"),
            "summary": _text("event.summary"),
            "character_ids": _list("event.character_ids", _ref("id")),
            "in_timeline": {"type": "boolean"},
            "sources": {
                "type": "array",
                "items": _ref("sourceRef"),
                "minItems": limits.FILE_EVENT_MIN_SOURCES,
                "maxItems": ev_src_hi,
            },
            "source_note": _text("event.source_note"),
            "verified": {"type": "boolean"},
        }
    )
    question = _obj(
        {
            "id": _ref("id"),
            "location_id": _nullable_ref("id"),
            "event_id": _nullable_ref("id"),
            "type": {"enum": ["mcq", "order"]},
            "prompt": _text("question.prompt"),
            "options": {
                "type": "array",
                "items": _text("question.option"),
                "minItems": min(mcq_lo, ord_lo),
                "maxItems": max(mcq_hi, ord_hi),
            },
            "answer": {"type": ["integer", "array"], "items": {"type": "integer"}},
            "hint": _text("question.hint"),
            "explanation": _text("question.explanation"),
            "difficulty": _int_range("difficulty"),
            "position": _int_range("position"),
        }
    )
    question["allOf"] = [
        {
            "if": {"properties": {"type": {"const": "mcq"}}, "required": ["type"]},
            "then": {
                "properties": {
                    "answer": {"type": "integer"},
                    "options": {"minItems": mcq_lo, "maxItems": mcq_hi},
                }
            },
        },
        {
            "if": {"properties": {"type": {"const": "order"}}, "required": ["type"]},
            "then": {
                "properties": {
                    "answer": {"type": "array", "items": {"type": "integer"}},
                    "options": {"minItems": ord_lo, "maxItems": ord_hi},
                }
            },
        },
    ]
    defs["question"] = question
    defs["chapter"] = _obj(
        {
            "id": _ref("id"),
            "order": _int_range("chapter.order"),
            "title": _text("chapter.title"),
            "subtitle": _text("chapter.subtitle"),
            "period_label": _text("chapter.period_label"),
            "start_year": _int_range("year"),
            "end_year": _int_range("year"),
            "intro": _text("chapter.intro"),
            "locations": {"type": "array", "items": _ref("location")},
            "events": {"type": "array", "items": _ref("event")},
            "questions": {"type": "array", "items": _ref("question")},
        }
    )
    version = {"const": 1}
    defs["chapterFile"] = _obj({"schema_version": version, "chapter": _ref("chapter")})
    defs["sourcesFile"] = _obj(
        {"schema_version": version, "sources": {"type": "array", "items": _ref("source")}}
    )
    defs["charactersFile"] = _obj(
        {"schema_version": version, "characters": {"type": "array", "items": _ref("character")}}
    )
    defs["importFile"] = _obj(
        {
            "schema_version": version,
            "chapter": _ref("chapter"),
            "sources": {"type": "array", "items": _ref("source")},
            "characters": {"type": "array", "items": _ref("character")},
        }
    )
    _, docs_hi = limits.LISTS["location.documents"]
    defs["imageSubject"] = _obj(
        {
            "kind": {"enum": list(limits.IMAGE_ROLES)},
            "id": _ref("id"),
            "role": {"enum": sorted(limits.IMAGE_ROLE_DIR)},
            "doc_index": {"type": ["integer", "null"], "minimum": 0, "maximum": docs_hi - 1},
        }
    )
    defs["image"] = _obj(
        {
            "id": _ref("id"),
            "file": {"type": "string", "pattern": limits.IMAGE_FILE_PATTERN},
            "commons_title": {**_image_text("image.commons_title"), "pattern": "^File:"},
            "commons_page_url": {**_image_text("image.url"), "pattern": r"^https://commons\.wikimedia\.org/wiki/File:"},
            "original_url": {**_image_text("image.url"), "pattern": r"^https://upload\.wikimedia\.org/"},
            "title": _image_text("image.title"),
            "author": _image_text("image.author"),
            "license": {"enum": list(limits.IMAGE_LICENSES)},
            "license_url": {
                "type": ["string", "null"],
                "maxLength": limits.IMAGE_TEXT["image.url"][1],
                "pattern": "^" + limits.URL_PREFIX,
            },
            "modifications": _image_text("image.modifications"),
            "crop": {
                "anyOf": [
                    {"type": "null"},
                    {
                        "type": "array",
                        "items": {"type": "number", "minimum": 0, "maximum": 1},
                        "minItems": 4,
                        "maxItems": 4,
                    },
                ]
            },
            "subjects": {
                "type": "array",
                "items": _ref("imageSubject"),
                "minItems": 1,
                "maxItems": limits.IMAGE_SUBJECTS_MAX,
            },
        }
    )
    https_url = {**_image_text("image.url"), "pattern": "^" + limits.URL_PREFIX}
    defs["imageUnclear"] = _obj(
        {
            "id": _ref("id"),
            "file": {"type": "string", "pattern": limits.IMAGE_FILE_PATTERN},
            "source_page_url": https_url,
            "original_url": dict(https_url),
            "site_name": _image_text("image.site_name"),
            "title": _image_text("image.title"),
            "author": _image_text("image.author"),
            "license": {"const": limits.IMAGE_UNKNOWN_LICENSE},
            "license_status": {"const": limits.IMAGE_LICENSE_STATUS_UNCLEAR},
            "license_url": {"type": "null"},
            "note": {"const": limits.IMAGE_UNCLEAR_NOTE},
            "retrieved": {"type": "string", "pattern": limits.IMAGE_RETRIEVED_PATTERN},
            "modifications": _image_text("image.modifications"),
            "crop": defs["image"]["properties"]["crop"],
            "subjects": defs["image"]["properties"]["subjects"],
        }
    )
    defs["imagesFile"] = _obj(
        {
            "schema_version": version,
            "images": {
                "type": "array",
                "items": {
                    "if": {
                        "properties": {"license": {"const": limits.IMAGE_UNKNOWN_LICENSE}},
                        "required": ["license"],
                    },
                    "then": _ref("imageUnclear"),
                    "else": _ref("image"),
                },
            },
        }
    )
    return {
        "$schema": SCHEMA_DIALECT,
        "title": "Bản đồ Sử Việt – content files",
        "description": "Generated by data/build_schema.py from backend/app/content/limits.py. Do not edit by hand.",
        "$defs": defs,
    }
