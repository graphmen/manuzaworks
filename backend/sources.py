"""Reputable global remote GIS, M&E, NGO, and IT job feed aggregators for Manuza Works."""

import hashlib
import html
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List
import feedparser
import httpx

HEADERS = {"User-Agent": "ManuzaWorks/1.0 (+https://www.flotech.co.zw/)"}
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_html(raw: str, max_len: int = 2400) -> str:
    if not raw:
        return ""
    text = _TAG_RE.sub(" ", raw)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len]


def _hash_id(prefix: str, unique_str: str) -> str:
    return f"{prefix}:{hashlib.sha256(unique_str.encode('utf-8', errors='ignore')).hexdigest()[:20]}"


def _parse_iso(val: str) -> datetime:
    if not val:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except Exception:
        return datetime.now(timezone.utc)


async def fetch_reliefweb(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Official ReliefWeb v1 API — premier source for UN/NGO remote GIS, M&E & Information Management jobs."""
    url = "https://api.reliefweb.int/v1/jobs?appname=manuza-works"
    payload = {
        "query": {
            "value": "GIS OR geospatial OR \"Monitoring and Evaluation\" OR \"Information Management\" OR \"Remote Sensing\" OR \"Data\" OR Python",
            "fields": ["title", "body"],
        },
        "limit": 35,
        "sort": ["date.created:desc"],
        "fields": {
            "include": ["id", "title", "url", "date.created", "source.name", "country.name", "body", "type.name"]
        },
    }
    items = []
    try:
        r = await client.post(url, json=payload, headers=HEADERS, timeout=20.0)
        r.raise_for_status()
        data = r.json().get("data", [])
        for row in data:
            f = row.get("fields", {})
            sources = f.get("source") or []
            company = sources[0].get("name") if sources else "International NGO / UN"
            countries = [c.get("name", "") for c in (f.get("country") or [])]
            loc = ", ".join(countries[:3]) if countries else "Remote / Global"
            items.append(
                {
                    "external_id": f"reliefweb:{row.get('id')}",
                    "source": "reliefweb",
                    "source_channel": "ReliefWeb (UN & NGO)",
                    "title": f.get("title", "Untitled Role"),
                    "company": company,
                    "location": loc,
                    "url": f.get("url", ""),
                    "description": _clean_html(f.get("body", "")),
                    "salary": None,
                    "published_at": _parse_iso((f.get("date") or {}).get("created", "")),
                }
            )
    except Exception:
        pass
    return items


async def fetch_remotive(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Official Remotive public API — curated worldwide remote software, data & GIS-adjacent roles."""
    items = []
    for search in ("gis", "python", "data", "react"):
        try:
            r = await client.get(
                f"https://remotive.com/api/remote-jobs?search={search}&limit=15",
                headers=HEADERS,
                timeout=15.0,
            )
            r.raise_for_status()
            for j in r.json().get("jobs", []):
                items.append(
                    {
                        "external_id": f"remotive:{j.get('id')}",
                        "source": "remotive",
                        "source_channel": "Remotive",
                        "title": j.get("title", ""),
                        "company": j.get("company_name", ""),
                        "location": j.get("candidate_required_location", "Remote"),
                        "url": j.get("url", ""),
                        "description": _clean_html(j.get("description", "")),
                        "salary": j.get("salary") or None,
                        "published_at": _parse_iso(j.get("publication_date", "")),
                    }
                )
        except Exception:
            continue
    return items


async def fetch_remoteok(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Official RemoteOK public JSON feed — global remote engineering & data roles."""
    items = []
    try:
        r = await client.get("https://remoteok.com/api", headers=HEADERS, timeout=18.0)
        r.raise_for_status()
        rows = r.json()
        for j in rows[1:45]:
            if not isinstance(j, dict) or not j.get("position"):
                continue
            tags = " ".join(j.get("tags") or [])
            desc = f"{tags}. {_clean_html(j.get('description', ''))}"
            sal_min, sal_max = j.get("salary_min"), j.get("salary_max")
            salary = f"${sal_min:,}–${sal_max:,}" if sal_min and sal_max else None
            items.append(
                {
                    "external_id": f"remoteok:{j.get('id')}",
                    "source": "remoteok",
                    "source_channel": "RemoteOK",
                    "title": j.get("position", ""),
                    "company": j.get("company", ""),
                    "location": j.get("location") or "Worldwide Remote",
                    "url": j.get("url", ""),
                    "description": desc,
                    "salary": salary,
                    "published_at": _parse_iso(j.get("date", "")),
                }
            )
    except Exception:
        pass
    return items


async def fetch_jobicy(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Official Jobicy remote jobs API — remote engineering, data science & analytics."""
    items = []
    for tag in ("python", "data", "gis", "react"):
        try:
            r = await client.get(
                f"https://jobicy.com/api/v2/remote-jobs?count=15&tag={tag}",
                headers=HEADERS,
                timeout=15.0,
            )
            r.raise_for_status()
            for j in r.json().get("jobs", []):
                items.append(
                    {
                        "external_id": f"jobicy:{j.get('id')}",
                        "source": "jobicy",
                        "source_channel": "Jobicy",
                        "title": html.unescape(j.get("jobTitle", "")),
                        "company": html.unescape(j.get("companyName", "")),
                        "location": j.get("jobGeo") or "Remote",
                        "url": j.get("url", ""),
                        "description": _clean_html(j.get("jobDescription") or j.get("jobExcerpt", "")),
                        "salary": None,
                        "published_at": _parse_iso(j.get("pubDate", "")),
                    }
                )
        except Exception:
            continue
    return items


async def fetch_arbeitnow(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Official Arbeitnow public API — Europe & global remote tech jobs."""
    items = []
    try:
        r = await client.get("https://www.arbeitnow.com/api/job-board-api", headers=HEADERS, timeout=15.0)
        r.raise_for_status()
        for j in r.json().get("data", [])[:35]:
            if not j.get("remote"):
                continue
            tags = " ".join(j.get("tags") or [])
            items.append(
                {
                    "external_id": f"arbeitnow:{j.get('slug')}",
                    "source": "arbeitnow",
                    "source_channel": "Arbeitnow",
                    "title": j.get("title", ""),
                    "company": j.get("company_name", ""),
                    "location": f"Remote ({j.get('location', 'Global')})",
                    "url": j.get("url", ""),
                    "description": f"{tags}. {_clean_html(j.get('description', ''))}",
                    "salary": None,
                    "published_at": datetime.fromtimestamp(j.get("created_at", 0), tz=timezone.utc)
                    if j.get("created_at")
                    else datetime.now(timezone.utc),
                }
            )
    except Exception:
        pass
    return items


async def fetch_wwr_rss(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """We Work Remotely official RSS feeds (Programming & Data)."""
    feeds = [
        ("We Work Remotely · Programming", "https://weworkremotely.com/categories/remote-programming-jobs.rss"),
        ("We Work Remotely · Full-Stack", "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss"),
    ]
    items = []
    for channel, feed_url in feeds:
        try:
            r = await client.get(feed_url, headers=HEADERS, timeout=15.0)
            r.raise_for_status()
            parsed = feedparser.parse(r.text)
            for e in parsed.entries[:20]:
                raw_title = e.get("title", "")
                company, title = (raw_title.split(":", 1) + [""])[:2] if ":" in raw_title else ("", raw_title)
                items.append(
                    {
                        "external_id": _hash_id("wwr", e.get("link", raw_title)),
                        "source": "weworkremotely",
                        "source_channel": channel,
                        "title": title.strip() or raw_title.strip(),
                        "company": company.strip(),
                        "location": "Worldwide Remote",
                        "url": e.get("link", ""),
                        "description": _clean_html(e.get("summary", "")),
                        "salary": None,
                        "published_at": datetime.now(timezone.utc),
                    }
                )
        except Exception:
            continue
    return items


async def _get_hh_token(client: httpx.AsyncClient) -> str:
    """Return HH_ACCESS_TOKEN if set, otherwise exchange HH_CLIENT_ID + HH_CLIENT_SECRET for an app token."""
    direct = os.getenv("HH_ACCESS_TOKEN", "").strip()
    if direct:
        return direct
    cid = os.getenv("HH_CLIENT_ID", "").strip()
    csec = os.getenv("HH_CLIENT_SECRET", "").strip()
    if not (cid and csec):
        print("hh.ru skipped: neither HH_ACCESS_TOKEN nor HH_CLIENT_ID/HH_CLIENT_SECRET is set.")
        return ""
    for token_url in ("https://api.hh.ru/token", "https://hh.ru/oauth/token"):
        try:
            r = await client.post(
                token_url,
                data={"grant_type": "client_credentials", "client_id": cid, "client_secret": csec},
                headers={
                    "HH-User-Agent": "ManuzaWorks/1.0 (manuza3993@gmail.com)",
                    "User-Agent": "ManuzaWorks/1.0 (manuza3993@gmail.com)",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                timeout=15.0,
            )
            if r.status_code == 200:
                tok = r.json().get("access_token", "").strip()
                if tok:
                    print(f"hh.ru OAuth token obtained via {token_url}")
                    return tok
            else:
                print(f"hh.ru token attempt ({token_url}) HTTP {r.status_code}: {r.text[:160]}")
        except Exception as exc:
            print(f"hh.ru token error ({token_url}): {exc}")
    return ""


async def fetch_hh_ru(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Official HeadHunter (hh.ru) API — remote GIS, Python, Data & React roles."""
    token = await _get_hh_token(client)
    if not token:
        return []

    hh_headers = {
        "HH-User-Agent": "ManuzaWorks/1.0 (manuza3993@gmail.com)",
        "User-Agent": "ManuzaWorks/1.0 (manuza3993@gmail.com)",
        "Authorization": f"Bearer {token}",
    }
    queries = [
        "GIS OR QGIS OR PostGIS OR ГИС",
        "Python FastAPI PostgreSQL",
        "React TypeScript",
        "Data Analyst Python SQL",
    ]
    items: List[Dict[str, Any]] = []
    for q in queries:
        try:
            r = await client.get(
                "https://api.hh.ru/vacancies",
                params={"text": q, "schedule": "remote", "per_page": 15, "order_by": "publication_time"},
                headers=hh_headers,
                timeout=15.0,
            )
            if r.status_code != 200:
                print(f"hh.ru search '{q}' HTTP {r.status_code}: {r.text[:160]}")
                continue
            for v in r.json().get("items", []):
                sal = v.get("salary")
                salary_str = None
                if isinstance(sal, dict):
                    s_from, s_to, cur = sal.get("from"), sal.get("to"), sal.get("currency", "")
                    if s_from and s_to:
                        salary_str = f"{s_from:,}–{s_to:,} {cur}"
                    elif s_from:
                        salary_str = f"from {s_from:,} {cur}"
                    elif s_to:
                        salary_str = f"up to {s_to:,} {cur}"
                snip = v.get("snippet") or {}
                desc = _clean_html(f"{snip.get('requirement') or ''} {snip.get('responsibility') or ''}")
                items.append(
                    {
                        "external_id": f"hh:{v.get('id')}",
                        "source": "hh_ru",
                        "source_channel": "HeadHunter (hh.ru)",
                        "title": v.get("name", ""),
                        "company": (v.get("employer") or {}).get("name", "hh.ru Employer"),
                        "location": f"Remote ({(v.get('area') or {}).get('name', 'Russia/CIS')})",
                        "url": v.get("alternate_url", ""),
                        "description": desc or v.get("name", ""),
                        "salary": salary_str,
                        "published_at": _parse_iso(v.get("published_at", "")),
                    }
                )
        except Exception as exc:
            print(f"hh.ru search error '{q}': {exc}")
            continue
    print(f"Fetched {len(items)} remote vacancies from HeadHunter (hh.ru).")
    return items


async def fetch_all_reputable_sources() -> List[Dict[str, Any]]:
    """Concurrently fetch all reputable remote GIS, M&E, NGO, and IT sources."""
    import asyncio

    async with httpx.AsyncClient(follow_redirects=True) as client:
        results = await asyncio.gather(
            fetch_reliefweb(client),
            fetch_remotive(client),
            fetch_remoteok(client),
            fetch_jobicy(client),
            fetch_arbeitnow(client),
            fetch_wwr_rss(client),
            fetch_hh_ru(client),
            return_exceptions=True,
        )

    combined: List[Dict[str, Any]] = []
    seen = set()
    for res in results:
        if isinstance(res, list):
            for item in res:
                eid = item["external_id"]
                if eid not in seen:
                    seen.add(eid)
                    combined.append(item)
    return combined
