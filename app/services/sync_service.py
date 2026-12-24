import asyncio
from typing import Any

import httpx

from app.config import CONFIG
from app.repositories.card_repo import replace_rotation_pool
from app.services.sync_normalizer import (
    OFFICIAL_BASE,
    extract_page_payload,
    filter_runecraft_rotation_pool,
    normalize_record,
    pick,
    resolve_langs,
    synthesize_missing_specific_effects,
)

OFFICIAL_CARDLIST_URL = f"{OFFICIAL_BASE}/web/CardList/cardList"


async def sync_from_official(
    include_tokens: bool = True,
    max_pages: int = 150,
) -> dict[str, Any]:
    api_lang, img_lang = resolve_langs(CONFIG.svwb_lang)
    headers = {
        "Lang": api_lang,
        "Accept": "application/json",
        "User-Agent": "runecraft-architect/1.0",
    }
    raw_records_by_id: dict[str, dict[str, Any]] = {}
    all_set_names: dict[int, str] = {}
    all_tribe_names: dict[str, str] = {}
    all_cards_meta: dict[str, dict[str, list[str]]] = {}
    all_specific_info: dict[str, dict[str, Any]] = {}
    all_specific_ids: set[str] = set()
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

            (
                records,
                total_count,
                set_names,
                tribe_names,
                cards_meta,
                specific_info,
                page_step,
            ) = extract_page_payload(payload)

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
                    pick(
                        common,
                        "card_id",
                        "id",
                        "base_card_id",
                        default=pick(rec, "card_id", "id", default=""),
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

    normalized_by_id: dict[str, dict[str, Any]] = {}
    for rec in raw_records_by_id.values():
        item = normalize_record(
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

    synthesize_missing_specific_effects(
        normalized_by_id,
        all_cards_meta,
        all_specific_info,
        all_set_names,
    )

    kept_cards, rotation_playable_ids, active_sets = filter_runecraft_rotation_pool(
        normalized_by_id,
        all_set_names,
    )

    result = replace_rotation_pool(kept_cards, rotation_playable_ids, active_sets)
    result["api_lang"] = api_lang
    result["image_lang"] = img_lang
    result["pages_fetched"] = pages_fetched
    return result
