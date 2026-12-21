"""Profile-driven remote job scorer tailored to Manuel Ndebele's GIS, M&E, EO & Full-Stack IT expertise."""

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple


@dataclass
class MatchResult:
    score: float
    category: str
    is_remote: bool
    english_friendly: bool
    matched_skills: List[str]
    summary: str


# Weighted skill clusters calibrated directly to Manuel Ndebele's profile
SKILL_CLUSTERS = {
    "GIS & Earth Observation": {
        "weight": 18,
        "keywords": [
            "gis", "geospatial", "postgis", "qgis", "arcgis", "earth observation",
            "remote sensing", "satellite", "geopandas", "leaflet", "mapbox",
            "openlayers", "geoserver", "spatial analysis", "cartography", "lidar",
            "sentinel", "modis", "landsat", "qfield", "geodatabase", "shapefile",
            "geojson", "geotiff", "spatial data", "web gis", "geoinformatics",
        ],
    },
    "M&E, NGO & Conservation Data": {
        "weight": 16,
        "keywords": [
            "monitoring and evaluation", "m&e", "meal", "information management",
            "kobo", "kobotoolbox", "odk", "smart conservation", "conservation",
            "wildlife", "environmental", "climate", "land degradation", "redd+",
            "biodiversity", "humanitarian", "ngo", "undp", "unep", "fao", "wcs",
            "indicator", "dashboard", "data governance", "field data", "survey",
        ],
    },
    "Backend & Data Engineering": {
        "weight": 15,
        "keywords": [
            "python", "fastapi", "postgresql", "sql", "etl", "data pipeline",
            "data engineer", "data architect", "data platform", "pandas", "numpy",
            "rest api", "supabase", "firebase", "aws", "docker", "database",
            "analytics", "bi", "power bi", "data management", "data visualization",
            "data visualisation", "machine learning", "scikit-learn",
        ],
    },
    "Frontend & Mobile Apps": {
        "weight": 12,
        "keywords": [
            "react", "typescript", "javascript", "next.js", "nextjs", "vite",
            "full stack", "full-stack", "fullstack", "web developer", "software engineer",
            "mobile app", "capacitor", "pwa", "offline", "node.js", "frontend",
        ],
    },
}

REMOTE_POSITIVE = [
    "remote", "work from home", "wfh", "anywhere", "worldwide", "global",
    "home-based", "home based", "telecommute", "distributed", "remote-first",
    "remote friendly", "удаленно", "удалённо", "удаленная работа", "удалённая работа",
]

REMOTE_NEGATIVE = [
    "on-site only", "onsite only", "in-office only", "must relocate",
    "relocation required", "us citizens only", "security clearance required",
    "only in russia", "только в офисе", "строго в офисе",
]

RUSSIAN_REQUIRED_SIGNALS = [
    "native russian required", "fluent russian required", "russian citizenship",
    "только граждане рф", "обязательно знание русского",
]


def _find_hits(text_lower: str, keywords: List[str]) -> List[str]:
    hits = []
    for kw in keywords:
        # Word-boundary match for short tokens like 'gis', 'sql', 'bi', 'm&e', 'odk'
        if len(kw) <= 4 and kw.isalnum():
            if re.search(rf"\b{re.escape(kw)}\b", text_lower):
                hits.append(kw)
        else:
            if kw in text_lower:
                hits.append(kw)
    return hits


def score_job(
    title: str,
    description: str,
    location: str = "",
    original_language: str = "en",
    custom_boost: Optional[List[str]] = None,
) -> MatchResult:
    combined = f"{title} {location} {description}".lower()
    title_lower = title.lower()

    total_score = 0.0
    matched: List[str] = []
    cluster_scores = {}

    for cluster_name, cfg in SKILL_CLUSTERS.items():
        hits = _find_hits(combined, cfg["keywords"])
        title_hits = _find_hits(title_lower, cfg["keywords"])
        if hits:
            # Diminishing returns per cluster so a single buzzword-stuffed post doesn't saturate 100%
            base = min(cfg["weight"] * 2.2, len(hits) * (cfg["weight"] * 0.55) + len(title_hits) * 7.5)
            cluster_scores[cluster_name] = base
            total_score += base
            matched.extend(hits)

    # Cross-disciplinary synergy bonus (e.g., GIS + Python/React or M&E + GIS — Manuel's superpower!)
    active_clusters = [c for c, s in cluster_scores.items() if s >= 8]
    if len(active_clusters) >= 2:
        total_score += 12.0
    if len(active_clusters) >= 3:
        total_score += 8.0

    # Custom user boost keywords
    if custom_boost:
        boost_hits = _find_hits(combined, [k.strip().lower() for k in custom_boost if k.strip()])
        if boost_hits:
            total_score += min(10.0, len(boost_hits) * 2.5)
            matched.extend(boost_hits)

    # Remote detection
    has_remote_pos = any(sig in combined for sig in REMOTE_POSITIVE)
    has_remote_neg = any(sig in combined for sig in REMOTE_NEGATIVE)
    is_remote = has_remote_pos and not has_remote_neg
    if is_remote:
        total_score += 10.0
    elif has_remote_neg:
        total_score -= 25.0

    # English friendliness
    russian_only = any(sig in combined for sig in RUSSIAN_REQUIRED_SIGNALS)
    english_friendly = not russian_only
    if not english_friendly:
        total_score -= 18.0
    elif original_language == "en" or "english" in combined:
        total_score += 5.0

    # Clamp 0..99
    final_score = round(max(0.0, min(99.0, total_score)), 1)

    # Deduplicate matched skills preserving order
    seen = set()
    unique_skills = []
    for s in matched:
        if s not in seen:
            seen.add(s)
            unique_skills.append(s)

    # Pick dominant category
    if not cluster_scores:
        category = "General IT / Remote"
    else:
        top_cluster = max(cluster_scores.items(), key=lambda kv: kv[1])[0]
        if len(active_clusters) >= 2 and "GIS & Earth Observation" in active_clusters:
            category = "GIS + Tech Hybrid"
        else:
            category = top_cluster

    # Human-readable summary
    reasons = []
    if unique_skills:
        reasons.append("Matches: " + ", ".join(unique_skills[:6]))
    if is_remote:
        reasons.append("Remote-friendly")
    if original_language == "ru":
        reasons.append("Translated from Russian")
    if not english_friendly:
        reasons.append("May require fluent Russian")

    summary = " · ".join(reasons) if reasons else "Low keyword overlap with GIS / M&E / IT profile"
    return MatchResult(
        score=final_score,
        category=category,
        is_remote=is_remote,
        english_friendly=english_friendly,
        matched_skills=unique_skills[:12],
        summary=summary,
    )
