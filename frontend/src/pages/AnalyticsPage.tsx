import React, { useEffect, useState } from 'react';
import { BarChart3, RefreshCw, Info } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import { apiFetch } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { Workspace } from '../types';

interface AnalyticsData {
  period_days: number;
  has_real_metrics: boolean;
  notice: string;
  totals: {
    views: number | null;
    likes: number | null;
    comments: number | null;
    shares: number | null;
    subscribers_or_followers: number | null;
    engagement_rate: number | null;
  };
  upload_metrics: {
    total_jobs: number;
    published_jobs: number;
    failed_jobs: number;
    success_rate_pct: number | null;
    failure_rate_pct: number | null;
  };
  by_platform: Record<string, { available: boolean; views: number | null; likes: number | null; comments: number | null; shares: number | null; reason: string }>;
}

interface Props {
  workspace: Workspace | null;
}

export function AnalyticsPage({ workspace }: Props) {
  const { pushToast } = useToast();
  const [days, setDays] = useState(30);
  const [platformFilter, setPlatformFilter] = useState('');
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [syncing, setSyncing] = useState(false);

  const load = async () => {
    const params = new URLSearchParams({ days: String(days) });
    if (workspace) params.set('workspace_id', String(workspace.id));
    const res = await apiFetch<AnalyticsData>(`/api/v1/analytics/summary?${params}`);
    setData(res);
  };

  useEffect(() => {
    load();
  }, [workspace?.id, days]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const params = new URLSearchParams({ days: String(days) });
      if (workspace) params.set('workspace_id', String(workspace.id));
      const res = await apiFetch<{ synced_count: number }>(`/api/v1/analytics/sync?${params}`, { method: 'POST' });
      pushToast('info', 'Sinkronisasi Selesai', `${res.synced_count} akun diperiksa ke API resmi.`);
      await load();
    } catch (err) {
      pushToast('error', 'Sync Gagal', err instanceof Error ? err.message : 'Error');
    } finally {
      setSyncing(false);
    }
  };

  if (!data) return <p className="text-xs text-slate-500">Memuat analitik...</p>;

  const chartData = Object.entries(data.by_platform)
    .filter(([plat]) => !platformFilter || plat === platformFilter)
    .map(([plat, v]) => ({
      platform: plat.toUpperCase(),
      views: v.views ?? 0,
      likes: v.likes ?? 0,
    }));

  const metricCards = [
    { label: 'Total Views', value: data.totals.views ?? 'N/A' },
    { label: 'Likes', value: data.totals.likes ?? 'N/A' },
    { label: 'Comments', value: data.totals.comments ?? 'N/A' },
    { label: 'Shares', value: data.totals.shares ?? 'N/A' },
    { label: 'Engagement Rate', value: data.totals.engagement_rate != null ? `${data.totals.engagement_rate}%` : 'N/A' },
    { label: 'Upload Success Rate', value: data.upload_metrics.success_rate_pct != null ? `${data.upload_metrics.success_rate_pct}%` : 'N/A' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <BarChart3 className="w-6 h-6 text-indigo-500" /> Analytics Dashboard
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Hanya menampilkan metrik asli dari API resmi. Tanpa statistik palsu atau dummy.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select value={platformFilter} onChange={(e) => setPlatformFilter(e.target.value)} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs">
            <option value="">Semua Platform</option>
            <option value="youtube">YouTube</option>
            <option value="instagram">Instagram</option>
            <option value="tiktok">TikTok</option>
            <option value="facebook">Facebook</option>
          </select>
          <select value={days} onChange={(e) => setDays(Number(e.target.value))} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs">
            <option value={7}>7 Hari Terakhir</option>
            <option value={30}>30 Hari Terakhir</option>
            <option value={90}>90 Hari Terakhir</option>
          </select>
          <button onClick={handleSync} disabled={syncing} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold">
            <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} /> Sync dari API Resmi
          </button>
        </div>
      </div>

      {data.notice && (
        <div className="rounded-xl border border-sky-200 dark:border-sky-900 bg-sky-50/70 dark:bg-sky-950/30 p-3.5 flex items-start gap-2.5 text-xs text-sky-900 dark:text-sky-200">
          <Info className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{data.notice}</span>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        {metricCards.map((m) => (
          <div key={m.label} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
            <p className="text-[11px] text-slate-500">{m.label}</p>
            <p className="text-xl font-bold text-slate-900 dark:text-white mt-1">{String(m.value)}</p>
          </div>
        ))}
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Performa per Platform (Data Resmi)</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.2} />
                <XAxis dataKey="platform" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="views" fill="#6366f1" radius={[6, 6, 0, 0]} />
                <Bar dataKey="likes" fill="#10b981" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Status Ketersediaan Data per Platform</h3>
          {Object.entries(data.by_platform)
            .filter(([plat]) => !platformFilter || plat === platformFilter)
            .map(([plat, info]) => (
            <div key={plat} className="rounded-xl border border-slate-100 dark:border-slate-800 p-3 text-xs">
              <div className="flex items-center justify-between font-semibold">
                <span className="uppercase">{plat}</span>
                <span className={info.available ? 'text-emerald-500' : 'text-amber-500'}>
                  {info.available ? 'Data Tersedia' : 'N/A'}
                </span>
              </div>
              {!info.available && <p className="text-slate-500 mt-1">{info.reason}</p>}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
