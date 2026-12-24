import html
import re
from typing import Any

from app.domain.constants import (
    ALLOWED_CLASSES,
    KNOWN_SET_NAMES,
    compute_rotation_set_ids,
    extract_keywords,
)

OFFICIAL_BASE = "https://shadowverse-wb.com"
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
    3: "Runecraft",
    "0": "Neutral",
    "3": "Runecraft",
    "neutral": "Neutral",
    "rune": "Runecraft",
    "runecraft": "Runecraft",
    "witch": "Runecraft",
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
        info["card_set_id"] = 10000 + int(card_id[1:3])
        info["class_code"] = int(card_id[3])
        info["rarity_code"] = int(card_id[4])
        info["type_digit"] = int(card_id[5])
    return info


def pick(obj: dict[str, Any], *keys: str, default: Any = None) -> Any:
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
    return ""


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
    for p in re.split(r"[,/•|]+", str(raw_val)):
        token = p.strip()
        if token and token not in ("-", "0"):
            result.append(tribe_names.get(token, token))
    return list(dict.fromkeys(r for r in result if r and r != "-"))


def _build_asset_url(template: str, asset_hash: str, img_lang: str) -> str:
    if not asset_hash:
        return ""
    if asset_hash.startswith(("http://", "https://")):
        return asset_hash
    return template.format(img_lang=img_lang, img_hash=asset_hash)


def _extract_evo_dict(record: dict[str, Any]) -> dict[str, Any]:
    evo_raw = record.get("evo")
    if isinstance(evo_raw, dict):
        return evo_raw
    if isinstance(evo_raw, list) and evo_raw and isinstance(evo_raw[0], dict):
        return evo_raw[0]
    return {}


def extract_page_payload(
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

    if not isinstance(payload, dict):
        return records, 0, set_names, tribe_names, cards_meta, specific_info, 0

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


def normalize_record(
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

    card_id_raw = pick(common, "card_id", "id", "base_card_id") or pick(
        record, "card_id", "id"
    )
    if card_id_raw is None:
        return None
    card_id = str(card_id_raw).strip()
    decoded = _decode_from_id(card_id)
    spec = specific_info.get(card_id, {})

    name = strip_html(pick(common, "name", "card_name", default="")).strip()
    if not name:
        return None

    card_set_raw = pick(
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
        card_set_id += 10000

    card_set_name = str(
        pick(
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

    atk_raw = pick(common, "atk", "attack", "power")
    life_raw = pick(common, "life", "defense", "hp")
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

    cost_raw = pick(common, "cost", "pp", default=spec.get("cost", 0))
    try:
        cost = int(cost_raw)
    except (TypeError, ValueError):
        cost = 0

    card_class = _parse_class(
        pick(common, "card_class", "class", "clan", "craft"), decoded.get("class_code")
    )
    rarity = _parse_rarity(
        pick(common, "rarity", "rarity_id"), decoded.get("rarity_code")
    )
    card_type = _parse_type(
        pick(common, "card_type", "type", "kind", "char_type"),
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
        pick(
            common, "skill_text", "skill_disc", "org_skill_disc", "description", "text"
        )
        or spec.get("skill_text", "")
    )
    evo_skill_text = strip_html(
        pick(evo, "skill_text", "skill_disc", "org_skill_disc", "description", "text")
        or pick(
            common, "evo_skill_text", "evo_skill_disc", "org_evo_skill_disc", default=""
        )
    )
    if evo_skill_text.strip() == skill_text.strip():
        evo_skill_text = ""

    flavor_text = strip_html(
        pick(common, "flavour_text", "flavor_text", "description_sub", default="")
    )
    traits = _parse_traits(
        pick(common, "traits", "tribe_name", "tribes", "trait"), tribe_names
    )
    keywords = extract_keywords(f"{skill_text}\n{evo_skill_text}")

    image_hash = str(
        pick(
            common,
            "card_image_hash",
            "image_hash",
            "card_resource_hash",
            "image_url",
            default="",
        )
    ).strip()
    evo_image_hash = str(
        pick(evo, "card_image_hash", "image_hash", "card_resource_hash", "image_url")
        or pick(
            common,
            "evo_card_image_hash",
            "evo_image_hash",
            "evo_card_resource_hash",
            "evo_image_url",
            default="",
        )
    ).strip()
    banner_hash = str(
        pick(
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
        or card_set_name.lower() == "token"
    ):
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
        pick(record, "related_card_ids", "related_ids", "token_ids", default=[]),
        pick(common, "related_card_ids", "related_ids", "token_ids", default=[]),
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
        "image_url": _build_asset_url(OFFICIAL_IMAGE_TEMPLATE, image_hash, img_lang),
        "evo_image_url": _build_asset_url(
            OFFICIAL_IMAGE_TEMPLATE, evo_image_hash, img_lang
        ),
        "banner_hash": banner_hash,
        "banner_url": _build_asset_url(OFFICIAL_BANNER_TEMPLATE, banner_hash, img_lang),
        "is_token": is_token,
        "is_include_rotation": is_include_rotation,
        "related_ids": merged_related,
    }


def synthesize_missing_specific_effects(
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
            "card_class": card_class or "Token",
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


def filter_runecraft_rotation_pool(
    cards_by_id: dict[str, dict[str, Any]],
    set_names: dict[int, str],
) -> tuple[list[dict[str, Any]], set[str], list[dict[str, Any]]]:
    merged_set_names = {**KNOWN_SET_NAMES, **{k: v for k, v in set_names.items() if v}}

    all_playable_set_ids = sorted(
        {
            c["card_set_id"]
            for c in cards_by_id.values()
            if not c["is_token"] and c["card_set_id"] < 90000
        }
    )
    fallback_rotation_ids = compute_rotation_set_ids(all_playable_set_ids)

    best_playable_by_name: dict[tuple[str, str], dict[str, Any]] = {}
    for card in cards_by_id.values():
        if card["is_token"] or card["card_class"] not in ALLOWED_CLASSES:
            continue
        if card.get("is_include_rotation") is not None:
            is_rot = bool(card["is_include_rotation"])
        else:
            is_rot = card["card_set_id"] in fallback_rotation_ids
        if not is_rot:
            continue
        key = (card["card_class"], card["name"].strip().lower())
        existing = best_playable_by_name.get(key)
        if not existing or card["card_set_id"] > existing["card_set_id"]:
            best_playable_by_name[key] = card

    rotation_playable_ids = {c["card_id"] for c in best_playable_by_name.values()}
    active_set_ids = {c["card_set_id"] for c in best_playable_by_name.values()}

    if not rotation_playable_ids:
        raise RuntimeError(
            "Official endpoint responded, but 0 Runecraft/Neutral Rotation cards matched parser schema."
        )

    referenced_ids: set[str] = set()
    queue = [
        rid
        for cid in rotation_playable_ids
        for rid in cards_by_id[cid].get("related_ids", [])
    ]
    visited: set[str] = set()
    while queue:
        rid = queue.pop(0)
        if rid in visited:
            continue
        visited.add(rid)
        target = cards_by_id.get(rid)
        if not target:
            continue
        if rid not in rotation_playable_ids:
            referenced_ids.add(rid)
            for nested in target.get("related_ids", []):
                if nested not in visited:
                    queue.append(nested)

    kept_cards: list[dict[str, Any]] = []
    for cid in rotation_playable_ids | referenced_ids:
        c = dict(cards_by_id[cid])
        c["card_set_name"] = merged_set_names.get(c["card_set_id"], c["card_set_name"])
        if cid not in rotation_playable_ids and c["card_class"] not in ALLOWED_CLASSES:
            c["card_class"] = "Token"
        kept_cards.append(c)

    active_sets = [
        {
            "set_id": sid,
            "name": merged_set_names.get(sid, f"Set {sid - 10000}"),
        }
        for sid in sorted(active_set_ids)
    ]
    return kept_cards, rotation_playable_ids, active_sets
