"""Sync reputable remote job APIs AND Manuel's Telegram Folder directly into Firebase Firestore (manuza-works-2026).

Runs both locally AND on GitHub Actions every 30 minutes (100% free Spark plan).
When TELEGRAM_API_ID, TELEGRAM_API_HASH, and TELEGRAM_STRING_SESSION are set (via GitHub Secrets or .env),
it also resolves every channel in https://t.me/addlist/UN5EE-qR30cyMDFk, translates Russian -> English,
scores each post against Manuel's GIS/M&E/IT profile, and saves matches straight to Firestore.
"""

import asyncio
import hashlib
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List
from dotenv import load_dotenv
import httpx

from profile_matcher import score_job
from sources import fetch_all_reputable_sources
from translator import detect_language, translate_to_english

load_dotenv()

PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "manuza-works-2026")
FIRESTORE_BASE = f"https://firestore.googleapis.com/v1/projects/{PROJECT_ID}/databases/(default)/documents"

TELEGRAM_API_ID = os.getenv("TELEGRAM_API_ID", "").strip()
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()
TELEGRAM_STRING_SESSION = os.getenv("TELEGRAM_STRING_SESSION", "").strip()
TELEGRAM_FOLDER_LINKS = [
    u.strip()
    for u in os.getenv(
        "TELEGRAM_FOLDER_LINK",
        "https://t.me/addlist/UN5EE-qR30cyMDFk,https://t.me/addlist/sJA0PSzsKLEzMzQy",
    ).split(",")
    if u.strip()
]
TELEGRAM_CHANNELS = [c.strip() for c in os.getenv("TELEGRAM_CHANNELS", "").split(",") if c.strip()]

_URL_RE = re.compile(r"https?://[^\s]+")


def _doc_id(ext_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", ext_id)[:120]


def _to_fs_value(val):
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, list):
        return {"arrayValue": {"values": [_to_fs_value(x) for x in val]}}
    return {"stringValue": str(val)}


async def fetch_telegram_folder_jobs() -> List[Dict[str, Any]]:
    """Non-interactive Telethon StringSession fetch for GitHub Actions & local sync."""
    if not (TELEGRAM_API_ID and TELEGRAM_API_HASH and TELEGRAM_STRING_SESSION):
        print("Telegram sync skipped (set TELEGRAM_API_ID, TELEGRAM_API_HASH, TELEGRAM_STRING_SESSION to enable).")
        return []

    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from telethon.tl.functions.chatlists import CheckChatlistInviteRequest

    items: List[Dict[str, Any]] = []
    client = TelegramClient(StringSession(TELEGRAM_STRING_SESSION), int(TELEGRAM_API_ID), TELEGRAM_API_HASH)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            print("Telegram StringSession is not authorized. Re-run generate_telegram_session.py.")
            return []

        watched = list(TELEGRAM_CHANNELS)
        for fl_link in TELEGRAM_FOLDER_LINKS:
            slug_match = re.search(r"addlist/([A-Za-z0-9_\-]+)", fl_link)
            if slug_match:
                try:
                    invite = await client(CheckChatlistInviteRequest(slug=slug_match.group(1)))
                    for ch in getattr(invite, "chats", []) or []:
                        ident = getattr(ch, "username", None) or getattr(ch, "id", None)
                        if ident and ident not in watched:
                            watched.append(ident)
                    print(f"Resolved Telegram folder {fl_link} (total channels so far: {len(watched)})")
                except Exception as exc:
                    print(f"Folder resolve note ({fl_link}): {exc}")

        for ch in watched:
            try:
                entity = await client.get_entity(ch)
                ch_name = getattr(entity, "username", None) or getattr(entity, "title", str(ch))
                async for msg in client.iter_messages(entity, limit=15):
                    raw = (msg.text or "").strip()
                    if len(raw) < 40:
                        continue
                    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
                    first_line = lines[0][:140] if lines else f"Telegram Job ({ch_name})"
                    m_url = _URL_RE.search(raw)
                    post_link = (
                        f"https://t.me/{entity.username}/{msg.id}"
                        if getattr(entity, "username", None)
                        else (m_url.group(0) if m_url else TELEGRAM_FOLDER_LINKS[0])
                    )
                    ext_id = f"telegram:{ch_name}:{msg.id}"
                    items.append(
                        {
                            "external_id": ext_id,
                            "source": "telegram",
                            "source_channel": f"@{ch_name}",
                            "title": first_line,
                            "company": f"Telegram · {ch_name}",
                            "location": "Remote",
                            "url": post_link,
                            "description": raw[:2400],
                            "salary": None,
                            "published_at": msg.date or datetime.now(timezone.utc),
                        }
                    )
            except Exception as exc:
                print(f"Skipping Telegram channel {ch}: {exc}")
    finally:
        await client.disconnect()

    print(f"Fetched {len(items)} recent job messages from Telegram folder.")
    return items


async def sync_all_to_firestore():
    web_jobs = await fetch_all_reputable_sources()
    tg_jobs = await fetch_telegram_folder_jobs()
    raw_jobs = tg_jobs + web_jobs
    print(f"Total fetched: {len(raw_jobs)} ({len(tg_jobs)} Telegram + {len(web_jobs)} global remote APIs).")

    written = 0
    high_matches = 0
    translated_total = 0

    async with httpx.AsyncClient(timeout=20.0) as client:
        for item in raw_jobs:
            title = item["title"]
            desc = item["description"]
            orig_lang = detect_language(f"{title}\n{desc}")
            title_en, title_orig, was_tr = title, None, False
            desc_en, desc_orig = desc, None

            if orig_lang != "en":
                title_orig = title
                desc_orig = desc
                title_en, ok1 = translate_to_english(title, orig_lang)
                desc_en, ok2 = translate_to_english(desc, orig_lang)
                was_tr = ok1 or ok2
                if was_tr:
                    translated_total += 1

            match = score_job(
                title=title_en,
                description=desc_en,
                location=item.get("location", "Remote"),
                original_language=orig_lang,
            )

            if match.score < 25:
                continue

            doc_id = _doc_id(item["external_id"])
            pub = item.get("published_at")
            pub_iso = pub.isoformat() if isinstance(pub, datetime) else datetime.now(timezone.utc).isoformat()

            fields = {
                "external_id": item["external_id"],
                "source": item["source"],
                "source_channel": item.get("source_channel", item["source"]),
                "title": title_en[:500],
                "title_original": title_orig[:500] if title_orig else None,
                "company": (item.get("company") or item["source"].title())[:250],
                "location": (item.get("location") or "Remote")[:250],
                "url": item.get("url") or None,
                "description": desc_en[:2400],
                "description_original": desc_orig[:2400] if desc_orig else None,
                "original_language": orig_lang,
                "was_translated": was_tr,
                "is_remote": match.is_remote,
                "english_friendly": match.english_friendly,
                "category": match.category,
                "salary": item.get("salary"),
                "match_score": float(match.score),
                "matched_skills": match.matched_skills,
                "match_summary": match.summary[:500],
                "status": "new",
                "notified": False,
                "published_at": pub_iso,
            }

            body = {"fields": {k: _to_fs_value(v) for k, v in fields.items()}}
            url = f"{FIRESTORE_BASE}/jobs/{doc_id}"
            try:
                r = await client.patch(url, json=body)
                if r.status_code in (200, 201):
                    written += 1
                    if match.score >= 65:
                        high_matches += 1
            except Exception:
                continue

    print(
        f"Synced {written} matched jobs to Firestore ({PROJECT_ID}) | "
        f"{high_matches} strong matches (>=65%) | {translated_total} RU->EN translated."
    )


if __name__ == "__main__":
    asyncio.run(sync_all_to_firestore())
