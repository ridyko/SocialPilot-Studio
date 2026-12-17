import React, { useEffect, useState } from 'react';
import { FolderSync, Play, Pause, Plus, Trash2, RefreshCw } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { Workspace } from '../types';

interface RuleItem {
  id: number;
  workspace_id: number;
  workspace_name: string;
  watch_enabled: boolean;
  watch_folder_path: string;
  auto_ai_metadata: boolean;
  require_approval: boolean;
  auto_schedule: boolean;
  default_platforms: string[];
  last_scan_at: string | null;
}

interface ScheduleItem {
  id: number;
  workspace_id: number;
  platform: string;
  name: string;
  frequency: string;
  time_of_day: string;
  timezone: string;
  is_paused: boolean;
}

interface Props {
  workspace: Workspace | null;
}

export function AutomationPage({ workspace }: Props) {
  const { pushToast } = useToast();
  const [rules, setRules] = useState<RuleItem[]>([]);
  const [schedules, setSchedules] = useState<ScheduleItem[]>([]);
  const [schedForm, setSchedForm] = useState({ name: '', platform: 'youtube', frequency: 'daily', time_of_day: '18:00', timezone: workspace?.timezone || 'Asia/Jakarta' });

  const loadAll = async () => {
    const r1 = await apiFetch<{ rules: RuleItem[] }>('/api/v1/automation/rules');
    setRules(r1.rules);
    const qs = workspace ? `?workspace_id=${workspace.id}` : '';
    const r2 = await apiFetch<{ schedules: ScheduleItem[] }>(`/api/v1/automation/schedules${qs}`);
    setSchedules(r2.schedules);
  };

  useEffect(() => {
    loadAll();
  }, [workspace?.id]);

  const toggleWatch = async (r: RuleItem) => {
    await apiFetch(`/api/v1/automation/rules/${r.workspace_id}`, {
      method: 'PATCH',
      body: JSON.stringify({ watch_enabled: !r.watch_enabled }),
    });
    pushToast('success', r.watch_enabled ? 'Folder Watcher Dinonaktifkan' : 'Folder Watcher Diaktifkan', r.workspace_name);
    await loadAll();
  };

  const toggleFlag = async (r: RuleItem, key: 'auto_ai_metadata' | 'require_approval') => {
    await apiFetch(`/api/v1/automation/rules/${r.workspace_id}`, {
      method: 'PATCH',
      body: JSON.stringify({ [key]: !r[key] }),
    });
    await loadAll();
  };

  const scanNow = async (wsId: number) => {
    const res = await apiFetch<{ scanned_count: number }>(`/api/v1/automation/rules/${wsId}/scan`, { method: 'POST' });
    pushToast('info', 'Scan Selesai', `${res.scanned_count} file baru diproses dari folder INCOMING.`);
    await loadAll();
  };

  const addSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!workspace) return;
    await apiFetch('/api/v1/automation/schedules', {
      method: 'POST',
      body: JSON.stringify({ ...schedForm, workspace_id: workspace.id }),
    });
    setSchedForm({ ...schedForm, name: '' });
    pushToast('success', 'Jadwal Otomatis Dibuat');
    await loadAll();
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <FolderSync className="w-6 h-6 text-indigo-500" /> Automation & Folder Watcher
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Deteksi otomatis video baru di <code>AUTO-PUBLISHER/&lt;WORKSPACE&gt;/INCOMING</code> tanpa pernah menghapus file asli.
        </p>
      </div>

      {/* Folder Watcher Rules */}
      <div className="grid lg:grid-cols-2 gap-4">
        {rules.map((r) => (
          <div key={r.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">{r.workspace_name}</h3>
                <p className="text-[11px] font-mono text-slate-500 break-all mt-0.5">{r.watch_folder_path}</p>
              </div>
              <button
                onClick={() => toggleWatch(r)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold text-white ${r.watch_enabled ? 'bg-emerald-600' : 'bg-slate-500'}`}
              >
                {r.watch_enabled ? 'Watcher ON' : 'Watcher OFF'}
              </button>
            </div>
            <div className="flex flex-wrap gap-4 text-xs pt-1">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" checked={r.auto_ai_metadata} onChange={() => toggleFlag(r, 'auto_ai_metadata')} />
                Auto Metadata Gemini AI
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" checked={r.require_approval} onChange={() => toggleFlag(r, 'require_approval')} />
                Wajib Persetujuan Sebelum Upload
              </label>
            </div>
            <div className="flex items-center justify-between pt-2 border-t border-slate-100 dark:border-slate-800 text-xs">
              <span className="text-slate-400">Alur: INCOMING → PROCESSING → READY → PUBLISHED/FAILED</span>
              <button onClick={() => scanNow(r.workspace_id)} className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 font-semibold hover:underline">
                <RefreshCw className="w-3.5 h-3.5" /> Scan INCOMING
              </button>
            </div>
          </div>
        ))}
      </div>

      {/* Recurring Schedules */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <h3 className="text-sm font-bold text-slate-900 dark:text-white">Aturan Jadwal Otomatis (DST-Aware)</h3>
        <form onSubmit={addSchedule} className="grid sm:grid-cols-5 gap-2.5 text-xs">
          <input required placeholder="Nama jadwal (mis. Slot Sore)" value={schedForm.name} onChange={(e) => setSchedForm({ ...schedForm, name: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
          <select value={schedForm.platform} onChange={(e) => setSchedForm({ ...schedForm, platform: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
            <option value="all">Semua Platform</option>
            <option value="youtube">YouTube</option>
            <option value="instagram">Instagram</option>
            <option value="tiktok">TikTok</option>
            <option value="facebook">Facebook</option>
          </select>
          <select value={schedForm.frequency} onChange={(e) => setSchedForm({ ...schedForm, frequency: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
            <option value="custom">Custom</option>
          </select>
          <input type="time" value={schedForm.time_of_day} onChange={(e) => setSchedForm({ ...schedForm, time_of_day: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 px-3 py-2 rounded-xl bg-indigo-600 text-white font-semibold">
            <Plus className="w-4 h-4" /> Tambah
          </button>
        </form>

        <div className="divide-y divide-slate-100 dark:divide-slate-800 text-xs">
          {schedules.map((s) => (
            <div key={s.id} className="py-2.5 flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-900 dark:text-white">{s.name}</p>
                <p className="text-slate-500">{s.platform} · {s.frequency} jam {s.time_of_day} ({s.timezone})</p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={async () => { await apiFetch(`/api/v1/automation/schedules/${s.id}/toggle`, { method: 'POST' }); loadAll(); }}
                  className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700"
                >
                  {s.is_paused ? <Play className="w-3.5 h-3.5 text-emerald-500" /> : <Pause className="w-3.5 h-3.5 text-amber-500" />}
                </button>
                <button
                  onClick={async () => { await apiFetch(`/api/v1/automation/schedules/${s.id}`, { method: 'DELETE' }); loadAll(); }}
                  className="p-1.5 rounded-lg border border-rose-200 dark:border-rose-900 text-rose-500"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
