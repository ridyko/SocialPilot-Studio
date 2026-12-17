import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Clock,
  AlertTriangle,
  Film,
  Share2,
  Sparkles,
  Upload,
  Server,
  CalendarClock,
  ShieldAlert,
} from 'lucide-react';
import { apiFetch } from '../lib/api';
import type { PageId, Workspace } from '../types';

interface OverviewData {
  counts: {
    workspaces: number;
    connected_accounts: number;
    total_media: number;
    total_posts: number;
    scheduled: number;
    queued: number;
    awaiting_approval: number;
    awaiting_manual: number;
    published: number;
    failed: number;
    unread_notifications: number;
  };
  system: {
    worker_paused: boolean;
    ffmpeg: { ffmpeg: boolean; ffprobe: boolean };
    local_scheduler_notice: string;
  };
  recent_jobs: Array<{
    id: number;
    status: string;
    progress_pct: number;
    scheduled_for: string | null;
    error_message: string | null;
    created_at: string | null;
  }>;
}

interface Props {
  workspace: Workspace | null;
  onNavigate: (page: PageId) => void;
}

export function OverviewPage({ workspace, onNavigate }: Props) {
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const qs = workspace ? `?workspace_id=${workspace.id}` : '';
    apiFetch<OverviewData>(`/api/v1/overview${qs}`)
      .then(setData)
      .finally(() => setLoading(false));
  }, [workspace?.id]);

  if (loading || !data) {
    return <div className="p-8 text-sm text-slate-500">Memuat ringkasan dashboard...</div>;
  }

  const cards = [
    { label: 'Akun Terhubung', value: data.counts.connected_accounts, icon: Share2, color: 'text-indigo-500', page: 'accounts' as PageId },
    { label: 'Media Library', value: data.counts.total_media, icon: Film, color: 'text-sky-500', page: 'media-library' as PageId },
    { label: 'Terjadwal', value: data.counts.scheduled, icon: CalendarClock, color: 'text-amber-500', page: 'scheduled' as PageId },
    { label: 'Antrean Aktif', value: data.counts.queued, icon: Clock, color: 'text-violet-500', page: 'queue' as PageId },
    { label: 'Dipublikasikan', value: data.counts.published, icon: CheckCircle2, color: 'text-emerald-500', page: 'published' as PageId },
    { label: 'Gagal Upload', value: data.counts.failed, icon: AlertTriangle, color: 'text-rose-500', page: 'failed' as PageId },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white">
            Overview {workspace ? `— ${workspace.name}` : ''}
          </h2>
          {workspace && (
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              Niche: {workspace.niche} · Bahasa: {workspace.language} · Zona Waktu: {workspace.timezone} · Target: {workspace.target_audience}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => onNavigate('create-post')}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-semibold shadow-md shadow-indigo-500/20"
          >
            <Upload className="w-4 h-4" /> Buat Post Baru
          </button>
          <button
            onClick={() => onNavigate('ai-assistant')}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-sm font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <Sparkles className="w-4 h-4 text-violet-500" /> AI Assistant
          </button>
        </div>
      </div>

      {/* Local Scheduler Honest Notice */}
      <div className="rounded-xl border border-amber-300/60 dark:border-amber-800/70 bg-amber-50/70 dark:bg-amber-950/30 p-3.5 flex items-start gap-3">
        <Server className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
        <p className="text-xs text-amber-900 dark:text-amber-200 leading-relaxed">
          {data.system.local_scheduler_notice}
        </p>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {cards.map((c) => (
          <button
            key={c.label}
            onClick={() => onNavigate(c.page)}
            className="text-left rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 hover:border-indigo-400 dark:hover:border-indigo-500 transition shadow-sm"
          >
            <div className="flex items-center justify-between mb-3">
              <c.icon className={`w-5 h-5 ${c.color}`} />
              <span className="text-[11px] font-medium text-slate-400">Lihat →</span>
            </div>
            <p className="text-2xl font-bold text-slate-900 dark:text-white">{c.value}</p>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{c.label}</p>
          </button>
        ))}
      </div>

      {/* Attention Badges */}
      {(data.counts.awaiting_approval > 0 || data.counts.awaiting_manual > 0) && (
        <div className="grid sm:grid-cols-2 gap-4">
          {data.counts.awaiting_approval > 0 && (
            <div className="rounded-2xl border border-indigo-200 dark:border-indigo-900 bg-indigo-50/60 dark:bg-indigo-950/30 p-4 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <ShieldAlert className="w-5 h-5 text-indigo-500" />
                <div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-white">
                    {data.counts.awaiting_approval} Konten Menunggu Persetujuan
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">Tinjau metadata sebelum diunggah ke platform.</p>
                </div>
              </div>
              <button onClick={() => onNavigate('queue')} className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline">
                Tinjau
              </button>
            </div>
          )}
          {data.counts.awaiting_manual > 0 && (
            <div className="rounded-2xl border border-amber-200 dark:border-amber-900 bg-amber-50/60 dark:bg-amber-950/30 p-4 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-500" />
                <div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-white">
                    {data.counts.awaiting_manual} Konten Membutuhkan Publikasi Manual
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">TikTok Inbox / Draft atau akun belum lolos audit.</p>
                </div>
              </div>
              <button onClick={() => onNavigate('queue')} className="text-xs font-semibold text-amber-700 dark:text-amber-400 hover:underline">
                Buka Antrean
              </button>
            </div>
          )}
        </div>
      )}

      {/* System Health & Recent Jobs */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Status Mesin Backend</h3>
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between py-2 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500 dark:text-slate-400">Upload Queue Worker</span>
              <span className={`px-2 py-0.5 rounded-full font-medium ${data.system.worker_paused ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300' : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'}`}>
                {data.system.worker_paused ? 'Paused' : 'Running'}
              </span>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500 dark:text-slate-400">FFmpeg</span>
              <span className={`px-2 py-0.5 rounded-full font-medium ${data.system.ffmpeg.ffmpeg ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300' : 'bg-rose-100 text-rose-700'}`}>
                {data.system.ffmpeg.ffmpeg ? 'Tersedia' : 'Tidak Ditemukan'}
              </span>
            </div>
            <div className="flex items-center justify-between py-2">
              <span className="text-slate-500 dark:text-slate-400">FFprobe</span>
              <span className={`px-2 py-0.5 rounded-full font-medium ${data.system.ffmpeg.ffprobe ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300' : 'bg-rose-100 text-rose-700'}`}>
                {data.system.ffmpeg.ffprobe ? 'Tersedia' : 'Tidak Ditemukan'}
              </span>
            </div>
          </div>
        </div>

        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Aktivitas Upload Terbaru</h3>
            <button onClick={() => onNavigate('queue')} className="text-xs text-indigo-600 dark:text-indigo-400 hover:underline">
              Semua Antrean →
            </button>
          </div>
          {data.recent_jobs.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400 py-8 text-center">
              Belum ada aktivitas upload pada workspace ini. Mulai dengan mengunggah video di menu Create Post atau Media Library.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.recent_jobs.map((j) => (
                <div key={j.id} className="py-2.5 flex items-center justify-between gap-3 text-xs">
                  <div>
                    <span className="font-semibold text-slate-800 dark:text-slate-200">Job #{j.id}</span>
                    {j.error_message && <p className="text-rose-500 truncate max-w-md">{j.error_message}</p>}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-slate-500">{j.progress_pct.toFixed(0)}%</span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium">
                      {j.status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
