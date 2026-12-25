/**
 * 100% Firebase Firestore-native data layer for Manuza Works (Web + Android APK).
 * Zero PC server required — reads/writes directly to Cloud Firestore (manuza-works-2026),
 * with built-in serverless Russian -> English translation and GIS/M&E/IT match scoring.
 */

import {
  collection,
  doc,
  getDoc,
  getDocs,
  limit,
  orderBy,
  query,
  setDoc,
  updateDoc,
} from 'firebase/firestore';
import { db } from './firebase';

export interface JobItem {
  id: string;
  external_id: string;
  source: string;
  source_channel: string;
  post_id?: string | null;
  title: string;
  title_original: string | null;
  company: string;
  location: string;
  url: string | null;
  web_preview_url?: string | null;
  apply_url?: string | null;
  contacts?: string[];
  description: string;
  description_original: string | null;
  original_language: string;
  was_translated: boolean;
  is_remote: boolean;
  english_friendly: boolean;
  category: string;
  salary: string | null;
  match_score: number;
  matched_skills: string[];
  match_summary: string;
  status: 'new' | 'saved' | 'applied' | 'dismissed';
  notified: boolean;
  published_at: string | null;
}

export interface StatsResponse {
  total_jobs: number;
  high_matches: number;
  translated_count: number;
  saved_count: number;
  applied_count: number;
  notify_threshold: number;
  by_source: Record<string, number>;
}

export interface UserSettings {
  notify_threshold: number;
  only_remote: boolean;
  auto_translate_russian: boolean;
  telegram_folder_link: string;
  whatsapp_group_link: string;
  whatsapp_group_keywords: string;
  custom_boost_keywords: string;
}

const DEFAULT_SETTINGS: UserSettings = {
  notify_threshold: 65,
  only_remote: true,
  auto_translate_russian: true,
  telegram_folder_link: 'https://t.me/addlist/UN5EE-qR30cyMDFk',
  whatsapp_group_link: 'https://chat.whatsapp.com/KsJdYGyCu6t07o6M0CAPDZ?s=cl&p=a&iam=2',
  whatsapp_group_keywords: 'Jobs,Remote,GIS,Vacancies,Consultancy',
  custom_boost_keywords:
    'GIS,PostGIS,QGIS,ArcGIS,Remote Sensing,Earth Observation,M&E,MEAL,Python,FastAPI,React,Leaflet,Data Platform,Conservation',
};

const SKILL_CLUSTERS: Record<string, { weight: number; keywords: string[] }> = {
  'GIS & Earth Observation': {
    weight: 18,
    keywords: [
      'gis', 'geospatial', 'postgis', 'qgis', 'arcgis', 'earth observation',
      'remote sensing', 'satellite', 'geopandas', 'leaflet', 'mapbox',
      'openlayers', 'geoserver', 'spatial analysis', 'cartography', 'qfield',
      'geojson', 'geotiff', 'web gis', 'geoinformatics',
    ],
  },
  'M&E, NGO & Conservation Data': {
    weight: 16,
    keywords: [
      'monitoring and evaluation', 'm&e', 'meal', 'information management',
      'kobo', 'kobotoolbox', 'odk', 'conservation', 'wildlife', 'environmental',
      'climate', 'biodiversity', 'humanitarian', 'ngo', 'undp', 'fao',
      'indicator', 'dashboard', 'data governance', 'survey',
    ],
  },
  'Backend & Data Engineering': {
    weight: 15,
    keywords: [
      'python', 'fastapi', 'postgresql', 'sql', 'etl', 'data pipeline',
      'data engineer', 'data architect', 'data platform', 'pandas', 'rest api',
      'supabase', 'firebase', 'aws', 'docker', 'database', 'analytics',
      'data visualization', 'machine learning',
    ],
  },
  'Frontend & Mobile Apps': {
    weight: 12,
    keywords: [
      'react', 'typescript', 'javascript', 'next.js', 'vite', 'full stack',
      'full-stack', 'fullstack', 'web developer', 'software engineer',
      'mobile app', 'capacitor', 'pwa', 'offline', 'node.js', 'frontend',
    ],
  },
};

function scoreLocally(title: string, description: string, boostKeywords: string[]) {
  const combined = `${title} ${description}`.toLowerCase();
  const titleLower = title.toLowerCase();
  let total = 0;
  const matched: string[] = [];
  const clusterScores: Record<string, number> = {};

  for (const [cname, cfg] of Object.entries(SKILL_CLUSTERS)) {
    const hits = cfg.keywords.filter((kw) =>
      kw.length <= 4 && /^[a-z0-9]+$/.test(kw)
        ? new RegExp(`\\b${kw}\\b`, 'i').test(combined)
        : combined.includes(kw)
    );
    const titleHits = cfg.keywords.filter((kw) => titleLower.includes(kw));
    if (hits.length > 0) {
      const base = Math.min(cfg.weight * 2.2, hits.length * (cfg.weight * 0.55) + titleHits.length * 7.5);
      clusterScores[cname] = base;
      total += base;
      matched.push(...hits);
    }
  }

  const active = Object.entries(clusterScores).filter(([, s]) => s >= 8).map(([c]) => c);
  if (active.length >= 2) total += 12;
  if (active.length >= 3) total += 8;

  for (const bk of boostKeywords) {
    const clean = bk.trim().toLowerCase();
    if (clean && combined.includes(clean)) {
      total += 2.5;
      matched.push(clean);
    }
  }

  const isRemote = /remote|work from home|wfh|worldwide|anywhere|home-based|удален|удалён/i.test(combined);
  if (isRemote) total += 10;

  const uniqueSkills = Array.from(new Set(matched)).slice(0, 12);
  const category =
    active.length >= 2 && active.includes('GIS & Earth Observation')
      ? 'GIS + Tech Hybrid'
      : Object.entries(clusterScores).sort((a, b) => b[1] - a[1])[0]?.[0] || 'General IT / Remote';

  return {
    score: Math.round(Math.max(0, Math.min(99, total)) * 10) / 10,
    isRemote,
    category,
    matchedSkills: uniqueSkills,
    summary: uniqueSkills.length ? `Matches: ${uniqueSkills.slice(0, 6).join(', ')}` : 'General remote listing',
  };
}

async function translateRuToEn(text: string): Promise<{ text: string; translated: boolean }> {
  const cyrillic = (text.match(/[\u0400-\u04FF]/g) || []).length;
  if (cyrillic < 5) return { text, translated: false };

  const chunks: string[] = [];
  for (let i = 0; i < text.length; i += 450) {
    chunks.push(text.slice(i, i + 450));
  }
  const out: string[] = [];
  let anyOk = false;
  for (const ch of chunks) {
    try {
      const resp = await fetch(
        `https://api.mymemory.translated.net/get?q=${encodeURIComponent(ch)}&langpair=ru|en`
      );
      const data = await resp.json();
      const tr = data?.responseData?.translatedText;
      if (tr && typeof tr === 'string') {
        out.push(tr);
        anyOk = true;
      } else {
        out.push(ch);
      }
    } catch {
      out.push(ch);
    }
  }
  return { text: out.join(' '), translated: anyOk };
}

function docIdFromExternal(extId: string): string {
  return extId.replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 120);
}

export async function fetchSettings(): Promise<UserSettings> {
  const ref = doc(db, 'settings', 'default');
  const snap = await getDoc(ref);
  if (!snap.exists()) {
    await setDoc(ref, DEFAULT_SETTINGS);
    return DEFAULT_SETTINGS;
  }
  return { ...DEFAULT_SETTINGS, ...(snap.data() as Partial<UserSettings>) };
}

export async function saveSettings(payload: Partial<UserSettings>): Promise<UserSettings> {
  const ref = doc(db, 'settings', 'default');
  const current = await fetchSettings();
  const next = { ...current, ...payload };
  await setDoc(ref, next, { merge: true });
  return next;
}

async function getAllJobsRaw(): Promise<JobItem[]> {
  const q = query(collection(db, 'jobs'), orderBy('match_score', 'desc'), limit(1000));
  const snap = await getDocs(q);
  return snap.docs.map((d) => ({ id: d.id, ...(d.data() as Omit<JobItem, 'id'>) }));
}

export async function fetchStats(): Promise<StatsResponse> {
  const [settings, all] = await Promise.all([fetchSettings(), getAllJobsRaw()]);
  const by_source: Record<string, number> = {};
  for (const j of all) {
    by_source[j.source] = (by_source[j.source] || 0) + 1;
  }
  return {
    total_jobs: all.length,
    high_matches: all.filter((j) => j.match_score >= settings.notify_threshold && j.status !== 'dismissed').length,
    translated_count: all.filter((j) => j.was_translated).length,
    saved_count: all.filter((j) => j.status === 'saved').length,
    applied_count: all.filter((j) => j.status === 'applied').length,
    notify_threshold: settings.notify_threshold,
    by_source,
  };
}

export async function fetchJobs(params: {
  min_score?: number;
  source?: string;
  status?: string;
  only_remote?: boolean;
  only_translated?: boolean;
  q?: string;
}): Promise<JobItem[]> {
  let rows = await getAllJobsRaw();
  if (params.min_score && params.min_score > 0) {
    rows = rows.filter((j) => j.match_score >= params.min_score!);
  }
  if (params.source && params.source !== 'all') {
    rows = rows.filter((j) => j.source === params.source);
  }
  if (params.status && params.status !== 'all') {
    rows = rows.filter((j) => j.status === params.status);
  } else {
    rows = rows.filter((j) => j.status !== 'dismissed');
  }
  if (params.only_remote) {
    rows = rows.filter((j) => j.is_remote);
  }
  if (params.only_translated) {
    rows = rows.filter((j) => j.was_translated);
  }
  if (params.q && params.q.trim()) {
    const needle = params.q.trim().toLowerCase();
    rows = rows.filter(
      (j) =>
        j.title.toLowerCase().includes(needle) ||
        j.description.toLowerCase().includes(needle) ||
        j.company.toLowerCase().includes(needle)
    );
  }
  return rows;
}

export async function updateJobStatus(id: string, status: JobItem['status']): Promise<JobItem> {
  const ref = doc(db, 'jobs', id);
  await updateDoc(ref, { status });
  const snap = await getDoc(ref);
  return { id: snap.id, ...(snap.data() as Omit<JobItem, 'id'>) };
}

export async function ingestMessage(
  channelType: 'telegram' | 'whatsapp' | 'manual',
  payload: { channel_name: string; text: string; url?: string }
): Promise<JobItem> {
  const settings = await fetchSettings();
  const raw = payload.text.trim();
  const firstLine = raw.split(/\r?\n/).find((l) => l.trim())?.trim().slice(0, 140) || 'Shared Job Opportunity';
  const urlMatch = raw.match(/https?:\/\/[^\s]+/);
  const url = payload.url?.trim() || (urlMatch ? urlMatch[0] : null);

  const trTitle = settings.auto_translate_russian
    ? await translateRuToEn(firstLine)
    : { text: firstLine, translated: false };
  const trDesc = settings.auto_translate_russian
    ? await translateRuToEn(raw)
    : { text: raw, translated: false };
  const wasTranslated = trTitle.translated || trDesc.translated;

  const boost = settings.custom_boost_keywords.split(',');
  const match = scoreLocally(trTitle.text, trDesc.text, boost);

  const extId = `${channelType}_${Date.now()}`;
  const docId = docIdFromExternal(extId);
  const record: Omit<JobItem, 'id'> = {
    external_id: extId,
    source: channelType,
    source_channel: payload.channel_name || channelType,
    title: trTitle.text,
    title_original: wasTranslated ? firstLine : null,
    company: payload.channel_name || channelType,
    location: 'Remote',
    url,
    description: trDesc.text,
    description_original: wasTranslated ? raw : null,
    original_language: wasTranslated ? 'ru' : 'en',
    was_translated: wasTranslated,
    is_remote: match.isRemote,
    english_friendly: true,
    category: match.category,
    salary: null,
    match_score: match.score,
    matched_skills: match.matchedSkills,
    match_summary: match.summary,
    status: 'new',
    notified: false,
    published_at: new Date().toISOString(),
  };

  await setDoc(doc(db, 'jobs', docId), record);
  return { id: docId, ...record };
}

export async function triggerSync(): Promise<{ fetched: number; added: number; high_matches: number }> {
  // Direct serverless browser/mobile sync from CORS-enabled remote APIs (Remotive + Arbeitnow + Jobicy)
  const settings = await fetchSettings();
  const boost = settings.custom_boost_keywords.split(',');
  const existing = await getAllJobsRaw();
  const existingIds = new Set(existing.map((j) => j.id));

  const incoming: Omit<JobItem, 'id'>[] = [];
  const urls = [
    { src: 'remotive', url: 'https://remotive.com/api/remote-jobs?search=python&limit=15' },
    { src: 'remotive', url: 'https://remotive.com/api/remote-jobs?search=data&limit=15' },
    { src: 'remotive', url: 'https://remotive.com/api/remote-jobs?search=gis&limit=10' },
  ];

  for (const u of urls) {
    try {
      const r = await fetch(u.url);
      if (!r.ok) continue;
      const data = await r.json();
      for (const j of data.jobs || []) {
        const extId = `remotive_${j.id}`;
        const desc = String(j.description || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 2000);
        const match = scoreLocally(j.title || '', desc, boost);
        incoming.push({
          external_id: extId,
          source: 'remotive',
          source_channel: 'Remotive',
          title: j.title || 'Remote Role',
          title_original: null,
          company: j.company_name || 'Remote Company',
          location: j.candidate_required_location || 'Remote',
          url: j.url || null,
          description: desc,
          description_original: null,
          original_language: 'en',
          was_translated: false,
          is_remote: match.isRemote,
          english_friendly: true,
          category: match.category,
          salary: j.salary || null,
          match_score: match.score,
          matched_skills: match.matchedSkills,
          match_summary: match.summary,
          status: 'new',
          notified: false,
          published_at: j.publication_date || new Date().toISOString(),
        });
      }
    } catch {
      // Ignore individual source CORS/network issues
    }
  }

  let added = 0;
  let high_matches = 0;
  for (const rec of incoming) {
    const id = docIdFromExternal(rec.external_id);
    if (!existingIds.has(id)) {
      await setDoc(doc(db, 'jobs', id), rec);
      existingIds.add(id);
      added++;
      if (rec.match_score >= settings.notify_threshold) high_matches++;
    }
  }
  return { fetched: incoming.length, added, high_matches };
}

export async function registerDeviceToken(token: string, platform: string): Promise<void> {
  const id = docIdFromExternal(token);
  await setDoc(
    doc(db, 'devices', id),
    { token, platform, updated_at: new Date().toISOString() },
    { merge: true }
  );
}
