"""SQLAlchemy database models and session setup for Manuza Works."""

import os
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./manuza_works.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def utcnow():
    return datetime.now(timezone.utc)


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    external_id = Column(String(255), unique=True, index=True, nullable=False)
    source = Column(String(64), index=True, nullable=False)  # reliefweb, remotive, telegram, whatsapp, etc.
    source_channel = Column(String(128), nullable=True)       # e.g. Telegram channel or WhatsApp group name

    title = Column(String(512), nullable=False)
    title_original = Column(String(512), nullable=True)
    company = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)
    url = Column(String(1024), nullable=True)

    description = Column(Text, nullable=False)
    description_original = Column(Text, nullable=True)
    original_language = Column(String(16), default="en")      # en, ru, fr, etc.
    was_translated = Column(Boolean, default=False)

    is_remote = Column(Boolean, default=True)
    english_friendly = Column(Boolean, default=True)
    category = Column(String(64), default="GIS & IT")         # GIS & EO, M&E & NGO, Full-Stack & Data, Hybrid
    salary = Column(String(128), nullable=True)

    match_score = Column(Float, default=0.0, index=True)      # 0 - 100
    matched_skills = Column(Text, default="")                 # comma-separated matched keywords
    match_summary = Column(String(512), default="")

    status = Column(String(32), default="new", index=True)    # new, saved, applied, dismissed
    notified = Column(Boolean, default=False)
    published_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class DeviceToken(Base):
    __tablename__ = "device_tokens"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String(512), unique=True, nullable=False)
    platform = Column(String(32), default="android")          # android, web, ios
    created_at = Column(DateTime(timezone=True), default=utcnow)


class UserSettings(Base):
    __tablename__ = "user_settings"

    id = Column(Integer, primary_key=True, default=1)
    notify_threshold = Column(Integer, default=65)
    only_remote = Column(Boolean, default=True)
    auto_translate_russian = Column(Boolean, default=True)
    telegram_folder_link = Column(String(512), default="https://t.me/addlist/UN5EE-qR30cyMDFk")
    whatsapp_group_link = Column(
        String(512),
        default="https://chat.whatsapp.com/KsJdYGyCu6t07o6M0CAPDZ?s=cl&p=a&iam=2",
    )
    whatsapp_group_keywords = Column(String(512), default="Jobs,Remote,GIS,Vacancies,Consultancy")
    custom_boost_keywords = Column(
        Text,
        default="GIS,PostGIS,QGIS,ArcGIS,Remote Sensing,Earth Observation,M&E,MEAL,Python,FastAPI,React,Leaflet,Data Platform,Conservation",
    )
    updated_at = Column(DateTime(timezone=True), default=utcnow)


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if not db.query(UserSettings).filter(UserSettings.id == 1).first():
            db.add(UserSettings(id=1))
            db.commit()
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
