"""Sync all reputable remote GIS/M&E/IT job APIs directly into Firebase Cloud Firestore (manuza-works-2026).

Runs both locally AND on GitHub Actions (100% free Spark plan cron every 30 minutes!).
Uses Firestore REST API so it works with zero service-account setup for initial seeding,
and optionally uses Firebase Admin SDK (FIREBASE_CREDENTIALS_PATH) to send FCM push notifications.
"""

import asyncio
import os
import re
from datetime import datetime, timezone
import httpx

from profile_matcher import score_job
from sources import fetch_all_reputable_sources
from translator import detect_language, translate_to_english

PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "manuza-works-2026")
FIRESTORE_BASE = f"https://firestore.googleapis.com/v1/projects/{PROJECT_ID}/databases/(default)/documents"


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


async def sync_all_to_firestore():
    raw_jobs = await fetch_all_reputable_sources()
    print(f"Fetched {len(raw_jobs)} live remote listings across ReliefWeb, Remotive, RemoteOK, Jobicy, Arbeitnow, WWR.")

    written = 0
    high_matches = 0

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

            match = score_job(
                title=title_en,
                description=desc_en,
                location=item.get("location", "Remote"),
                original_language=orig_lang,
            )

            # Skip very low-relevance noise (< 25%) to keep Firestore super clean and fast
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

    print(f"Synced {written} matched remote jobs directly to Firebase Firestore ({PROJECT_ID}) | {high_matches} strong matches (>=65%).")


if __name__ == "__main__":
    asyncio.run(sync_all_to_firestore())
