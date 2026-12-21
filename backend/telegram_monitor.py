"""Official Telethon worker to monitor Manuel's Telegram job folder (https://t.me/addlist/UN5EE-qR30cyMDFk).

Run standalone alongside FastAPI once you add TELEGRAM_API_ID, TELEGRAM_API_HASH, and TELEGRAM_PHONE to .env:
    python telegram_monitor.py

It automatically:
1. Resolves all channels in your Telegram folder link (t.me/addlist/UN5EE-qR30cyMDFk)
2. Listens in real time for new job posts
3. Sends each post to Manuza Works FastAPI (/api/ingest/telegram), which translates Russian -> English,
   scores it against your GIS/M&E/IT profile, stores it, and triggers an FCM mobile push notification!
"""

import asyncio
import os
import re
from dotenv import load_dotenv
import httpx

load_dotenv()

API_ID = os.getenv("TELEGRAM_API_ID", "").strip()
API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()
PHONE = os.getenv("TELEGRAM_PHONE", "").strip()
FOLDER_LINK = os.getenv("TELEGRAM_FOLDER_LINK", "https://t.me/addlist/UN5EE-qR30cyMDFk").strip()
EXTRA_CHANNELS = [c.strip() for c in os.getenv("TELEGRAM_CHANNELS", "").split(",") if c.strip()]
BACKEND_URL = os.getenv("MANUZA_BACKEND_URL", "http://127.0.0.1:8000")


def _extract_folder_slug(link: str) -> str:
    m = re.search(r"addlist/([A-Za-z0-9_\-]+)", link)
    return m.group(1) if m else ""


async def _forward_to_backend(channel_name: str, msg_id: int, text: str, url: str):
    payload = {
        "external_id": f"telegram:{channel_name}:{msg_id}",
        "channel_name": channel_name,
        "text": text,
        "url": url,
    }
    try:
        async with httpx.AsyncClient() as client:
            r = await client.post(f"{BACKEND_URL}/api/ingest/telegram", json=payload, timeout=20.0)
            if r.status_code == 200:
                res = r.json()
                print(
                    f"[Telegram -> Manuza Works] {channel_name} | "
                    f"Score: {res.get('match_score')}% | Translated: {res.get('was_translated')} | {res.get('title', '')[:60]}"
                )
    except Exception as exc:
        print(f"[Telegram Forward Error] {exc}")


async def main():
    if not API_ID or not API_HASH:
        print("Set TELEGRAM_API_ID and TELEGRAM_API_HASH in backend/.env (free from https://my.telegram.org).")
        return

    from telethon import TelegramClient, events
    from telethon.tl.functions.chatlists import CheckChatlistInviteRequest

    client = TelegramClient("manuza_works_session", int(API_ID), API_HASH)
    await client.start(phone=PHONE or None)

    watched_chats = list(EXTRA_CHANNELS)
    slug = _extract_folder_slug(FOLDER_LINK)
    if slug:
        try:
            invite = await client(CheckChatlistInviteRequest(slug=slug))
            chats = getattr(invite, "chats", []) or []
            for ch in chats:
                uname = getattr(ch, "username", None) or getattr(ch, "id", None)
                if uname:
                    watched_chats.append(uname)
            print(f"Resolved {len(chats)} channels from Telegram folder {FOLDER_LINK}")
        except Exception as exc:
            print(f"Could not auto-resolve folder invite ({exc}); using TELEGRAM_CHANNELS from .env.")

    if not watched_chats:
        print("No channels resolved yet. Add channel usernames to TELEGRAM_CHANNELS in .env.")
        return

    # Pull last 10 messages per channel on startup so you never miss recent posts
    for ch in watched_chats:
        try:
            entity = await client.get_entity(ch)
            ch_name = getattr(entity, "username", None) or getattr(entity, "title", str(ch))
            async for msg in client.iter_messages(entity, limit=10):
                if msg.text and len(msg.text.strip()) >= 40:
                    link = f"https://t.me/{entity.username}/{msg.id}" if getattr(entity, "username", None) else ""
                    await _forward_to_backend(ch_name, msg.id, msg.text, link)
        except Exception as exc:
            print(f"Skipping channel {ch}: {exc}")

    @client.on(events.NewMessage(chats=watched_chats))
    async def handler(event):
        text = (event.raw_text or "").strip()
        if len(text) < 40:
            return
        chat = await event.get_chat()
        ch_name = getattr(chat, "username", None) or getattr(chat, "title", "Telegram")
        link = f"https://t.me/{chat.username}/{event.id}" if getattr(chat, "username", None) else ""
        await _forward_to_backend(ch_name, event.id, text, link)

    print(f"Manuza Works Telegram Monitor is LIVE — watching {len(watched_chats)} channels...")
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
