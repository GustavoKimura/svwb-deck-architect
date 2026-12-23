import asyncio
import html
import json
import re
from typing import Any

import httpx

from app.config import CONFIG
from app.database import get_conn, get_setting, utc_now
from app.rules import (
    KNOWN_SET_NAMES,
    compute_rotation_set_ids,
    extract_keywords,
)

OFFICIAL_BASE = "https://shadowverse-wb.com"
OFFICIAL_CARDLIST_URL = f"{OFFICIAL_BASE}/web/CardList/cardList"
OFFICIAL_IMAGE_TEMPLATE = (
    f"{OFFICIAL_BASE}/uploads/card_image/{{img_lang}}/card/{{img_hash}}.png"
)
OFFICIAL_BANNER_TEMPLATE = (
    f"{OFFICIAL_BASE}/uploads/card_image/{{img_lang}}/list/{{img_hash}}.png"
)

API_LANG_MAP = {
    "en": "en",
    "eng": "en",
    "ja": "ja",
    "jpn": "ja",
    "ko": "ko",
    "kor": "ko",
    "zh-tw": "zh-tw",
    "cht": "zh-tw",
    "zh-cn": "zh-cn",
    "chs": "zh-cn",
}

IMAGE_LANG_MAP = {
    "en": "eng",
    "eng": "eng",
    "ja": "jpn",
    "jpn": "jpn",
    "ko": "kor",
    "kor": "kor",
    "zh-tw": "cht",
    "cht": "cht",
    "zh-cn": "chs",
    "chs": "chs",
}

CLASS_CODE_MAP = {
    0: "Neutral",
    1: "Forestcraft",
    2: "Swordcraft",
    3: "Runecraft",
    4: "Dragoncraft",
    5: "Abysscraft",
    6: "Havencraft",
    7: "Portalcraft",
    "0": "Neutral",
    "1": "Forestcraft",
    "2": "Swordcraft",
    "3": "Runecraft",
    "4": "Dragoncraft",
    "5": "Abysscraft",
    "6": "Havencraft",
    "7": "Portalcraft",
    "neutral": "Neutral",
    "forest": "Forestcraft",
    "forestcraft": "Forestcraft",
    "elf": "Forestcraft",
    "sword": "Swordcraft",
    "swordcraft": "Swordcraft",
    "royal": "Swordcraft",
    "rune": "Runecraft",
    "runecraft": "Runecraft",
    "witch": "Runecraft",
    "dragon": "Dragoncraft",
    "dragoncraft": "Dragoncraft",
    "abyss": "Abysscraft",
    "abysscraft": "Abysscraft",
    "nightmare": "Abysscraft",
    "shadow": "Abysscraft",
    "blood": "Abysscraft",
    "haven": "Havencraft",
    "havencraft": "Havencraft",
    "bishop": "Havencraft",
    "portal": "Portalcraft",
    "portalcraft": "Portalcraft",
    "nemesis": "Portalcraft",
}

RARITY_CODE_MAP = {
    1: "Bronze",
    2: "Silver",
    3: "Gold",
    4: "Legendary",
    "1": "Bronze",
    "2": "Silver",
    "3": "Gold",
    "4": "Legendary",
    "bronze": "Bronze",
    "silver": "Silver",
    "gold": "Gold",
    "legend": "Legendary",
    "legendary": "Legendary",
}

TYPE_CODE_MAP = {
    1: "Follower",
    2: "Amulet",
    3: "Amulet",
    4: "Spell",
    5: "Crest",
    6: "Faith",
    "1": "Follower",
    "2": "Amulet",
    "3": "Amulet",
    "4": "Spell",
    "5": "Crest",
    "6": "Faith",
    "follower": "Follower",
    "amulet": "Amulet",
    "spell": "Spell",
    "crest": "Crest",
    "faith": "Faith",
}


def resolve_langs(raw_lang: str) -> tuple[str, str]:
    key = (raw_lang or "en").strip().lower()
    api_lang = API_LANG_MAP.get(key, "en")
    img_lang = IMAGE_LANG_MAP.get(api_lang, "eng")
    return api_lang, img_lang


def strip_html(raw: Any) -> str:
    if raw is None:
        return ""
    text = str(raw)
    text = re.sub(r"<(?:br|hr)\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</?(?:p|div|li)[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _decode_from_id(card_id: str) -> dict[str, Any]:
    info: dict[str, Any] = {}
    if len(card_id) >= 6 and card_id.isdigit() and card_id.startswith("1"):
        set_num = int(card_id[1:3])
        info["card_set_id"] = 10000 + set_num
        info["class_code"] = int(card_id[3])
        info["rarity_code"] = int(card_id[4])
        info["type_digit"] = int(card_id[5])
    return info


def _pick(obj: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in obj and obj[key] is not None and obj[key] != "":
            return obj[key]
    return default


def _parse_class(raw_val: Any, fallback_code: Any = None) -> str:
    for candidate in (raw_val, fallback_code):
        if candidate is None:
            continue
        if isinstance(candidate, int) and candidate in CLASS_CODE_MAP:
            return CLASS_CODE_MAP[candidate]
        key = str(candidate).strip().lower()
        if key in CLASS_CODE_MAP:
            return CLASS_CODE_MAP[key]
    return "Neutral"


def _parse_rarity(raw_val: Any, fallback_code: Any = None) -> str:
    for candidate in (raw_val, fallback_code):
        if candidate is None:
            continue
        if isinstance(candidate, int) and candidate in RARITY_CODE_MAP:
            return RARITY_CODE_MAP[candidate]
        key = str(candidate).strip().lower()
        if key in RARITY_CODE_MAP:
            return RARITY_CODE_MAP[key]
    return "Bronze"


def _parse_type(
    raw_val: Any, atk: int | None, life: int | None, fallback_digit: int | None = None
) -> str:
    if raw_val is not None and raw_val != "":
        if isinstance(raw_val, int) and raw_val in TYPE_CODE_MAP:
            return TYPE_CODE_MAP[raw_val]
        key = str(raw_val).strip().lower()
        if key in TYPE_CODE_MAP:
            return TYPE_CODE_MAP[key]
    if atk is not None and life is not None and (atk > 0 or life > 0):
        return "Follower"
    if fallback_digit == 1:
        return "Follower"
    if fallback_digit == 2:
        return "Amulet"
    if fallback_digit == 3:
        return "Spell"
    return "Spell"


def _parse_traits(raw_val: Any, tribe_names: dict[str, str]) -> list[str]:
    if not raw_val:
        return []
    result: list[str] = []
    if isinstance(raw_val, list):
        for x in raw_val:
            key = str(x).strip()
            if not key or key in ("-", "0"):
                continue
            mapped = tribe_names.get(key, "").strip()
            if mapped and mapped != "-":
                result.append(mapped)
            elif not key.isdigit():
                result.append(key)
        return list(dict.fromkeys(result))
    parts = re.split(r"[,/•|]+", str(raw_val))
    for p in parts:
        token = p.strip()
        if token and token not in ("-", "0"):
            result.append(tribe_names.get(token, token))
    return list(dict.fromkeys(r for r in result if r and r != "-"))


def _build_image_url(img_hash: str, img_lang: str) -> str:
    if not img_hash:
        return ""
    if img_hash.startswith("http://") or img_hash.startswith("https://"):
        return img_hash
    return OFFICIAL_IMAGE_TEMPLATE.format(img_lang=img_lang, img_hash=img_hash)


def _build_banner_url(banner_hash: str, img_lang: str) -> str:
    if not banner_hash:
        return ""
    if banner_hash.startswith("http://") or banner_hash.startswith("https://"):
        return banner_hash
    return OFFICIAL_BANNER_TEMPLATE.format(img_lang=img_lang, img_hash=banner_hash)


def _extract_evo_dict(record: dict[str, Any]) -> dict[str, Any]:
    evo_raw = record.get("evo")
    if isinstance(evo_raw, dict):
        return evo_raw
    if isinstance(evo_raw, list) and evo_raw and isinstance(evo_raw[0], dict):
        return evo_raw[0]
    return {}


def _normalize_record(
    record: dict[str, Any],
    set_names: dict[int, str],
    tribe_names: dict[str, str],
    cards_meta: dict[str, dict[str, list[str]]],
    specific_info: dict[str, dict[str, Any]],
    all_specific_ids: set[str],
    img_lang: str,
) -> dict[str, Any] | None:
    common = record.get("common") if isinstance(record.get("common"), dict) else record
    evo = _extract_evo_dict(record)

    card_id_raw = _pick(common, "card_id", "id", "base_card_id")
    if card_id_raw is None:
        card_id_raw = _pick(record, "card_id", "id")
    if card_id_raw is None:
        return None
    card_id = str(card_id_raw).strip()
    decoded = _decode_from_id(card_id)
    spec = specific_info.get(card_id, {})

    name = strip_html(_pick(common, "name", "card_name", default="")).strip()
    if not name:
        return None

    card_set_raw = _pick(
        common,
        "card_set_id",
        "pack_id",
        "set_id",
        default=decoded.get("card_set_id", 10000),
    )
    try:
        card_set_id = int(card_set_raw)
    except (TypeError, ValueError):
        card_set_id = int(decoded.get("card_set_id", 10000))

    if card_set_id < 10000:
        card_set_id = 10000 + card_set_id

    card_set_name = str(
        _pick(
            common,
            "card_set_name",
            "set_name",
            "pack_name",
            default=set_names.get(
                card_set_id,
                KNOWN_SET_NAMES.get(card_set_id, f"Set {card_set_id - 10000}"),
            ),
        )
    ).strip()

    atk_raw = _pick(common, "atk", "attack", "power")
    life_raw = _pick(common, "life", "defense", "hp")
    atk = (
        int(atk_raw)
        if atk_raw is not None and str(atk_raw).lstrip("-").isdigit()
        else None
    )
    life = (
        int(life_raw)
        if life_raw is not None and str(life_raw).lstrip("-").isdigit()
        else None
    )

    cost_raw = _pick(common, "cost", "pp", default=spec.get("cost", 0))
    try:
        cost = int(cost_raw)
    except (TypeError, ValueError):
        cost = 0

    card_class = _parse_class(
        _pick(common, "card_class", "class", "clan", "craft"), decoded.get("class_code")
    )
    rarity = _parse_rarity(
        _pick(common, "rarity", "rarity_id"), decoded.get("rarity_code")
    )
    card_type = _parse_type(
        _pick(common, "card_type", "type", "kind", "char_type"),
        atk,
        life,
        decoded.get("type_digit"),
    )

    if card_id in all_specific_ids:
        spec_type = spec.get("specific_effect_type")
        if spec_type == 1:
            card_type = "Crest"
        elif spec_type == 4:
            card_type = "Faith"

    if card_type != "Follower":
        atk = None
        life = None

    skill_text = strip_html(
        _pick(
            common, "skill_text", "skill_disc", "org_skill_disc", "description", "text"
        )
        or spec.get("skill_text", "")
    )
    evo_skill_text = strip_html(
        _pick(evo, "skill_text", "skill_disc", "org_skill_disc", "description", "text")
        or _pick(
            common, "evo_skill_text", "evo_skill_disc", "org_evo_skill_disc", default=""
        )
    )
    if evo_skill_text.strip() == skill_text.strip():
        evo_skill_text = ""

    flavor_text = strip_html(
        _pick(common, "flavour_text", "flavor_text", "description_sub", default="")
    )
    traits = _parse_traits(
        _pick(common, "traits", "tribe_name", "tribes", "trait"), tribe_names
    )
    keywords = extract_keywords(f"{skill_text}\n{evo_skill_text}")

    image_hash = str(
        _pick(
            common,
            "card_image_hash",
            "image_hash",
            "card_resource_hash",
            "image_url",
            default="",
        )
    ).strip()
    evo_image_hash = str(
        _pick(evo, "card_image_hash", "image_hash", "card_resource_hash", "image_url")
        or _pick(
            common,
            "evo_card_image_hash",
            "evo_image_hash",
            "evo_card_resource_hash",
            "evo_image_url",
            default="",
        )
    ).strip()
    banner_hash = str(
        _pick(
            common,
            "card_banner_image_hash",
            "banner_hash",
            "banner_image_hash",
            default="",
        )
    ).strip()

    token_flag = common.get("is_token")
    if isinstance(token_flag, bool):
        is_token = token_flag
    elif str(token_flag).lower() in ("1", "true"):
        is_token = True
    elif (
        card_set_id >= 90000
        or card_id in all_specific_ids
        or card_type in ("Crest", "Faith")
    ):
        is_token = True
    elif card_set_name.lower() == "token":
        is_token = True
    else:
        is_token = False

    if card_id in all_specific_ids or card_type in ("Crest", "Faith"):
        is_token = True

    rot_flag = common.get("is_include_rotation")
    is_include_rotation: bool | None = rot_flag if isinstance(rot_flag, bool) else None
    if is_token:
        is_include_rotation = False

    meta_entry = cards_meta.get(card_id, {})
    merged_related: list[str] = []
    for candidate in (
        meta_entry.get("related", []),
        meta_entry.get("specific", []),
        _pick(record, "related_card_ids", "related_ids", "token_ids", default=[]),
        _pick(common, "related_card_ids", "related_ids", "token_ids", default=[]),
    ):
        if isinstance(candidate, list):
            for x in candidate:
                rid = str(x).strip()
                if rid and rid != card_id and rid not in merged_related:
                    merged_related.append(rid)

    return {
        "card_id": card_id,
        "name": name,
        "card_class": card_class,
        "card_set_id": card_set_id,
        "card_set_name": card_set_name,
        "card_type": card_type,
        "rarity": rarity,
        "cost": cost,
        "atk": atk,
        "life": life,
        "traits": traits,
        "keywords": keywords,
        "skill_text": skill_text,
        "evo_skill_text": evo_skill_text,
        "flavor_text": flavor_text,
        "image_hash": image_hash,
        "evo_image_hash": evo_image_hash,
        "image_url": _build_image_url(image_hash, img_lang),
        "evo_image_url": _build_image_url(evo_image_hash, img_lang),
        "banner_hash": banner_hash,
        "banner_url": _build_banner_url(banner_hash, img_lang),
        "is_token": is_token,
        "is_include_rotation": is_include_rotation,
        "related_ids": merged_related,
    }


def _synthesize_missing_specific_effects(
    normalized_by_id: dict[str, dict[str, Any]],
    cards_meta: dict[str, dict[str, list[str]]],
    specific_info: dict[str, dict[str, Any]],
    set_names: dict[int, str],
) -> None:
    parent_by_spec_id: dict[str, str] = {}
    for parent_id, meta in cards_meta.items():
        for sid in meta.get("specific", []):
            if sid not in parent_by_spec_id and parent_id in normalized_by_id:
                parent_by_spec_id[sid] = parent_id

    for spec_id, spec in specific_info.items():
        if spec_id in normalized_by_id:
            continue

        parent_id = parent_by_spec_id.get(spec_id)
        if not parent_id and len(spec_id) >= 2 and spec_id.isdigit():
            candidate_parent = spec_id[:-1] + "0"
            if candidate_parent in normalized_by_id:
                parent_id = candidate_parent

        parent = normalized_by_id.get(parent_id) if parent_id else None
        decoded = _decode_from_id(spec_id)
        skill_text = strip_html(spec.get("skill_text", ""))
        spec_type = spec.get("specific_effect_type")
        base_name = parent["name"] if parent else f"Effect {spec_id}"

        if spec_type == 1:
            card_type = "Crest"
            name = f"Crest: {base_name}"
        elif spec_type == 4:
            card_type = "Faith"
            name = f"Faith: {base_name}"
        else:
            low_skill = skill_text.lower()
            card_type = (
                "Amulet"
                if ("countdown" in low_skill or "engage" in low_skill)
                else "Spell"
            )
            name = f"{base_name} ({card_type})"

        card_set_id = (
            parent["card_set_id"] if parent else int(decoded.get("card_set_id", 90000))
        )
        card_set_name = (
            parent["card_set_name"]
            if parent
            else set_names.get(card_set_id, KNOWN_SET_NAMES.get(card_set_id, "Token"))
        )
        card_class = (
            parent["card_class"] if parent else _parse_class(decoded.get("class_code"))
        )
        rarity = (
            parent["rarity"] if parent else _parse_rarity(decoded.get("rarity_code"))
        )

        try:
            cost = int(spec.get("cost", 0) or 0)
        except (TypeError, ValueError):
            cost = 0

        meta_entry = cards_meta.get(spec_id, {})
        related_ids = [
            rid
            for rid in dict.fromkeys(
                [*meta_entry.get("related", []), *meta_entry.get("specific", [])]
            )
            if rid != spec_id
        ]

        normalized_by_id[spec_id] = {
            "card_id": spec_id,
            "name": name,
            "card_class": card_class,
            "card_set_id": card_set_id,
            "card_set_name": card_set_name,
            "card_type": card_type,
            "rarity": rarity,
            "cost": cost,
            "atk": None,
            "life": None,
            "traits": [],
            "keywords": extract_keywords(skill_text),
            "skill_text": skill_text,
            "evo_skill_text": "",
            "flavor_text": "",
            "image_hash": parent["image_hash"] if parent else "",
            "evo_image_hash": "",
            "image_url": parent["image_url"] if parent else "",
            "evo_image_url": "",
            "banner_hash": parent["banner_hash"] if parent else "",
            "banner_url": parent["banner_url"] if parent else "",
            "is_token": True,
            "is_include_rotation": False,
            "related_ids": related_ids,
        }


def _extract_page_payload(
    payload: Any,
) -> tuple[
    list[dict[str, Any]],
    int,
    dict[int, str],
    dict[str, str],
    dict[str, dict[str, list[str]]],
    dict[str, dict[str, Any]],
    int,
]:
    records: list[dict[str, Any]] = []
    total_count = 0
    set_names: dict[int, str] = {}
    tribe_names: dict[str, str] = {}
    cards_meta: dict[str, dict[str, list[str]]] = {}
    specific_info: dict[str, dict[str, Any]] = {}

    if isinstance(payload, list):
        items = [r for r in payload if isinstance(r, dict)]
        return (
            items,
            len(items),
            set_names,
            tribe_names,
            cards_meta,
            specific_info,
            len(items),
        )

    if not isinstance(payload, dict):
        return (
            records,
            total_count,
            set_names,
            tribe_names,
            cards_meta,
            specific_info,
            0,
        )

    root = payload.get("data") if isinstance(payload.get("data"), dict) else payload

    if isinstance(root.get("count"), int):
        total_count = root["count"]
    elif isinstance(payload.get("count"), int):
        total_count = payload["count"]

    raw_set_names = root.get("card_set_names")
    if isinstance(raw_set_names, dict):
        for k, v in raw_set_names.items():
            try:
                sid = int(k)
                if sid < 10000:
                    sid += 10000
                if str(v).strip():
                    set_names[sid] = str(v).strip()
            except (TypeError, ValueError):
                continue

    raw_sets = (
        root.get("card_sets") or root.get("card_set_list") or payload.get("card_sets")
    )
    if isinstance(raw_sets, list):
        for s in raw_sets:
            if isinstance(s, dict) and s.get("card_set_id") is not None:
                try:
                    sid = int(s["card_set_id"])
                    if sid < 10000:
                        sid += 10000
                    sname = str(s.get("name") or s.get("card_set_name") or "").strip()
                    if sname:
                        set_names[sid] = sname
                except (TypeError, ValueError):
                    continue

    raw_tribes = root.get("tribe_names")
    if isinstance(raw_tribes, dict):
        for k, v in raw_tribes.items():
            tribe_names[str(k).strip()] = str(v).strip()

    raw_meta = root.get("cards")
    if isinstance(raw_meta, dict):
        for k, v in raw_meta.items():
            if not isinstance(v, dict):
                continue
            rel = [
                str(x).strip()
                for x in (v.get("related_card_ids") or [])
                if str(x).strip()
            ]
            spec = [
                str(x).strip()
                for x in (v.get("specific_effect_card_ids") or [])
                if str(x).strip()
            ]
            cards_meta[str(k).strip()] = {"related": rel, "specific": spec}

    raw_specific = root.get("specific_effect_card_info")
    if isinstance(raw_specific, dict):
        for k, v in raw_specific.items():
            if isinstance(v, dict):
                specific_info[str(k).strip()] = v

    container = None
    for key in ("card_details", "card_list", "list", "items"):
        if key in root and root[key]:
            container = root[key]
            break

    if container is None and isinstance(root.get("cards"), list):
        container = root["cards"]

    if isinstance(container, dict):
        for k, v in container.items():
            if isinstance(v, dict):
                item = dict(v)
                if "card_id" not in item:
                    if (
                        isinstance(item.get("common"), dict)
                        and "card_id" not in item["common"]
                    ):
                        item["common"] = {**item["common"], "card_id": str(k)}
                    else:
                        item["card_id"] = str(k)
                records.append(item)
    elif isinstance(container, list):
        records.extend([r for r in container if isinstance(r, dict)])

    sort_list = root.get("sort_card_id_list")
    page_step = (
        len(sort_list)
        if isinstance(sort_list, list) and len(sort_list) > 0
        else len(records)
    )

    return (
        records,
        total_count,
        set_names,
        tribe_names,
        cards_meta,
        specific_info,
        page_step,
    )


def _parse_rotation_override() -> list[int] | None:
    raw = get_setting("rotation_set_ids_override", "").strip()
    if not raw:
        return None
    ids: list[int] = []
    for part in raw.split(","):
        p = part.strip()
        if p.isdigit():
            val = int(p)
            ids.append(val if val >= 10000 else 10000 + val)
    return ids or None


def save_normalized_cards(
    cards: list[dict[str, Any]], set_names: dict[int, str] | None = None
) -> dict[str, Any]:
    now = utc_now()
    merged_set_names = dict(KNOWN_SET_NAMES)
    if set_names:
        for k, v in set_names.items():
            if v:
                merged_set_names[k] = v

    override_ids = _parse_rotation_override()
    deduped: dict[str, dict[str, Any]] = {}
    for card in cards:
        deduped[card["card_id"]] = card

    all_set_ids = sorted(
        {
            c["card_set_id"]
            for c in deduped.values()
            if not c["is_token"] and c["card_set_id"] < 90000
        }
    )
    fallback_rotation_ids = compute_rotation_set_ids(all_set_ids, override_ids)

    active_rotation_sets: set[int] = set()
    for card in deduped.values():
        if card["is_token"]:
            is_rot = False
        elif override_ids is not None:
            is_rot = card["card_set_id"] in fallback_rotation_ids
        elif card.get("is_include_rotation") is not None:
            is_rot = bool(card["is_include_rotation"])
        else:
            is_rot = card["card_set_id"] in fallback_rotation_ids
        card["_resolved_rotation"] = is_rot
        if is_rot and not card["is_token"]:
            active_rotation_sets.add(card["card_set_id"])

    with get_conn() as conn:
        for sid in sorted({c["card_set_id"] for c in deduped.values()}):
            sname = merged_set_names.get(sid) or next(
                (
                    c["card_set_name"]
                    for c in deduped.values()
                    if c["card_set_id"] == sid and c["card_set_name"]
                ),
                f"Set {sid - 10000}",
            )
            conn.execute(
                "\n".join(
                    [
                        "INSERT INTO sets (set_id, name, is_basic, is_rotation)",
                        "VALUES (?, ?, ?, ?)",
                        "ON CONFLICT(set_id) DO UPDATE SET",
                        "  name = excluded.name,",
                        "  is_basic = excluded.is_basic,",
                        "  is_rotation = excluded.is_rotation",
                    ]
                ),
                (
                    sid,
                    sname,
                    1 if sid == 10000 else 0,
                    1 if sid in active_rotation_sets else 0,
                ),
            )

        for card in deduped.values():
            is_rot = 1 if card["_resolved_rotation"] else 0
            sname = merged_set_names.get(card["card_set_id"], card["card_set_name"])
            conn.execute(
                "\n".join(
                    [
                        "INSERT INTO cards (",
                        "  card_id, name, card_class, card_set_id, card_set_name,",
                        "  card_type, rarity, cost, atk, life,",
                        "  traits_json, keywords_json, skill_text, evo_skill_text, flavor_text,",
                        "  image_hash, evo_image_hash, image_url, evo_image_url,",
                        "  banner_hash, banner_url,",
                        "  is_token, is_rotation, related_ids_json, updated_at",
                        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        "ON CONFLICT(card_id) DO UPDATE SET",
                        "  name = excluded.name,",
                        "  card_class = excluded.card_class,",
                        "  card_set_id = excluded.card_set_id,",
                        "  card_set_name = excluded.card_set_name,",
                        "  card_type = excluded.card_type,",
                        "  rarity = excluded.rarity,",
                        "  cost = excluded.cost,",
                        "  atk = excluded.atk,",
                        "  life = excluded.life,",
                        "  traits_json = excluded.traits_json,",
                        "  keywords_json = excluded.keywords_json,",
                        "  skill_text = excluded.skill_text,",
                        "  evo_skill_text = excluded.evo_skill_text,",
                        "  flavor_text = excluded.flavor_text,",
                        "  image_hash = excluded.image_hash,",
                        "  evo_image_hash = excluded.evo_image_hash,",
                        "  image_url = excluded.image_url,",
                        "  evo_image_url = excluded.evo_image_url,",
                        "  banner_hash = excluded.banner_hash,",
                        "  banner_url = excluded.banner_url,",
                        "  is_token = excluded.is_token,",
                        "  is_rotation = excluded.is_rotation,",
                        "  related_ids_json = excluded.related_ids_json,",
                        "  updated_at = excluded.updated_at",
                    ]
                ),
                (
                    card["card_id"],
                    card["name"],
                    card["card_class"],
                    card["card_set_id"],
                    sname,
                    card["card_type"],
                    card["rarity"],
                    card["cost"],
                    card["atk"],
                    card["life"],
                    json.dumps(card["traits"], ensure_ascii=False),
                    json.dumps(card["keywords"], ensure_ascii=False),
                    card["skill_text"],
                    card["evo_skill_text"],
                    card["flavor_text"],
                    card["image_hash"],
                    card["evo_image_hash"],
                    card["image_url"],
                    card["evo_image_url"],
                    card["banner_hash"],
                    card["banner_url"],
                    1 if card["is_token"] else 0,
                    is_rot,
                    json.dumps(card["related_ids"], ensure_ascii=False),
                    now,
                ),
            )

    return {
        "saved_total": len(deduped),
        "tokens": sum(1 for c in deduped.values() if c["is_token"]),
        "playable": sum(1 for c in deduped.values() if not c["is_token"]),
        "crests_and_faiths": sum(
            1 for c in deduped.values() if c["card_type"] in ("Crest", "Faith")
        ),
        "banners_populated": sum(1 for c in deduped.values() if c["banner_url"]),
        "rotation_set_ids": sorted(active_rotation_sets),
        "updated_at": now,
    }


def recompute_rotation_flags() -> list[int]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT card_set_id FROM cards WHERE is_token = 0 AND card_set_id < 90000"
        ).fetchall()
        all_set_ids = [int(r["card_set_id"]) for r in rows]
        rotation_ids = compute_rotation_set_ids(all_set_ids, _parse_rotation_override())
        conn.execute("UPDATE cards SET is_rotation = 0")
        conn.execute("UPDATE sets SET is_rotation = 0")
        for sid in rotation_ids:
            conn.execute(
                "UPDATE cards SET is_rotation = 1 WHERE card_set_id = ? AND is_token = 0",
                (sid,),
            )
            conn.execute("UPDATE sets SET is_rotation = 1 WHERE set_id = ?", (sid,))
    return sorted(rotation_ids)


async def sync_from_official(
    include_tokens: bool = True, max_pages: int = 150
) -> dict[str, Any]:
    api_lang, img_lang = resolve_langs(CONFIG.svwb_lang)
    headers = {
        "Lang": api_lang,
        "Accept": "application/json",
        "User-Agent": "svwb-deck-architect/1.0",
    }
    raw_records_by_id: dict[str, dict[str, Any]] = {}
    all_set_names: dict[int, str] = {}
    all_tribe_names: dict[str, str] = {}
    all_cards_meta: dict[str, dict[str, list[str]]] = {}
    all_specific_info: dict[str, dict[str, Any]] = {}
    all_specific_ids: set[str] = set()
    first_payload_sample: dict[str, Any] | None = None
    offset = 0
    pages_fetched = 0
    official_count = 0

    async with httpx.AsyncClient(
        timeout=25.0, headers=headers, follow_redirects=True
    ) as client:
        while pages_fetched < max_pages:
            params: dict[str, Any] = {"offset": offset}
            if include_tokens:
                params["include_token"] = 1
            resp = await client.get(OFFICIAL_CARDLIST_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()

            if first_payload_sample is None:
                first_payload_sample = payload

            (
                records,
                total_count,
                set_names,
                tribe_names,
                cards_meta,
                specific_info,
                page_step,
            ) = _extract_page_payload(payload)

            if total_count > official_count:
                official_count = total_count
            all_set_names.update(set_names)
            all_tribe_names.update(tribe_names)
            all_specific_info.update(specific_info)
            all_specific_ids.update(specific_info.keys())

            for cid, meta in cards_meta.items():
                existing = all_cards_meta.setdefault(
                    cid, {"related": [], "specific": []}
                )
                for rid in meta["related"]:
                    if rid not in existing["related"]:
                        existing["related"].append(rid)
                for sid in meta["specific"]:
                    if sid not in existing["specific"]:
                        existing["specific"].append(sid)
                    all_specific_ids.add(sid)

            for rec in records:
                common = (
                    rec.get("common") if isinstance(rec.get("common"), dict) else rec
                )
                cid = str(
                    _pick(
                        common,
                        "card_id",
                        "id",
                        "base_card_id",
                        default=_pick(rec, "card_id", "id", default=""),
                    )
                ).strip()
                if cid:
                    raw_records_by_id[cid] = rec

            pages_fetched += 1
            if page_step <= 0:
                break

            offset += page_step
            if official_count > 0 and offset >= official_count:
                break

            await asyncio.sleep(CONFIG.svwb_delay)

    raw_records = list(raw_records_by_id.values())
    spec_type_counts: dict[str, int] = {}
    for spec in all_specific_info.values():
        key = str(spec.get("specific_effect_type"))
        spec_type_counts[key] = spec_type_counts.get(key, 0) + 1

    playable_sample = next(
        (
            r
            for r in raw_records
            if isinstance(r.get("common"), dict) and not r["common"].get("is_token")
        ),
        raw_records[0] if raw_records else None,
    )

    CONFIG.raw_cards_path.write_text(
        json.dumps(
            {
                "fetched_at": utc_now(),
                "api_lang": api_lang,
                "image_lang": img_lang,
                "official_count": official_count,
                "pages_fetched": pages_fetched,
                "raw_count": len(raw_records),
                "specific_effect_info_count": len(all_specific_info),
                "specific_effect_types": spec_type_counts,
                "tribe_names": all_tribe_names,
                "card_set_names": all_set_names,
                "first_payload_keys": (
                    list(first_payload_sample.keys())
                    if isinstance(first_payload_sample, dict)
                    else []
                ),
                "sample_record": playable_sample,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    normalized_by_id: dict[str, dict[str, Any]] = {}
    for rec in raw_records:
        item = _normalize_record(
            rec,
            all_set_names,
            all_tribe_names,
            all_cards_meta,
            all_specific_info,
            all_specific_ids,
            img_lang,
        )
        if item:
            normalized_by_id[item["card_id"]] = item

    _synthesize_missing_specific_effects(
        normalized_by_id,
        all_cards_meta,
        all_specific_info,
        all_set_names,
    )

    if not normalized_by_id:
        raise RuntimeError(
            "Official endpoint responded, but 0 cards matched parser schema. Inspect /api/cards/diagnostics."
        )

    result = save_normalized_cards(list(normalized_by_id.values()), all_set_names)
    result["api_lang"] = api_lang
    result["image_lang"] = img_lang
    result["official_count"] = official_count
    result["pages_fetched"] = pages_fetched
    result["raw_records"] = len(raw_records)
    result["synthesized_specific_effects"] = len(normalized_by_id) - len(raw_records)
    result["specific_effect_types"] = spec_type_counts
    return result


def import_cards_payload(payload: Any) -> dict[str, Any]:
    _, img_lang = resolve_langs(CONFIG.svwb_lang)
    records, _, set_names, tribe_names, cards_meta, specific_info, _ = (
        _extract_page_payload(payload)
    )
    all_specific_ids = set(specific_info.keys())
    for meta in cards_meta.values():
        all_specific_ids.update(meta["specific"])

    normalized_by_id: dict[str, dict[str, Any]] = {}
    for rec in records:
        item = _normalize_record(
            rec,
            set_names,
            tribe_names,
            cards_meta,
            specific_info,
            all_specific_ids,
            img_lang,
        )
        if item:
            normalized_by_id[item["card_id"]] = item

    _synthesize_missing_specific_effects(
        normalized_by_id,
        cards_meta,
        specific_info,
        set_names,
    )

    if not normalized_by_id:
        raise ValueError("No valid card records found in JSON payload")
    return save_normalized_cards(list(normalized_by_id.values()), set_names)
