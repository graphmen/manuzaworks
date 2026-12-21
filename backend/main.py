"""Manuza Works — FastAPI Backend for Multi-Source Remote GIS/M&E/IT Job Discovery, RU->EN Translation & Push Alerts."""

import hashlib
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import List, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from database import DeviceToken, Job, SessionLocal, UserSettings, get_db, init_db
from notifier import send_job_push
from profile_matcher import score_job
from sources import fetch_all_reputable_sources
from translator import detect_language, translate_to_english

load_dotenv()

scheduler = AsyncIOScheduler()
_URL_RE = re.compile(r"https?://[^\s]+")


def _extract_title_and_url(raw_text: str, explicit_url: str = "") -> tuple[str, str]:
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    first_line = lines[0][:140] if lines else "Shared Job Opportunity"
    url = explicit_url.strip()
    if not url:
        m = _URL_RE.search(raw_text)
        url = m.group(0) if m else ""
    return first_line, url


def ingest_job_record(
    db: Session,
    *,
    external_id: str,
    source: str,
    source_channel: str,
    title: str,
    description: str,
    company: str = "",
    location: str = "Remote",
    url: str = "",
    salary: Optional[str] = None,
    published_at: Optional[datetime] = None,
) -> tuple[Job, bool]:
    """Translate (if Russian/non-English), score against Manuel's profile, store, and notify if above threshold."""
    existing = db.query(Job).filter(Job.external_id == external_id).first()
    if existing:
        return existing, False

    settings = db.query(UserSettings).filter(UserSettings.id == 1).first()
    threshold = settings.notify_threshold if settings else 65
    auto_translate = settings.auto_translate_russian if settings else True
    boost_list = (settings.custom_boost_keywords or "").split(",") if settings else []

    orig_lang = detect_language(f"{title}\n{description}")
    title_en, title_orig, was_translated = title, None, False
    desc_en, desc_orig = description, None

    if auto_translate and orig_lang != "en":
        title_orig = title
        desc_orig = description
        title_en, t1 = translate_to_english(title, orig_lang)
        desc_en, t2 = translate_to_english(description, orig_lang)
        was_translated = t1 or t2

    match = score_job(
        title=title_en,
        description=desc_en,
        location=location,
        original_language=orig_lang,
        custom_boost=boost_list,
    )

    job = Job(
        external_id=external_id,
        source=source,
        source_channel=source_channel,
        title=title_en[:500],
        title_original=title_orig[:500] if title_orig else None,
        company=(company or source_channel or source.title())[:250],
        location=(location or "Remote")[:250],
        url=url[:1000] if url else None,
        description=desc_en,
        description_original=desc_orig,
        original_language=orig_lang,
        was_translated=was_translated,
        is_remote=match.is_remote,
        english_friendly=match.english_friendly,
        category=match.category,
        salary=salary,
        match_score=match.score,
        matched_skills=",".join(match.matched_skills),
        match_summary=match.summary[:500],
        published_at=published_at or datetime.now(timezone.utc),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # Trigger push notification for high-match remote jobs
    if job.match_score >= threshold and (job.is_remote or not (settings and settings.only_remote)):
        sent = send_job_push(db, job)
        if sent > 0:
            job.notified = True
            db.commit()

    return job, True


async def run_full_sync() -> dict:
    raw_jobs = await fetch_all_reputable_sources()
    db = SessionLocal()
    added = 0
    high_matches = 0
    try:
        settings = db.query(UserSettings).filter(UserSettings.id == 1).first()
        threshold = settings.notify_threshold if settings else 65
        for item in raw_jobs:
            job, created = ingest_job_record(
                db,
                external_id=item["external_id"],
                source=item["source"],
                source_channel=item.get("source_channel", item["source"]),
                title=item["title"],
                description=item["description"],
                company=item.get("company", ""),
                location=item.get("location", "Remote"),
                url=item.get("url", ""),
                salary=item.get("salary"),
                published_at=item.get("published_at"),
            )
            if created:
                added += 1
                if job.match_score >= threshold:
                    high_matches += 1
    finally:
        db.close()
    return {"fetched": len(raw_jobs), "added": added, "high_matches": high_matches}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    interval = int(os.getenv("SYNC_INTERVAL_MINUTES", "30"))
    scheduler.add_job(run_full_sync, "interval", minutes=interval, id="auto_sync", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="Manuza Works API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Pydantic Schemas ---

class IngestMessagePayload(BaseModel):
    external_id: Optional[str] = None
    channel_name: str = "Direct Share"
    text: str
    url: str = ""


class StatusUpdatePayload(BaseModel):
    status: str  # new, saved, applied, dismissed


class DeviceTokenPayload(BaseModel):
    token: str
    platform: str = "android"


class SettingsUpdatePayload(BaseModel):
    notify_threshold: Optional[int] = None
    only_remote: Optional[bool] = None
    auto_translate_russian: Optional[bool] = None
    telegram_folder_link: Optional[str] = None
    whatsapp_group_link: Optional[str] = None
    whatsapp_group_keywords: Optional[str] = None
    custom_boost_keywords: Optional[str] = None


def _serialize_job(j: Job) -> dict:
    return {
        "id": j.id,
        "external_id": j.external_id,
        "source": j.source,
        "source_channel": j.source_channel,
        "title": j.title,
        "title_original": j.title_original,
        "company": j.company,
        "location": j.location,
        "url": j.url,
        "description": j.description,
        "description_original": j.description_original,
        "original_language": j.original_language,
        "was_translated": j.was_translated,
        "is_remote": j.is_remote,
        "english_friendly": j.english_friendly,
        "category": j.category,
        "salary": j.salary,
        "match_score": j.match_score,
        "matched_skills": [s for s in (j.matched_skills or "").split(",") if s],
        "match_summary": j.match_summary,
        "status": j.status,
        "notified": j.notified,
        "published_at": j.published_at.isoformat() if j.published_at else None,
    }


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "Manuza Works"}


@app.get("/api/stats")
def get_stats(db: Session = Depends(get_db)):
    settings = db.query(UserSettings).filter(UserSettings.id == 1).first()
    threshold = settings.notify_threshold if settings else 65
    all_jobs = db.query(Job).all()
    by_source: dict[str, int] = {}
    for j in all_jobs:
        by_source[j.source] = by_source.get(j.source, 0) + 1
    return {
        "total_jobs": len(all_jobs),
        "high_matches": sum(1 for j in all_jobs if j.match_score >= threshold and j.status != "dismissed"),
        "translated_count": sum(1 for j in all_jobs if j.was_translated),
        "saved_count": sum(1 for j in all_jobs if j.status == "saved"),
        "applied_count": sum(1 for j in all_jobs if j.status == "applied"),
        "notify_threshold": threshold,
        "by_source": by_source,
    }


@app.get("/api/jobs")
def list_jobs(
    min_score: float = Query(0.0, ge=0.0, le=100.0),
    source: Optional[str] = None,
    status: Optional[str] = None,
    only_remote: bool = False,
    only_translated: bool = False,
    q: Optional[str] = None,
    limit: int = Query(80, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(Job)
    if min_score > 0:
        query = query.filter(Job.match_score >= min_score)
    if source and source != "all":
        query = query.filter(Job.source == source)
    if status and status != "all":
        query = query.filter(Job.status == status)
    else:
        query = query.filter(Job.status != "dismissed")
    if only_remote:
        query = query.filter(Job.is_remote.is_(True))
    if only_translated:
        query = query.filter(Job.was_translated.is_(True))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter((Job.title.ilike(like)) | (Job.description.ilike(like)) | (Job.company.ilike(like)))

    jobs = query.order_by(desc(Job.match_score), desc(Job.published_at)).limit(limit).all()
    return {"count": len(jobs), "jobs": [_serialize_job(j) for j in jobs]}


@app.patch("/api/jobs/{job_id}/status")
def update_job_status(job_id: int, payload: StatusUpdatePayload, db: Session = Depends(get_db)):
    if payload.status not in ("new", "saved", "applied", "dismissed"):
        raise HTTPException(status_code=400, detail="Invalid status")
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.status = payload.status
    db.commit()
    return _serialize_job(job)


@app.post("/api/sync")
async def trigger_sync():
    return await run_full_sync()


@app.post("/api/ingest/{channel_type}")
def ingest_channel_message(channel_type: str, payload: IngestMessagePayload, db: Session = Depends(get_db)):
    """Ingest a job post from Telegram, WhatsApp Android Listener, or 1-Tap Share/Paste."""
    if channel_type not in ("telegram", "whatsapp", "manual"):
        raise HTTPException(status_code=400, detail="Unsupported channel_type")
    text = payload.text.strip()
    if len(text) < 15:
        raise HTTPException(status_code=400, detail="Message text too short")

    title, url = _extract_title_and_url(text, payload.url)
    ext_id = payload.external_id or f"{channel_type}:{hashlib.sha256(text.encode('utf-8')).hexdigest()[:20]}"
    job, _ = ingest_job_record(
        db,
        external_id=ext_id,
        source=channel_type,
        source_channel=payload.channel_name,
        title=title,
        description=text,
        company=payload.channel_name,
        location="Remote",
        url=url,
    )
    return _serialize_job(job)


@app.post("/api/devices")
def register_device(payload: DeviceTokenPayload, db: Session = Depends(get_db)):
    existing = db.query(DeviceToken).filter(DeviceToken.token == payload.token).first()
    if not existing:
        db.add(DeviceToken(token=payload.token, platform=payload.platform))
        db.commit()
    return {"registered": True}


@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    s = db.query(UserSettings).filter(UserSettings.id == 1).first()
    return {
        "notify_threshold": s.notify_threshold,
        "only_remote": s.only_remote,
        "auto_translate_russian": s.auto_translate_russian,
        "telegram_folder_link": s.telegram_folder_link,
        "whatsapp_group_link": s.whatsapp_group_link,
        "whatsapp_group_keywords": s.whatsapp_group_keywords,
        "custom_boost_keywords": s.custom_boost_keywords,
    }


@app.put("/api/settings")
def update_settings(payload: SettingsUpdatePayload, db: Session = Depends(get_db)):
    s = db.query(UserSettings).filter(UserSettings.id == 1).first()
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(s, field, val)
    db.commit()
    db.refresh(s)
    return get_settings(db)
