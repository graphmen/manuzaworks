import React, { useEffect, useState, useCallback, useMemo } from 'react';
import {
  Bell,
  Bookmark,
  Briefcase,
  CheckCircle2,
  ChevronRight,
  Clock,
  Copy,
  ExternalLink,
  Globe,
  Languages,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  Settings as SettingsIcon,
  SlidersHorizontal,
  Trash2,
  X,
} from 'lucide-react';
import {
  fetchJobs,
  fetchSettings,
  fetchStats,
  ingestMessage,
  JobItem,
  saveSettings,
  StatsResponse,
  triggerSync,
  updateJobStatus,
  UserSettings,
} from './api';
import { initMobilePush } from './mobileBridge';

type Tab = 'feed' | 'saved' | 'applied' | 'capture' | 'settings';

const SOURCE_LABELS: Record<string, string> = {
  all: 'All Sources',
  reliefweb: 'ReliefWeb (UN/NGO)',
  telegram: 'Telegram Folder',
  hh_ru: 'HeadHunter (hh.ru)',
  whatsapp: 'WhatsApp Group',
  remotive: 'Remotive',
  remoteok: 'RemoteOK',
  jobicy: 'Jobicy',
  arbeitnow: 'Arbeitnow',
  weworkremotely: 'We Work Remotely',
  manual: 'Direct Paste',
};

const SAMPLE_RUSSIAN_JOB = `Удаленная работа: GIS / Python Разработчик (PostGIS, QGIS, FastAPI, React)
Ищем опытного специалиста по ГИС и веб-разработке для международного экологического проекта (мониторинг и оценка, картография, спутниковые данные).
Стек: Python, FastAPI, PostgreSQL/PostGIS, QGIS, React, Leaflet.
Полностью удаленно, гибкий график, общение на английском языке.
Подробнее: https://t.me/addlist/UN5EE-qR30cyMDFk`;

function matchBadgeClasses(score: number) {
  if (score >= 75) return 'bg-[#ECF4EE] text-[#14532D] border-[#BFD9C6]';
  if (score >= 55) return 'bg-[#FEF8E1] text-[#7A5A06] border-[#F1D77A]';
  return 'bg-[#EFEBE1] text-slate-700 border-[#E2DDD1]';
}

function BrandLogo({ size = 34 }: { size?: number }) {
  const [imgErr, setImgErr] = useState(false);
  return (
    <img
      src={imgErr ? '/icon.svg' : '/icon-512.png'}
      onError={() => setImgErr(true)}
      alt="Manuza Works"
      width={size}
      height={size}
      className="rounded-lg border border-[#E2DDD1] object-cover shrink-0"
      style={{ width: size, height: size }}
    />
  );
}

function formatPostDate(iso: string | null) {
  if (!iso) return 'Recent';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 'Recent';
  return d.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function getWebPreviewUrl(job: JobItem): string | null {
  if (job.web_preview_url) return job.web_preview_url;
  if (job.source === 'telegram' && job.url) {
    const m = job.url.match(/^https?:\/\/t\.me\/([A-Za-z0-9_]+)\/(\d+)/);
    if (m) return `https://t.me/s/${m[1]}/${m[2]}`;
  }
  return null;
}

function getBestApplyUrl(job: JobItem): string | null {
  if (job.apply_url) return job.apply_url;
  return getWebPreviewUrl(job) || job.url;
}

export default function App() {
  const [tab, setTab] = useState<Tab>('feed');
  const [jobs, setJobs] = useState<JobItem[]>([]);
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [settings, setSettings] = useState<UserSettings | null>(null);

  const [selectedJob, setSelectedJob] = useState<JobItem | null>(null);
  const [showOriginalInDrawer, setShowOriginalInDrawer] = useState(false);

  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  // Filters
  const [searchQ, setSearchQ] = useState('');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [minScore, setMinScore] = useState(40);
  const [onlyRemote, setOnlyRemote] = useState(true);
  const [onlyTranslated, setOnlyTranslated] = useState(false);

  // Quick Capture / Translator
  const [captureChannel, setCaptureChannel] = useState<'whatsapp' | 'telegram' | 'manual'>('telegram');
  const [captureGroup, setCaptureGroup] = useState('Telegram Remote Jobs Folder');
  const [captureText, setCaptureText] = useState('');
  const [capturing, setCapturing] = useState(false);

  // Boost keywords
  const [newKeyword, setNewKeyword] = useState('');

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 4000);
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const statusParam = tab === 'saved' ? 'saved' : tab === 'applied' ? 'applied' : undefined;
      const isFeed = tab === 'feed';
      const [st, jb, cfg] = await Promise.all([
        fetchStats(),
        fetchJobs({
          min_score: isFeed ? minScore : 0,
          source: isFeed ? sourceFilter : 'all',
          status: statusParam,
          only_remote: isFeed ? onlyRemote : false,
          only_translated: isFeed ? onlyTranslated : false,
          q: searchQ || undefined,
        }),
        fetchSettings(),
      ]);
      setStats(st);
      setJobs(jb);
      setSettings(cfg);
    } catch {
      showToast('Backend offline — start FastAPI on port 8000.');
    } finally {
      setLoading(false);
    }
  }, [tab, minScore, sourceFilter, onlyRemote, onlyTranslated, searchQ, showToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    initMobilePush((title, body) => {
      showToast(`${title}: ${body}`);
      loadData();
    });
  }, [loadData, showToast]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const res = await triggerSync();
      showToast(`Sync complete: ${res.fetched} checked, ${res.added} new, ${res.high_matches} strong matches.`);
      await loadData();
    } catch {
      showToast('Sync failed — verify FastAPI backend is running.');
    } finally {
      setSyncing(false);
    }
  };

  const handleStatus = async (id: string, status: JobItem['status']) => {
    try {
      const updated = await updateJobStatus(id, status);
      setJobs((prev) =>
        status === 'dismissed'
          ? prev.filter((j) => j.id !== id)
          : prev.map((j) => (j.id === id ? updated : j))
      );
      if (selectedJob?.id === id) {
        if (status === 'dismissed') setSelectedJob(null);
        else setSelectedJob(updated);
      }
      const st = await fetchStats();
      setStats(st);
    } catch {
      showToast('Could not update job status.');
    }
  };

  const handleCaptureSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (captureText.trim().length < 15) {
      showToast('Please paste a job description (at least 15 characters).');
      return;
    }
    setCapturing(true);
    try {
      const job = await ingestMessage(captureChannel, {
        channel_name: captureGroup || 'Direct Share',
        text: captureText,
      });
      setCaptureText('');
      showToast(`${job.was_translated ? 'Translated RU to EN · ' : ''}Scored ${Math.round(job.match_score)}% match.`);
      setTab('feed');
      setMinScore(0);
      setSelectedJob(job);
      setShowOriginalInDrawer(false);
      await loadData();
    } catch {
      showToast('Failed to process message.');
    } finally {
      setCapturing(false);
    }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    try {
      const updated = await saveSettings(settings);
      setSettings(updated);
      showToast('Settings saved.');
    } catch {
      showToast('Failed to save settings.');
    }
  };

  const keywordList = useMemo(
    () =>
      (settings?.custom_boost_keywords || '')
        .split(',')
        .map((k) => k.trim())
        .filter(Boolean),
    [settings?.custom_boost_keywords]
  );

  const addKeyword = () => {
    const clean = newKeyword.trim();
    if (!clean || !settings) return;
    if (!keywordList.map((k) => k.toLowerCase()).includes(clean.toLowerCase())) {
      setSettings({ ...settings, custom_boost_keywords: [...keywordList, clean].join(', ') });
    }
    setNewKeyword('');
  };

  const removeKeyword = (kw: string) => {
    if (!settings) return;
    setSettings({
      ...settings,
      custom_boost_keywords: keywordList.filter((k) => k !== kw).join(', '),
    });
  };

  const navItems: { id: Tab; label: string; icon: React.ComponentType<{ className?: string }>; count?: number }[] = [
    { id: 'feed', label: 'Jobs Feed', icon: Briefcase, count: stats?.high_matches },
    { id: 'saved', label: 'Saved', icon: Bookmark, count: stats?.saved_count },
    { id: 'applied', label: 'Applied', icon: CheckCircle2, count: stats?.applied_count },
    { id: 'capture', label: 'Translate', icon: Languages },
    { id: 'settings', label: 'Sources', icon: SettingsIcon },
  ];

  const sourcePills = useMemo(() => {
    const counts = stats?.by_source || {};
    const keys = ['all', 'reliefweb', 'telegram', 'hh_ru', 'whatsapp', 'remotive', 'remoteok', 'jobicy', 'weworkremotely', 'arbeitnow'];
    return keys.map((k) => ({
      key: k,
      label: SOURCE_LABELS[k] || k,
      count: k === 'all' ? stats?.total_jobs || 0 : counts[k] || 0,
    }));
  }, [stats]);

  const hasCyrillicPreview = /[\u0400-\u04FF]/.test(captureText);

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#FAF8F3] text-[#142219]">
      {/* DESKTOP SIDEBAR — Clean White Enterprise Shell */}
      <aside className="hidden md:flex md:flex-col md:w-64 shrink-0 border-r border-[#E2DDD1] bg-white sticky top-0 h-screen p-5 justify-between">
        <div className="space-y-6">
          <div className="flex items-center gap-3">
            <BrandLogo size={36} />
            <div>
              <h1 className="text-base font-bold text-[#142219] leading-tight">Manuza Works</h1>
              <p className="text-xs text-[#9A4A1E] font-medium">Remote GIS & IT Jobs</p>
            </div>
          </div>

          <button
            onClick={handleSync}
            disabled={syncing}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-[#14532D] hover:bg-[#0D381E] disabled:opacity-60 text-xs font-semibold text-white transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
            {syncing ? 'Syncing Jobs...' : 'Sync Live Jobs'}
          </button>

          <nav className="space-y-1">
            {navItems.map(({ id, label, icon: Icon, count }) => {
              const active = tab === id;
              return (
                <button
                  key={id}
                  onClick={() => setTab(id)}
                  className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                    active
                      ? 'bg-[#14532D] text-white'
                      : 'text-slate-600 hover:bg-[#F3F0E8] hover:text-[#142219]'
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className={`w-4 h-4 ${active ? 'text-white' : 'text-slate-500'}`} />
                    {label}
                  </span>
                  {typeof count === 'number' && count > 0 && (
                    <span
                      className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
                        active ? 'bg-white text-[#14532D]' : 'bg-[#EFEBE1] text-slate-700'
                      }`}
                    >
                      {count}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="rounded-lg bg-[#F3F0E8] border border-[#E2DDD1] p-3.5 space-y-1">
          <div className="text-xs font-semibold text-[#142219]">Manuel Ndebele</div>
          <p className="text-[11px] text-slate-600 leading-snug">
            GIS Architect · M&E · PostGIS · Python · React
          </p>
          <p className="text-[11px] text-slate-500">flotech.co.zw</p>
        </div>
      </aside>

      {/* MOBILE TOP BAR */}
      <header className="md:hidden sticky top-0 z-30 bg-white border-b border-[#E2DDD1] px-4 py-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <BrandLogo size={32} />
            <div>
              <h1 className="text-sm font-bold text-[#142219] leading-tight">Manuza Works</h1>
              <p className="text-[11px] text-slate-500">Remote GIS & IT Jobs</p>
            </div>
          </div>
          <button
            onClick={handleSync}
            disabled={syncing}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#14532D] hover:bg-[#0D381E] text-xs font-semibold text-white disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
            {syncing ? 'Syncing' : 'Sync'}
          </button>
        </div>
      </header>

      {/* TOAST */}
      {toast && (
        <div className="fixed top-4 right-4 z-50 max-w-sm bg-[#142219] text-white px-4 py-3 rounded-lg shadow-lg text-xs font-medium flex items-center gap-2.5">
          <Bell className="w-4 h-4 text-white shrink-0" />
          <span>{toast}</span>
        </div>
      )}

      {/* MAIN CONTENT */}
      <main className="flex-1 min-w-0 px-4 sm:px-6 lg:px-8 py-6 pb-24 md:pb-10 max-w-5xl mx-auto w-full space-y-6">
        {(tab === 'feed' || tab === 'saved' || tab === 'applied') && (
          <>
            <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
              <div>
                <h2 className="text-xl font-bold text-[#142219]">
                  {tab === 'feed'
                    ? 'Remote Job Matches'
                    : tab === 'saved'
                    ? 'Saved Jobs'
                    : 'Applied Jobs'}
                </h2>
                <p className="text-xs text-slate-600 mt-0.5">
                  Automatically filtered and scored for your GIS, Earth Observation, M&E, and Full-Stack IT profile.
                </p>
              </div>
              {stats && (
                <div className="text-xs text-slate-500">
                  Alert threshold: <span className="font-semibold text-[#142219]">≥ {stats.notify_threshold}%</span>
                </div>
              )}
            </div>

            {stats && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {[
                  { label: 'Strong Matches', val: stats.high_matches, sub: `≥ ${stats.notify_threshold}% score` },
                  { label: 'Translated (RU→EN)', val: stats.translated_count, sub: 'Russian posts' },
                  { label: 'Saved / Applied', val: `${stats.saved_count} / ${stats.applied_count}`, sub: 'Your pipeline' },
                  { label: 'Total Indexed', val: stats.total_jobs, sub: 'Active listings' },
                ].map((k) => (
                  <div key={k.label} className="rounded-lg bg-white border border-[#E2DDD1] p-4">
                    <div className="text-xs font-medium text-slate-500">{k.label}</div>
                    <div className="text-2xl font-bold text-[#142219] mt-1">{k.val}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5">{k.sub}</div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}

        {/* FILTER BAR */}
        {tab === 'feed' && (
          <div className="space-y-3 bg-white border border-[#E2DDD1] rounded-lg p-4">
            <div className="flex flex-col sm:flex-row gap-2.5">
              <div className="relative flex-1">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder="Search GIS, PostGIS, QGIS, M&E, Python, FastAPI, React..."
                  className="w-full bg-white border border-[#D3CCBC] rounded-lg pl-9 pr-3 py-2 text-sm text-[#142219] placeholder-slate-400 focus:outline-none focus:border-[#14532D] focus:ring-1 focus:ring-[#14532D]"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="flex items-center gap-1.5 bg-white border border-[#D3CCBC] rounded-lg px-3 py-2 text-xs">
                  <SlidersHorizontal className="w-3.5 h-3.5 text-slate-500" />
                  <select
                    value={minScore}
                    onChange={(e) => setMinScore(Number(e.target.value))}
                    className="bg-white text-slate-800 font-medium focus:outline-none"
                  >
                    <option value={0}>All Scores</option>
                    <option value={40}>≥ 40% Match</option>
                    <option value={60}>≥ 60% Strong</option>
                    <option value={75}>≥ 75% Top Fit</option>
                  </select>
                </div>

                <button
                  onClick={() => setOnlyRemote(!onlyRemote)}
                  className={`px-3 py-2 rounded-lg text-xs font-semibold border transition ${
                    onlyRemote
                      ? 'bg-[#14532D] border-[#14532D] text-white'
                      : 'bg-white border-[#D3CCBC] text-slate-700 hover:bg-[#F3F0E8]'
                  }`}
                >
                  Remote Only
                </button>

                <button
                  onClick={() => setOnlyTranslated(!onlyTranslated)}
                  className={`px-3 py-2 rounded-lg text-xs font-semibold border transition flex items-center gap-1 ${
                    onlyTranslated
                      ? 'bg-[#14532D] border-[#14532D] text-white'
                      : 'bg-white border-[#D3CCBC] text-slate-700 hover:bg-[#F3F0E8]'
                  }`}
                >
                  <Languages className="w-3.5 h-3.5" /> RU → EN
                </button>
              </div>
            </div>

            <div className="flex items-center gap-1.5 overflow-x-auto pt-1">
              {sourcePills.map((sp) => {
                const active = sourceFilter === sp.key;
                return (
                  <button
                    key={sp.key}
                    onClick={() => setSourceFilter(sp.key)}
                    className={`shrink-0 px-3 py-1.5 rounded-md text-xs font-medium border transition flex items-center gap-1.5 ${
                      active
                        ? 'bg-[#14532D] text-white border-[#14532D]'
                        : 'bg-white border-[#E2DDD1] text-slate-700 hover:bg-[#F3F0E8]'
                    }`}
                  >
                    <span>{sp.label}</span>
                    <span className={`text-[11px] ${active ? 'text-slate-300' : 'text-slate-400'}`}>
                      {sp.count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* JOB LIST */}
        {(tab === 'feed' || tab === 'saved' || tab === 'applied') && (
          <>
            {loading ? (
              <div className="space-y-3">
                {[1, 2, 3].map((n) => (
                  <div key={n} className="h-28 rounded-lg bg-white border border-[#E2DDD1] animate-pulse" />
                ))}
              </div>
            ) : jobs.length === 0 ? (
              <div className="rounded-lg bg-white border border-[#E2DDD1] p-10 text-center space-y-2">
                <Globe className="w-8 h-8 text-slate-400 mx-auto" />
                <h3 className="text-sm font-semibold text-[#142219]">No jobs found for these filters</h3>
                <p className="text-xs text-slate-500">
                  Adjust the score filter above or click <strong>Sync Live Jobs</strong> to fetch new listings.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {jobs.map((job) => (
                  <article
                    key={job.id}
                    onClick={() => {
                      setSelectedJob(job);
                      setShowOriginalInDrawer(false);
                    }}
                    className="cursor-pointer rounded-lg bg-white border border-[#E2DDD1] hover:border-[#14532D] p-4 transition"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex-1 min-w-0 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`text-xs font-bold px-2.5 py-0.5 rounded-md border ${matchBadgeClasses(
                              job.match_score
                            )}`}
                          >
                            {Math.round(job.match_score)}% Match
                          </span>
                          <span className="text-xs font-medium px-2 py-0.5 rounded-md bg-[#EFEBE1] text-slate-700 border border-[#E2DDD1]">
                            {job.source === 'telegram' && job.source_channel
                              ? `Telegram · ${job.source_channel}`
                              : SOURCE_LABELS[job.source] || job.source}
                          </span>
                          <span className="text-xs text-slate-500">{job.category}</span>
                          {job.was_translated && (
                            <span className="text-xs font-semibold px-2 py-0.5 rounded-md bg-[#F7EDE6] text-[#9A4A1E] border border-[#E6CBB8] flex items-center gap-1">
                              <Languages className="w-3 h-3" /> Translated RU→EN
                            </span>
                          )}
                          <span className="text-xs text-slate-500 ml-auto flex items-center gap-1">
                            <Clock className="w-3 h-3" /> {formatPostDate(job.published_at)}
                          </span>
                        </div>

                        <h3 className="text-base font-semibold text-[#142219] leading-snug">
                          {job.title}
                        </h3>

                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
                          <span className="font-medium text-slate-800">{job.company}</span>
                          <span className="flex items-center gap-1">
                            <MapPin className="w-3.5 h-3.5 text-slate-400" /> {job.location}
                          </span>
                          {job.salary && <span className="font-semibold text-[#14532D]">{job.salary}</span>}
                        </div>

                        {job.matched_skills.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {job.matched_skills.slice(0, 6).map((sk) => (
                              <span
                                key={sk}
                                className="text-[11px] font-medium px-2 py-0.5 rounded bg-[#EFEBE1] text-slate-700"
                              >
                                {sk}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      <ChevronRight className="w-4 h-4 text-slate-400 shrink-0 mt-1" />
                    </div>

                    <div
                      className="mt-3.5 pt-3 border-t border-[#F3F0E8] flex items-center justify-between gap-2"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => handleStatus(job.id, job.status === 'saved' ? 'new' : 'saved')}
                          className={`px-3 py-1.5 rounded-md border text-xs font-medium flex items-center gap-1.5 transition ${
                            job.status === 'saved'
                              ? 'bg-[#14532D] border-[#14532D] text-white'
                              : 'bg-white border-[#D3CCBC] text-slate-700 hover:bg-[#F3F0E8]'
                          }`}
                        >
                          <Bookmark className="w-3.5 h-3.5" />
                          {job.status === 'saved' ? 'Saved' : 'Save'}
                        </button>

                        <button
                          onClick={() => handleStatus(job.id, 'applied')}
                          className={`px-3 py-1.5 rounded-md border text-xs font-medium flex items-center gap-1.5 transition ${
                            job.status === 'applied'
                              ? 'bg-[#9A4A1E] border-[#9A4A1E] text-white'
                              : 'bg-white border-[#D3CCBC] text-slate-700 hover:bg-[#F3F0E8]'
                          }`}
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          {job.status === 'applied' ? 'Applied' : 'Mark Applied'}
                        </button>

                        <button
                          onClick={() => handleStatus(job.id, 'dismissed')}
                          title="Dismiss"
                          className="p-1.5 rounded-md bg-white border border-[#D3CCBC] text-slate-500 hover:text-red-600 hover:border-red-300 transition"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>

                      {getBestApplyUrl(job) && (
                        <a
                          href={getBestApplyUrl(job)!}
                          target="_blank"
                          rel="noreferrer"
                          className="px-4 py-1.5 rounded-md bg-[#14532D] hover:bg-[#0D381E] text-white text-xs font-semibold flex items-center gap-1.5 transition"
                        >
                          {job.apply_url ? 'Apply Direct' : job.source === 'telegram' ? 'Open Exact Post' : 'Apply'}{' '}
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </>
        )}

        {/* TRANSLATE & CAPTURE TAB */}
        {tab === 'capture' && (
          <div className="space-y-4">
            <div>
              <h2 className="text-xl font-bold text-[#142219]">Russian → English Job Translator</h2>
              <p className="text-xs text-slate-600 mt-0.5">
                Paste any Russian Telegram post or WhatsApp job message to translate to English, score against your profile, and save to your feed.
              </p>
            </div>

            <form onSubmit={handleCaptureSubmit} className="rounded-lg bg-white border border-[#E2DDD1] p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs text-slate-600">
                  {hasCyrillicPreview ? (
                    <span className="font-semibold text-[#9A4A1E]">Russian (Cyrillic) detected — will auto-translate to English</span>
                  ) : (
                    'Supports Russian, English, and mixed technical postings.'
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setCaptureChannel('telegram');
                    setCaptureGroup('Telegram Remote Jobs Folder');
                    setCaptureText(SAMPLE_RUSSIAN_JOB);
                  }}
                  className="text-xs font-medium px-3 py-1.5 rounded-md bg-white hover:bg-[#F3F0E8] border border-[#D3CCBC] text-slate-800"
                >
                  Load Sample Russian Post
                </button>
              </div>

              <div className="grid sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-slate-700">Source Channel</label>
                  <select
                    value={captureChannel}
                    onChange={(e) => setCaptureChannel(e.target.value as 'whatsapp' | 'telegram' | 'manual')}
                    className="w-full bg-white border border-[#D3CCBC] rounded-lg px-3 py-2 text-sm text-[#142219]"
                  >
                    <option value="telegram">Telegram Folder (t.me/addlist/UN5EE-qR30cyMDFk)</option>
                    <option value="whatsapp">WhatsApp Jobs Group</option>
                    <option value="manual">Direct Paste / Other</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-slate-700">Group / Channel Name</label>
                  <input
                    type="text"
                    value={captureGroup}
                    onChange={(e) => setCaptureGroup(e.target.value)}
                    className="w-full bg-white border border-[#D3CCBC] rounded-lg px-3 py-2 text-sm text-[#142219]"
                  />
                </div>
              </div>

              <textarea
                rows={7}
                value={captureText}
                onChange={(e) => setCaptureText(e.target.value)}
                placeholder="Paste Russian or English job post here (include any apply link)..."
                className="w-full bg-white border border-[#D3CCBC] rounded-lg p-3 text-sm text-[#142219] placeholder-slate-400 focus:outline-none focus:border-[#14532D] focus:ring-1 focus:ring-[#14532D]"
              />

              <button
                type="submit"
                disabled={capturing}
                className="w-full py-2.5 rounded-lg bg-[#14532D] hover:bg-[#0D381E] disabled:opacity-60 text-white text-sm font-semibold transition"
              >
                {capturing ? 'Translating & Scoring...' : 'Translate to English, Score & Save'}
              </button>
            </form>
          </div>
        )}

        {/* SOURCES & SETTINGS TAB */}
        {tab === 'settings' && (
          <div className="space-y-5">
            <div>
              <h2 className="text-xl font-bold text-[#142219]">Sources & Notification Preferences</h2>
              <p className="text-xs text-slate-600 mt-0.5">
                Connected directly to Firebase Cloud Firestore (manuza-works-2026) — works anywhere on mobile data or Wi-Fi.
              </p>
            </div>

            {settings && (
            <form onSubmit={handleSaveSettings} className="space-y-5">

            <div className="grid sm:grid-cols-2 gap-3">
              {[
                { name: 'ReliefWeb (UN & NGO)', status: 'Connected', desc: 'Remote GIS, M&E & Information Management' },
                { name: 'Remotive · RemoteOK · Jobicy · WWR', status: 'Connected', desc: 'Global remote Python, React, Data & Tech' },
                { name: 'Telegram Folder (UN5EE-qR30cyMDFk)', status: 'Worker Ready', desc: 'Auto Russian → English + scoring' },
                { name: 'WhatsApp Jobs Group', status: 'Safe Capture', desc: 'Android Notification Listener + 1-Tap Share' },
              ].map((src) => (
                <div key={src.name} className="rounded-lg bg-white border border-[#E2DDD1] p-4 flex items-start justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold text-[#142219]">{src.name}</div>
                    <div className="text-xs text-slate-500 mt-0.5">{src.desc}</div>
                  </div>
                  <span className="shrink-0 text-[11px] font-semibold px-2.5 py-0.5 rounded-md bg-emerald-50 text-emerald-800 border border-emerald-200">
                    {src.status}
                  </span>
                </div>
              ))}
            </div>

            <div className="rounded-lg bg-white border border-[#E2DDD1] p-5 space-y-4">
              <h3 className="text-sm font-bold text-[#142219]">Notification & Translation Rules</h3>

              <div className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-700 font-medium">Minimum Match Score for Push Notifications</span>
                  <span className="font-bold text-[#142219]">{settings.notify_threshold}%</span>
                </div>
                <input
                  type="range"
                  min={40}
                  max={90}
                  step={5}
                  value={settings.notify_threshold}
                  onChange={(e) => setSettings({ ...settings, notify_threshold: Number(e.target.value) })}
                  className="w-full accent-[#14532D]"
                />
              </div>

              <label className="flex items-center justify-between text-sm text-slate-700 pt-2 border-t border-[#F3F0E8]">
                <span>Auto-translate Russian Telegram & WhatsApp jobs to English</span>
                <input
                  type="checkbox"
                  checked={settings.auto_translate_russian}
                  onChange={(e) => setSettings({ ...settings, auto_translate_russian: e.target.checked })}
                  className="w-4 h-4 accent-[#14532D]"
                />
              </label>

              <label className="flex items-center justify-between text-sm text-slate-700 pt-2 border-t border-[#F3F0E8]">
                <span>Only notify for Remote-friendly roles</span>
                <input
                  type="checkbox"
                  checked={settings.only_remote}
                  onChange={(e) => setSettings({ ...settings, only_remote: e.target.checked })}
                  className="w-4 h-4 accent-[#14532D]"
                />
              </label>
            </div>

            <div className="rounded-lg bg-white border border-[#E2DDD1] p-5 space-y-4">
              <h3 className="text-sm font-bold text-[#142219]">Channel Links & Priority Keywords</h3>

              <div className="grid sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-slate-700">Telegram Folder Link</label>
                  <input
                    type="text"
                    value={settings.telegram_folder_link}
                    onChange={(e) => setSettings({ ...settings, telegram_folder_link: e.target.value })}
                    className="w-full bg-white border border-[#D3CCBC] rounded-lg px-3 py-2 text-xs text-[#142219]"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-slate-700">WhatsApp Group Link</label>
                  <input
                    type="text"
                    value={settings.whatsapp_group_link}
                    onChange={(e) => setSettings({ ...settings, whatsapp_group_link: e.target.value })}
                    className="w-full bg-white border border-[#D3CCBC] rounded-lg px-3 py-2 text-xs text-[#142219]"
                  />
                </div>
              </div>

              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700">Priority Skill Boost Keywords</label>
                <div className="flex flex-wrap gap-1.5">
                  {keywordList.map((kw) => (
                    <span
                      key={kw}
                      className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-md bg-[#EFEBE1] border border-[#E2DDD1] text-slate-800"
                    >
                      {kw}
                      <button
                        type="button"
                        onClick={() => removeKeyword(kw)}
                        className="text-slate-400 hover:text-[#142219]"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="flex gap-2 pt-1">
                  <input
                    type="text"
                    value={newKeyword}
                    onChange={(e) => setNewKeyword(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        addKeyword();
                      }
                    }}
                    placeholder="Add skill keyword (e.g., GeoServer, KoboToolbox, SMART)..."
                    className="flex-1 bg-white border border-[#D3CCBC] rounded-lg px-3 py-2 text-xs text-[#142219]"
                  />
                  <button
                    type="button"
                    onClick={addKeyword}
                    className="px-3.5 py-2 rounded-lg bg-white hover:bg-[#F3F0E8] border border-[#D3CCBC] text-xs font-semibold text-slate-800 flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add
                  </button>
                </div>
              </div>

              <button
                type="submit"
                className="w-full py-2.5 rounded-lg bg-[#14532D] hover:bg-[#0D381E] text-white text-sm font-semibold"
              >
                Save Preferences
              </button>
            </div>
          </form>
            )}
          </div>
        )}
      </main>

      {/* JOB DETAIL DRAWER — Crisp White Sheet */}
      {selectedJob && (
        <div
          className="fixed inset-0 z-50 bg-[#142219]/40 flex justify-end"
          onClick={() => setSelectedJob(null)}
        >
          <div
            className="w-full max-w-xl bg-white border-l border-[#E2DDD1] h-full overflow-y-auto p-6 space-y-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span
                    className={`text-xs font-bold px-2.5 py-0.5 rounded-md border ${matchBadgeClasses(
                      selectedJob.match_score
                    )}`}
                  >
                    {Math.round(selectedJob.match_score)}% Match
                  </span>
                  <span className="text-xs font-medium text-slate-500">
                    {SOURCE_LABELS[selectedJob.source] || selectedJob.source} · {selectedJob.category}
                  </span>
                </div>
                <h2 className="text-lg font-bold text-[#142219] leading-snug">
                  {showOriginalInDrawer && selectedJob.title_original
                    ? selectedJob.title_original
                    : selectedJob.title}
                </h2>
              </div>
              <button
                onClick={() => setSelectedJob(null)}
                className="p-2 rounded-lg bg-white hover:bg-[#F3F0E8] border border-[#E2DDD1] text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-2 text-xs text-slate-700 bg-[#F3F0E8] border border-[#E2DDD1] rounded-lg p-3.5">
              <div className="flex flex-wrap gap-x-3 gap-y-1">
                <span><strong>Source / Channel:</strong> {selectedJob.source_channel || selectedJob.company}</span>
                {selectedJob.post_id && <span><strong>Post #:</strong> {selectedJob.post_id}</span>}
                <span><strong>Posted:</strong> {formatPostDate(selectedJob.published_at)}</span>
                <span><strong>Location:</strong> {selectedJob.location}</span>
                {selectedJob.salary && (
                  <span className="font-semibold text-[#14532D]">{selectedJob.salary}</span>
                )}
              </div>

              {/* Direct Application Links & Extracted Contacts */}
              <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#E2DDD1]">
                {selectedJob.apply_url && (
                  <a
                    href={selectedJob.apply_url}
                    target="_blank"
                    rel="noreferrer"
                    className="px-2.5 py-1 rounded-md bg-[#14532D] text-white font-semibold flex items-center gap-1"
                  >
                    Direct Apply Link <ExternalLink className="w-3 h-3" />
                  </a>
                )}
                {getWebPreviewUrl(selectedJob) && (
                  <a
                    href={getWebPreviewUrl(selectedJob)!}
                    target="_blank"
                    rel="noreferrer"
                    className="px-2.5 py-1 rounded-md bg-white border border-[#D3CCBC] text-[#142219] font-semibold flex items-center gap-1 hover:bg-[#EFEBE1]"
                  >
                    View Exact Post (Web) <ExternalLink className="w-3 h-3" />
                  </a>
                )}
                {selectedJob.url && (
                  <a
                    href={selectedJob.url}
                    target="_blank"
                    rel="noreferrer"
                    className="px-2.5 py-1 rounded-md bg-white border border-[#D3CCBC] text-[#142219] font-medium flex items-center gap-1 hover:bg-[#EFEBE1]"
                  >
                    Open in Telegram <ExternalLink className="w-3 h-3" />
                  </a>
                )}
                <button
                  type="button"
                  onClick={() => {
                    const ref = `${selectedJob.title}\nChannel: ${selectedJob.source_channel}\nPosted: ${formatPostDate(selectedJob.published_at)}\nPost Link: ${getWebPreviewUrl(selectedJob) || selectedJob.url || ''}${selectedJob.apply_url ? `\nApply: ${selectedJob.apply_url}` : ''}`;
                    navigator.clipboard?.writeText(ref);
                    showToast('Application reference copied to clipboard.');
                  }}
                  className="px-2.5 py-1 rounded-md bg-white border border-[#D3CCBC] text-slate-700 font-medium flex items-center gap-1 hover:bg-[#EFEBE1]"
                >
                  <Copy className="w-3 h-3" /> Copy Ref
                </button>
              </div>

              {selectedJob.contacts && selectedJob.contacts.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1.5">
                  <span className="font-semibold text-slate-700">Contacts:</span>
                  {selectedJob.contacts.map((c) => {
                    const href = c.startsWith('@')
                      ? `https://t.me/${c.slice(1)}`
                      : c.includes('@')
                      ? `mailto:${c}`
                      : undefined;
                    return href ? (
                      <a
                        key={c}
                        href={href}
                        target="_blank"
                        rel="noreferrer"
                        className="px-2 py-0.5 rounded bg-white border border-[#BFD9C6] text-[#14532D] font-semibold hover:underline"
                      >
                        {c}
                      </a>
                    ) : (
                      <span key={c} className="px-2 py-0.5 rounded bg-white border border-[#E2DDD1]">
                        {c}
                      </span>
                    );
                  })}
                </div>
              )}
            </div>

            {selectedJob.was_translated && (
              <div className="flex items-center justify-between bg-[#F7EDE6] border border-[#E6CBB8] rounded-lg px-3.5 py-2.5">
                <span className="text-xs font-semibold text-[#9A4A1E] flex items-center gap-1.5">
                  <Languages className="w-4 h-4" /> Translated from Russian to English
                </span>
                <button
                  onClick={() => setShowOriginalInDrawer(!showOriginalInDrawer)}
                  className="text-xs font-semibold px-2.5 py-1 rounded-md bg-white border border-[#E6CBB8] text-[#9A4A1E] hover:bg-[#F1E2D7]"
                >
                  {showOriginalInDrawer ? 'Show English' : 'View Russian'}
                </button>
              </div>
            )}

            {selectedJob.matched_skills.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-xs font-semibold text-slate-700">Matched Skills</div>
                <div className="flex flex-wrap gap-1.5">
                  {selectedJob.matched_skills.map((sk) => (
                    <span
                      key={sk}
                      className="text-xs font-medium px-2.5 py-1 rounded-md bg-[#EFEBE1] border border-[#E2DDD1] text-slate-800"
                    >
                      {sk}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <div className="text-xs font-semibold text-slate-700">Role Description</div>
              <div className="text-sm text-slate-700 leading-relaxed whitespace-pre-wrap bg-[#F3F0E8] border border-[#E2DDD1] rounded-lg p-4">
                {showOriginalInDrawer && selectedJob.description_original
                  ? selectedJob.description_original
                  : selectedJob.description}
              </div>
            </div>

            <div className="sticky bottom-0 bg-white pt-3 pb-2 border-t border-[#E2DDD1] flex items-center gap-2">
              <button
                onClick={() => handleStatus(selectedJob.id, selectedJob.status === 'saved' ? 'new' : 'saved')}
                className="flex-1 py-2.5 rounded-lg bg-white hover:bg-[#F3F0E8] border border-[#D3CCBC] text-xs font-semibold text-slate-800"
              >
                {selectedJob.status === 'saved' ? 'Saved' : 'Save Role'}
              </button>
              <button
                onClick={() => handleStatus(selectedJob.id, 'applied')}
                className="flex-1 py-2.5 rounded-lg bg-[#9A4A1E] hover:bg-[#7C3B18] text-xs font-semibold text-white"
              >
                {selectedJob.status === 'applied' ? 'Applied ✓' : 'Mark Applied'}
              </button>
              {getBestApplyUrl(selectedJob) && (
                <a
                  href={getBestApplyUrl(selectedJob)!}
                  target="_blank"
                  rel="noreferrer"
                  className="flex-1 py-2.5 rounded-lg bg-[#14532D] hover:bg-[#0D381E] text-white text-xs font-semibold text-center flex items-center justify-center gap-1.5"
                >
                  {selectedJob.apply_url ? 'Apply Direct' : 'Open Exact Post'} <ExternalLink className="w-3.5 h-3.5" />
                </a>
              )}
            </div>
          </div>
        </div>
      )}

      {/* MOBILE BOTTOM NAV — Crisp Solid White Bar */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white border-t border-[#E2DDD1]">
        <div className="grid grid-cols-5 py-2">
          {navItems.map(({ id, label, icon: Icon }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                onClick={() => setTab(id)}
                className={`flex flex-col items-center gap-0.5 py-1 text-[11px] font-medium transition ${
                  active ? 'text-[#14532D] font-semibold' : 'text-slate-500'
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{label}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
