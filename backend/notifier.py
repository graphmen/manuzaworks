"""Firebase Cloud Messaging (FCM) push notification dispatcher for Manuza Works."""

import os
from typing import List
from sqlalchemy.orm import Session

from database import DeviceToken, Job

_FIREBASE_READY = False


def init_firebase() -> bool:
    global _FIREBASE_READY
    if _FIREBASE_READY:
        return True
    cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "").strip()
    if not cred_path or not os.path.exists(cred_path):
        return False
    try:
        import firebase_admin
        from firebase_admin import credentials

        if not firebase_admin._apps:
            cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred)
        _FIREBASE_READY = True
        return True
    except Exception:
        return False


def send_job_push(db: Session, job: Job) -> int:
    """Send a push notification to all registered Manuza Works mobile/web devices."""
    tokens: List[str] = [d.token for d in db.query(DeviceToken).all()]
    if not tokens:
        return 0
    if not init_firebase():
        return 0

    try:
        from firebase_admin import messaging

        badge = f"{int(round(job.match_score))}% Match"
        lang_tag = " [RU→EN]" if job.was_translated else ""
        title = f"Manuza Works · {badge}{lang_tag}"
        body = f"{job.title} — {job.company or job.source.title()}"

        msg = messaging.MulticastMessage(
            notification=messaging.Notification(title=title, body=body[:180]),
            data={
                "job_id": str(job.id),
                "source": job.source,
                "url": job.url or "",
                "score": str(job.match_score),
            },
            tokens=tokens,
        )
        resp = messaging.send_each_for_multicast(msg)
        return resp.success_count
    except Exception:
        return 0
