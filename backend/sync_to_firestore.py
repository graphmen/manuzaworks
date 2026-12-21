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
from pathlib import Path
from typing import Any, Dict, List
from bs4 import BeautifulSoup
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
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_FOLDER_LINKS = [
    u.strip()
    for u in os.getenv(
        "TELEGRAM_FOLDER_LINK",
        "https://t.me/addlist/UN5EE-qR30cyMDFk,https://t.me/addlist/sJA0PSzsKLEzMzQy",
    ).split(",")
    if u.strip()
]
TELEGRAM_CHANNELS = [c.strip() for c in os.getenv("TELEGRAM_CHANNELS", "").split(",") if c.strip()]
CHANNELS_FILE = Path(__file__).resolve().parent / "telegram_channels.txt"

_URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_TG_HANDLE_RE = re.compile(r"(?<![A-Za-z0-9._%+\-])@([A-Za-z][A-Za-z0-9_]{3,31})")


def _extract_apply_links_and_contacts(raw_text: str, hrefs: List[str], channel: str) -> tuple[str | None, List[str]]:
    """Extract direct external apply URLs (hh.ru, company forms, etc.) and recruiter contacts (@handle / email)."""
    external_links: List[str] = []
    contacts: List[str] = []

    all_urls = list(hrefs) + _URL_RE.findall(raw_text)
    for u in all_urls:
        u_clean = u.rstrip(".,;)")
        low = u_clean.lower()
        if f"t.me/{channel.lower()}" in low or "t.me/addlist" in low:
            continue
        if u_clean.startswith("mailto:"):
            email = u_clean[7:]
            if email not in contacts:
                contacts.append(email)
            continue
        if u_clean.startswith("http") and u_clean not in external_links:
            external_links.append(u_clean)

    for em in _EMAIL_RE.findall(raw_text):
        if em not in contacts:
            contacts.append(em)

    for h in _TG_HANDLE_RE.findall(raw_text):
        if h.lower() == channel.lower() or h.lower().startswith("runello"):
            continue
        handle = f"@{h}"
        if handle not in contacts:
            contacts.append(handle)

    best_apply = external_links[0] if external_links else None
    return best_apply, contacts[:5]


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


async def fetch_public_telegram_web_jobs() -> List[Dict[str, Any]]:
    """Zero-API-key fetch of public Telegram channels via https://t.me/s/<username>."""
    channels = list(TELEGRAM_CHANNELS)
    if CHANNELS_FILE.exists():
        for line in CHANNELS_FILE.read_text(encoding="utf-8").splitlines():
            clean = line.strip()
            if not clean or clean.startswith("#"):
                continue
            clean = re.sub(r"^https?://t\.me/(?:s/)?", "", clean).lstrip("@").split("/")[0].strip()
            if clean and clean not in channels:
                channels.append(clean)

    if not channels:
        return []

    items: List[Dict[str, Any]] = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; ManuzaWorks/1.0)"}
    async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=15.0) as client:
        for ch in channels:
            try:
                r = await client.get(f"https://t.me/s/{ch}")
                if r.status_code != 200:
                    continue
                soup = BeautifulSoup(r.text, "html.parser")
                wraps = soup.select(".tgme_widget_message_wrap")[-12:]
                for w in wraps:
                    msg_div = w.select_one(".tgme_widget_message")
                    text_el = w.select_one(".tgme_widget_message_text")
                    if not msg_div or not text_el:
                        continue
                    raw = text_el.get_text("\n", strip=True)
                    if len(raw) < 40:
                        continue
                    post_attr = msg_div.get("data-post", "")
                    msg_id = post_attr.split("/")[-1] if "/" in post_attr else hashlib.sha256(raw.encode()).hexdigest()[:12]

                    # Exact Telegram post date/time from <time datetime="...">
                    time_el = w.select_one("a.tgme_widget_message_date time") or w.select_one("time")
                    dt_str = time_el.get("datetime", "") if time_el else ""
                    try:
                        pub_dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00")) if dt_str else datetime.now(timezone.utc)
                    except Exception:
                        pub_dt = datetime.now(timezone.utc)

                    # Exact permalink to the specific message
                    date_link = w.select_one("a.tgme_widget_message_date")
                    post_url = (date_link.get("href") or "").split("?")[0] if date_link else f"https://t.me/{ch}/{msg_id}"
                    if not post_url.startswith("http"):
                        post_url = f"https://t.me/{ch}/{msg_id}"
                    web_preview_url = f"https://t.me/s/{ch}/{msg_id}"

                    # Extract embedded <a href="..."> links & recruiter @handles / emails
                    hrefs = [a.get("href", "") for a in text_el.select("a[href]") if a.get("href")]
                    direct_apply, contacts = _extract_apply_links_and_contacts(raw, hrefs, ch)

                    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
                    first_line = lines[0][:140] if lines else f"Telegram Job (@{ch})"
                    items.append(
                        {
                            "external_id": f"tgweb:{ch}:{msg_id}",
                            "source": "telegram",
                            "source_channel": f"@{ch}",
                            "post_id": str(msg_id),
                            "title": first_line,
                            "company": f"@{ch}",
                            "location": "Remote",
                            "url": post_url,
                            "web_preview_url": web_preview_url,
                            "apply_url": direct_apply,
                            "contacts": contacts,
                            "description": raw[:2400],
                            "salary": None,
                            "published_at": pub_dt,
                        }
                    )
            except Exception:
                continue

    print(f"Fetched {len(items)} public Telegram posts from {len(channels)} channels (zero API keys).")
    return items


async def fetch_botfather_inbox_jobs() -> List[Dict[str, Any]]:
    """Pull any job messages Manuel forwarded to his @BotFather bot (zero my.telegram.org needed)."""
    if not TELEGRAM_BOT_TOKEN:
        return []
    items: List[Dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates?limit=50")
            if r.status_code != 200:
                return []
            for upd in r.json().get("result", []):
                msg = upd.get("message") or upd.get("channel_post") or {}
                raw = (msg.get("text") or msg.get("caption") or "").strip()
                if len(raw) < 25:
                    continue
                uid = upd.get("update_id")
                lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
                first_line = lines[0][:140] if lines else "Forwarded Telegram Job"
                m_url = _URL_RE.search(raw)
                items.append(
                    {
                        "external_id": f"tgbot:{uid}",
                        "source": "telegram",
                        "source_channel": "Forwarded to Bot",
                        "title": first_line,
                        "company": "Telegram Bot Inbox",
                        "location": "Remote",
                        "url": m_url.group(0) if m_url else TELEGRAM_FOLDER_LINKS[0],
                        "description": raw[:2400],
                        "salary": None,
                        "published_at": datetime.now(timezone.utc),
                    }
                )
    except Exception:
        pass
    if items:
        print(f"Fetched {len(items)} forwarded job posts from @BotFather inbox.")
    return items


async def sync_all_to_firestore():
    web_jobs = await fetch_all_reputable_sources()
    tg_folder_jobs = await fetch_telegram_folder_jobs()
    tg_public_jobs = await fetch_public_telegram_web_jobs()
    tg_bot_jobs = await fetch_botfather_inbox_jobs()
    raw_jobs = tg_bot_jobs + tg_folder_jobs + tg_public_jobs + web_jobs
    print(
        f"Total fetched: {len(raw_jobs)} "
        f"(Telegram: {len(tg_bot_jobs) + len(tg_folder_jobs) + len(tg_public_jobs)}, Global APIs: {len(web_jobs)})."
    )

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
                "post_id": item.get("post_id"),
                "title": title_en[:500],
                "title_original": title_orig[:500] if title_orig else None,
                "company": (item.get("company") or item["source"].title())[:250],
                "location": (item.get("location") or "Remote")[:250],
                "url": item.get("url") or None,
                "web_preview_url": item.get("web_preview_url") or None,
                "apply_url": item.get("apply_url") or None,
                "contacts": item.get("contacts") or [],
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
