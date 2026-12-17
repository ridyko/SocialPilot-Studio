import React, { useEffect, useState } from 'react';
import { Link2, RefreshCw, Unlink, Plus, Trash2, CheckCircle2, AlertTriangle, Globe } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { SocialAccount, Workspace } from '../types';

interface Props {
  mode: 'accounts' | 'channels';
  workspace: Workspace | null;
  workspaces: Workspace[];
  onWorkspacesChanged: () => void;
}

const TIMEZONES = ['Asia/Jakarta', 'America/New_York', 'America/Los_Angeles', 'America/Chicago', 'UTC', 'Europe/London'];

export function AccountsAndChannelsPage({ mode, workspace, workspaces, onWorkspacesChanged }: Props) {
  const { pushToast } = useToast();
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [newWs, setNewWs] = useState({
    name: '',
    niche: '',
    target_audience: 'Indonesia',
    language: 'Indonesian',
    timezone: 'Asia/Jakarta',
    default_hashtags: '',
  });

  const loadAccounts = async () => {
    if (!workspace) return;
    const res = await apiFetch<{ accounts: SocialAccount[] }>(`/api/v1/accounts?workspace_id=${workspace.id}`);
    setAccounts(res.accounts);
  };

  useEffect(() => {
    if (mode === 'accounts') loadAccounts();
  }, [mode, workspace?.id]);

  const startOAuth = async (provider: 'youtube' | 'meta' | 'tiktok') => {
    if (!workspace) return;
    try {
      const res = await apiFetch<{ auth_url: string }>(`/api/v1/oauth/${provider}/start?workspace_id=${workspace.id}`);
      window.location.href = res.auth_url;
    } catch (err) {
      pushToast('error', `OAuth ${provider.toUpperCase()}`, err instanceof Error ? err.message : 'Error');
    }
  };

  const refreshToken = async (id: number) => {
    try {
      await apiFetch(`/api/v1/accounts/${id}/refresh-token`, { method: 'POST' });
      pushToast('success', 'Token Diperbarui', 'Access token berhasil di-refresh.');
      await loadAccounts();
    } catch (err) {
      pushToast('error', 'Refresh Token Gagal', err instanceof Error ? err.message : 'Error');
    }
  };

  const disconnect = async (id: number) => {
    if (!window.confirm('Putuskan koneksi akun ini dari SocialPilot Studio?')) return;
    await apiFetch(`/api/v1/accounts/${id}`, { method: 'DELETE' });
    pushToast('info', 'Akun Diputuskan');
    await loadAccounts();
  };

  const createWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/api/v1/workspaces', { method: 'POST', body: JSON.stringify(newWs) });
      setNewWs({ name: '', niche: '', target_audience: 'Indonesia', language: 'Indonesian', timezone: 'Asia/Jakarta', default_hashtags: '' });
      pushToast('success', 'Workspace Dibuat', 'Folder AUTO-PUBLISHER otomatis disiapkan.');
      onWorkspacesChanged();
    } catch (err) {
      pushToast('error', 'Gagal Membuat Workspace', err instanceof Error ? err.message : 'Error');
    }
  };

  const deleteWorkspace = async (id: number, name: string) => {
    if (!window.confirm(`Hapus workspace '${name}' beserta datanya?`)) return;
    try {
      await apiFetch(`/api/v1/workspaces/${id}`, { method: 'DELETE' });
      pushToast('info', 'Workspace Dihapus');
      onWorkspacesChanged();
    } catch (err) {
      pushToast('error', 'Gagal Menghapus', err instanceof Error ? err.message : 'Error');
    }
  };

  if (mode === 'accounts') {
    return (
      <div className="space-y-6">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white">Social Accounts</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Hubungkan banyak akun YouTube, Instagram Business, TikTok, dan Facebook Page untuk workspace <b>{workspace?.name}</b> melalui OAuth 2.0 resmi.
          </p>
        </div>

        <div className="grid sm:grid-cols-3 gap-4">
          {[
            { id: 'youtube' as const, title: 'Connect YouTube', sub: 'YouTube Data API v3 + Analytics (OAuth 2.0 PKCE)', color: 'bg-rose-600 hover:bg-rose-500' },
            { id: 'meta' as const, title: 'Connect Instagram & Facebook', sub: 'Meta Graph API (Instagram Business + Facebook Pages)', color: 'bg-blue-600 hover:bg-blue-500' },
            { id: 'tiktok' as const, title: 'Connect TikTok', sub: 'TikTok Content Posting API v2 (OAuth 2.0 PKCE)', color: 'bg-slate-900 dark:bg-slate-700 hover:bg-slate-800' },
          ].map((btn) => (
            <div key={btn.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-col justify-between gap-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">{btn.title}</h3>
                <p className="text-xs text-slate-500 mt-1">{btn.sub}</p>
              </div>
              <button
                onClick={() => startOAuth(btn.id)}
                className={`inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-white text-xs font-semibold ${btn.color}`}
              >
                <Link2 className="w-4 h-4" /> Hubungkan via OAuth
              </button>
            </div>
          ))}
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-700 dark:text-slate-200">
            Akun Terhubung ({accounts.length})
          </div>
          {accounts.length === 0 ? (
            <div className="p-10 text-center text-xs text-slate-500">
              Belum ada akun media sosial terhubung pada workspace ini. Pastikan kredensial OAuth sudah diisi di menu <b>API Configuration</b>.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {accounts.map((a) => (
                <div key={a.id} className="p-4 flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-full bg-indigo-100 dark:bg-indigo-950 flex items-center justify-center text-xs font-bold uppercase text-indigo-700 dark:text-indigo-300">
                      {a.platform.slice(0, 2)}
                    </div>
                    <div>
                      <p className="text-sm font-semibold text-slate-900 dark:text-white">
                        {a.display_name} <span className="text-xs font-normal text-slate-500">({a.platform})</span>
                      </p>
                      <p className="text-xs text-slate-500">
                        Status Token: <b>{a.token_status}</b> · Eligibility: <b>{a.eligibility_status}</b> · Audit: <b>{a.audit_status}</b>
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {a.token_status === 'valid' ? (
                      <span className="inline-flex items-center gap-1 text-xs text-emerald-600"><CheckCircle2 className="w-3.5 h-3.5" /> Connected</span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs text-amber-600"><AlertTriangle className="w-3.5 h-3.5" /> {a.token_status}</span>
                    )}
                    {a.has_refresh_token && (
                      <button onClick={() => refreshToken(a.id)} className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs inline-flex items-center gap-1">
                        <RefreshCw className="w-3.5 h-3.5" /> Refresh
                      </button>
                    )}
                    <button onClick={() => disconnect(a.id)} className="px-2.5 py-1.5 rounded-lg border border-rose-200 dark:border-rose-900 text-rose-600 text-xs inline-flex items-center gap-1">
                      <Unlink className="w-3.5 h-3.5" /> Disconnect
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900 dark:text-white">Channel & Workspace Management</h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Kelola banyak brand tanpa batas. Pengaturan target audiens digunakan untuk bahasa, metadata, dan waktu publikasi (bukan manipulasi lokasi).
        </p>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        {workspaces.map((ws) => (
          <div key={ws.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-2">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">{ws.name}</h3>
                <p className="text-xs text-slate-500">{ws.niche}</p>
              </div>
              <button onClick={() => deleteWorkspace(ws.id, ws.name)} className="text-slate-400 hover:text-rose-500">
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
            <div className="flex flex-wrap gap-2 text-[11px] pt-1">
              <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800"><Globe className="w-3 h-3 inline mr-1" />{ws.target_audience}</span>
              <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800">{ws.language}</span>
              <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800">{ws.timezone}</span>
              <span className="px-2 py-0.5 rounded-md bg-indigo-50 dark:bg-indigo-950 text-indigo-600 dark:text-indigo-300">Folder: {ws.folder_name}</span>
            </div>
            <p className="text-[11px] text-slate-400 pt-1">
              Akun: {ws.stats.accounts} · Media: {ws.stats.media_files} · Posts: {ws.stats.posts}
            </p>
          </div>
        ))}
      </div>

      <form onSubmit={createWorkspace} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <Plus className="w-4 h-4 text-indigo-500" /> Tambah Workspace / Brand Baru
        </h3>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          <input required placeholder="Nama Brand (mis. TechDaily ID)" value={newWs.name} onChange={(e) => setNewWs({ ...newWs, name: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
          <input placeholder="Niche konten" value={newWs.niche} onChange={(e) => setNewWs({ ...newWs, niche: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
          <input placeholder="Target Audiens (mis. Indonesia)" value={newWs.target_audience} onChange={(e) => setNewWs({ ...newWs, target_audience: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
          <select value={newWs.language} onChange={(e) => setNewWs({ ...newWs, language: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
            <option value="Indonesian">Indonesian</option>
            <option value="English">English</option>
          </select>
          <select value={newWs.timezone} onChange={(e) => setNewWs({ ...newWs, timezone: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
            {TIMEZONES.map((tz) => <option key={tz} value={tz}>{tz}</option>)}
          </select>
          <input placeholder="Hashtag default (#brand #niche)" value={newWs.default_hashtags} onChange={(e) => setNewWs({ ...newWs, default_hashtags: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
        </div>
        <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold">
          Simpan Workspace Baru
        </button>
      </form>
    </div>
  );
}
