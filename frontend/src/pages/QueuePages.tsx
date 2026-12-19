import React, { useEffect, useState } from 'react';
import { Pause, Play, RefreshCw, XCircle, ExternalLink, CheckCircle2, AlertTriangle, ImagePlus, CalendarClock, Trash2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { UploadJobItem, Workspace } from '../types';

interface Props {
  mode: 'scheduled' | 'queue' | 'published' | 'failed';
  workspace: Workspace | null;
}

const MODE_META = {
  scheduled: {
    title: 'Scheduled Posts',
    desc: 'Daftar konten yang dijadwalkan oleh Persistent Scheduler.',
    statusQuery: 'Scheduled',
  },
  queue: {
    title: 'Upload Queue',
    desc: 'Antrean upload persisten real-time dengan crash recovery & retry otomatis.',
    statusQuery: '',
  },
  published: {
    title: 'Published Posts',
    desc: 'Konten yang telah diproses ke platform beserta status privasi aktual dari API resmi.',
    statusQuery: 'Published,Awaiting Manual Publishing',
  },
  failed: {
    title: 'Failed Posts',
    desc: 'Upload yang gagal beserta detail error asli dari API platform untuk retry aman.',
    statusQuery: 'Failed',
  },
};

export function QueuePages({ mode, workspace }: Props) {
  const { pushToast } = useToast();
  const [jobs, setJobs] = useState<UploadJobItem[]>([]);
  const [platformFilter, setPlatformFilter] = useState('');
  const [paused, setPaused] = useState(false);
  const [loading, setLoading] = useState(true);
  const [editingJobId, setEditingJobId] = useState<number | null>(null);
  const [editScheduleVal, setEditScheduleVal] = useState('');

  const meta = MODE_META[mode];

  const loadJobs = async () => {
    const params = new URLSearchParams();
    if (workspace) params.set('workspace_id', String(workspace.id));
    if (meta.statusQuery) params.set('status', meta.statusQuery);
    const res = await apiFetch<{ worker_paused: boolean; jobs: UploadJobItem[] }>(`/api/v1/queue?${params}`);
    setJobs(res.jobs);
    setPaused(res.worker_paused);
    setLoading(false);
  };

  useEffect(() => {
    setLoading(true);
    loadJobs();
    const timer = setInterval(loadJobs, 5000);
    return () => clearInterval(timer);
  }, [mode, workspace?.id]);

  const togglePause = async () => {
    await apiFetch(paused ? '/api/v1/queue/resume' : '/api/v1/queue/pause', { method: 'POST' });
    pushToast('info', paused ? 'Antrean Dilanjutkan' : 'Antrean Dijeda');
    await loadJobs();
  };

  const retryJob = async (id: number) => {
    try {
      await apiFetch(`/api/v1/queue/${id}/retry`, { method: 'POST' });
      pushToast('success', 'Retry Dijadwalkan', `Job #${id} dimasukkan kembali ke antrean.`);
      await loadJobs();
    } catch (err) {
      pushToast('error', 'Retry Gagal', err instanceof Error ? err.message : 'Error');
    }
  };

  const deleteJob = async (id: number) => {
    try {
      await apiFetch(`/api/v1/queue/${id}`, { method: 'DELETE' });
      pushToast('info', 'Dihapus dari Antrean', `Job #${id} dibatalkan dan dihapus; video kembali siap diposting.`);
      await loadJobs();
    } catch (err) {
      pushToast('error', 'Gagal Menghapus', err instanceof Error ? err.message : 'Error');
    }
  };

  const toDatetimeLocalInTz = (iso: string | null, tz?: string) => {
    const d = iso ? new Date(iso) : new Date();
    const parts = new Intl.DateTimeFormat('sv-SE', {
      timeZone: tz || undefined,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(d);
    const get = (type: string) => parts.find((p) => p.type === type)?.value || '00';
    return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}`;
  };

  const saveReschedule = async (j: UploadJobItem) => {
    if (!editScheduleVal) return;
    try {
      const res = await apiFetch<{ schedule_conflict: boolean }>(`/api/v1/posts/targets/${j.post_platform_id}/reschedule`, {
        method: 'PATCH',
        body: JSON.stringify({
          scheduled_at: editScheduleVal,
          timezone: workspace?.timezone || 'Asia/Jakarta',
        }),
      });
      setEditingJobId(null);
      pushToast(
        res.schedule_conflict ? 'warning' : 'success',
        res.schedule_conflict ? 'Jadwal Diperbarui (Ada Konflik Waktu)' : 'Jadwal Diperbarui',
        `Job #${j.id} dijadwalkan ulang.`
      );
      await loadJobs();
    } catch (err) {
      pushToast('error', 'Gagal Edit Jadwal', err instanceof Error ? err.message : 'Error');
    }
  };

  const approvePost = async (postId: number) => {
    await apiFetch(`/api/v1/posts/${postId}/approve`, { method: 'POST' });
    pushToast('success', 'Konten Disetujui', 'Konten masuk ke antrean publikasi.');
    await loadJobs();
  };

  const uploadThumbnailForPublished = async (postPlatformId: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await apiFetch<{ message: string }>(`/api/v1/posts/targets/${postPlatformId}/thumbnail`, {
        method: 'POST',
        body: fd,
      });
      pushToast('success', 'Thumbnail Terpasang', res.message);
      await loadJobs();
    } catch (err) {
      pushToast('error', 'Gagal Pasang Thumbnail', err instanceof Error ? err.message : 'Error');
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white">{meta.title}</h2>
          <p className="text-xs text-slate-500 mt-0.5">{meta.desc}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={platformFilter}
            onChange={(e) => setPlatformFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs"
          >
            <option value="">Semua Platform</option>
            <option value="youtube">YouTube</option>
            <option value="instagram">Instagram</option>
            <option value="tiktok">TikTok</option>
            <option value="facebook">Facebook</option>
          </select>
          <button
            onClick={loadJobs}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 text-xs font-medium"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button
            onClick={togglePause}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold text-white ${
              paused ? 'bg-emerald-600 hover:bg-emerald-500' : 'bg-amber-600 hover:bg-amber-500'
            }`}
          >
            {paused ? <><Play className="w-3.5 h-3.5" /> Resume Queue</> : <><Pause className="w-3.5 h-3.5" /> Pause Queue</>}
          </button>
        </div>
      </div>

      {loading ? (
        <p className="text-xs text-slate-500">Memuat antrean...</p>
      ) : jobs.filter((j) => !platformFilter || j.platform === platformFilter).length === 0 ? (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-12 text-center text-sm text-slate-500">
          Tidak ada item pada {meta.title}.
        </div>
      ) : (
        <div className="space-y-3">
          {jobs
            .filter((j) => !platformFilter || j.platform === platformFilter)
            .map((j) => (
            <div key={j.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold uppercase px-2 py-0.5 rounded-md bg-indigo-100 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300">
                      {j.platform}
                    </span>
                    <h4 className="text-sm font-semibold text-slate-900 dark:text-white">{j.title}</h4>
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    Job #{j.id} · Akun: <b>{j.account_name}</b> · Retry: {j.retry_count}/{j.max_retries}
                    {j.scheduled_for && ` · Jadwal: ${new Date(j.scheduled_for).toLocaleString('id-ID', { timeZone: workspace?.timezone || undefined })} (${workspace?.timezone || 'Lokal'})`}
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200">
                    {j.status}
                  </span>
                  {j.status === 'Awaiting Approval' && j.post_id && (
                    <button
                      onClick={() => approvePost(j.post_id!)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> Setujui
                    </button>
                  )}
                  {(j.status === 'Failed' || j.status === 'Cancelled') && (
                    <button
                      onClick={() => retryJob(j.id)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-semibold"
                    >
                      <RefreshCw className="w-3.5 h-3.5" /> Retry
                    </button>
                  )}
                  {['Scheduled', 'Queued', 'Awaiting Approval', 'Cancelled'].includes(j.status) && (
                    <button
                      onClick={() => {
                        if (editingJobId === j.id) {
                          setEditingJobId(null);
                        } else {
                          setEditingJobId(j.id);
                          setEditScheduleVal(toDatetimeLocalInTz(j.scheduled_for, workspace?.timezone));
                        }
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs hover:border-indigo-500"
                    >
                      <CalendarClock className="w-3.5 h-3.5 text-indigo-500" /> Edit Jadwal
                    </button>
                  )}
                  {['Scheduled', 'Queued', 'Awaiting Approval'].includes(j.status) && (
                    <button
                      onClick={() => deleteJob(j.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-300 dark:border-rose-800 text-rose-600 dark:text-rose-400 text-xs"
                    >
                      <XCircle className="w-3.5 h-3.5" /> Batal
                    </button>
                  )}
                  {['Cancelled', 'Failed'].includes(j.status) && (
                    <button
                      onClick={() => deleteJob(j.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-300 dark:border-rose-800 text-rose-600 dark:text-rose-400 text-xs"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Hapus
                    </button>
                  )}
                </div>
              </div>

              {editingJobId === j.id && (
                <div className="flex flex-wrap items-center gap-2 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-2.5 text-xs">
                  <span className="font-semibold text-slate-600 dark:text-slate-300">
                    Jadwal baru ({workspace?.timezone || 'Asia/Jakarta'}):
                  </span>
                  <input
                    type="datetime-local"
                    value={editScheduleVal}
                    onChange={(e) => setEditScheduleVal(e.target.value)}
                    className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  />
                  <button
                    onClick={() => saveReschedule(j)}
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold"
                  >
                    Simpan Jadwal
                  </button>
                  <button
                    onClick={() => setEditingJobId(null)}
                    className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700"
                  >
                    Tutup
                  </button>
                </div>
              )}

              {/* Progress bar */}
              <div className="w-full h-1.5 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden">
                <div className="h-full bg-indigo-500 transition-all" style={{ width: `${j.progress_pct}%` }} />
              </div>

              {j.error_message && (
                <div className="rounded-xl bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-900 p-2.5 text-xs text-rose-700 dark:text-rose-300 flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{j.error_message}</span>
                </div>
              )}

              {j.publish_results.map((r, idx) => (
                <div key={idx} className="rounded-xl bg-emerald-50/70 dark:bg-emerald-950/20 border border-emerald-200 dark:border-emerald-900 p-3 text-xs space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-emerald-800 dark:text-emerald-300">
                      ID: {r.external_post_id} · Privasi Aktual: {r.actual_privacy_status}
                    </span>
                    <div className="flex items-center gap-3">
                      {j.platform === 'youtube' && r.external_post_id && (
                        <label className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white cursor-pointer font-semibold">
                          <ImagePlus className="w-3.5 h-3.5" />
                          <span>Pasang Thumbnail</span>
                          <input
                            type="file"
                            accept="image/jpeg,image/png"
                            className="hidden"
                            onChange={(e) => {
                              const f = e.target.files?.[0];
                              if (f) uploadThumbnailForPublished(j.post_platform_id, f);
                              e.target.value = '';
                            }}
                          />
                        </label>
                      )}
                      {r.external_url && (
                        <a href={r.external_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline">
                          Buka <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>
                  {r.platform_notice && <p className="text-amber-700 dark:text-amber-300">{r.platform_notice}</p>}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
