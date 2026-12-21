"""One-time interactive helper to generate your TELEGRAM_STRING_SESSION for GitHub Actions & Firebase sync.

Usage:
    cd manuza-works\backend
    .\.venv\Scripts\python generate_telegram_session.py

Then copy the printed TELEGRAM_API_ID, TELEGRAM_API_HASH, and TELEGRAM_STRING_SESSION into:
    https://github.com/graphmen/manuzaworks/settings/secrets/actions
"""

from telethon.sync import TelegramClient
from telethon.sessions import StringSession

print("=== Manuza Works — Telegram Session Generator ===")
print("1. Get your free API ID and API Hash at https://my.telegram.org (API development tools)")
api_id = int(input("Enter TELEGRAM_API_ID: ").strip())
api_hash = input("Enter TELEGRAM_API_HASH: ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    session_str = client.session.save()
    print("\nSUCCESS! Add these 3 secrets to https://github.com/graphmen/manuzaworks/settings/secrets/actions :\n")
    print(f"TELEGRAM_API_ID         = {api_id}")
    print(f"TELEGRAM_API_HASH       = {api_hash}")
    print(f"TELEGRAM_STRING_SESSION = {session_str}\n")
    print("Keep TELEGRAM_STRING_SESSION private — never commit it to git.")
