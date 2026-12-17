import React, { useEffect, useState } from 'react';
import { ScrollText, Settings, Database, Key, Save, Send } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../components/ui/Toast';

interface Props {
  mode: 'logs' | 'settings';
}

interface AuditLogRow {
  id: number;
  action: string;
  entity_type: string;
  entity_id: number | null;
  ip_address: string;
  details: Record<string, unknown>;
  created_at: string;
}

interface SettingRow {
  key: string;
  value: string;
  is_secret: boolean;
  has_value: boolean;
  description: string;
}

export function LogsAndSettingsPage({ mode }: Props) {
  const { pushToast } = useToast();
  const [logs, setLogs] = useState<AuditLogRow[]>([]);
  const [settings, setSettings] = useState<SettingRow[]>([]);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [extToken, setExtToken] = useState('');

  useEffect(() => {
    if (mode === 'logs') {
      apiFetch<{ logs: AuditLogRow[] }>('/api/v1/audit-logs').then((r) => setLogs(r.logs));
    } else {
      apiFetch<{ settings: SettingRow[] }>('/api/v1/settings').then((r) => {
        setSettings(r.settings);
        const m: Record<string, string> = {};
        for (const s of r.settings) m[s.key] = s.is_secret ? '' : s.value;
        setEdits(m);
      });
    }
  }, [mode]);

  if (mode === 'logs') {
    return (
      <div className="space-y-5">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <ScrollText className="w-6 h-6 text-indigo-500" /> Activity & Audit Logs
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">Rekam jejak autentikasi, konfigurasi API, upload, dan perubahan workspace.</p>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
              <tr>
                <th className="p-3">Waktu</th>
                <th className="p-3">Aksi</th>
                <th className="p-3">Entitas</th>
                <th className="p-3">IP</th>
                <th className="p-3">Detail</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="p-3 text-slate-500 whitespace-nowrap">{new Date(l.created_at).toLocaleString('id-ID')}</td>
                  <td className="p-3 font-mono font-semibold text-indigo-600 dark:text-indigo-400">{l.action}</td>
                  <td className="p-3">{l.entity_type} {l.entity_id ? `#${l.entity_id}` : ''}</td>
                  <td className="p-3 font-mono">{l.ip_address}</td>
                  <td className="p-3 font-mono text-[11px] text-slate-500">{JSON.stringify(l.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  const saveSettings = async () => {
    await apiFetch('/api/v1/settings', { method: 'PUT', body: JSON.stringify({ updates: edits }) });
    pushToast('success', 'Pengaturan Disimpan');
  };

  const generateExtToken = async () => {
    const res = await apiFetch<{ api_token: string }>('/api/v1/auth/extension-token', { method: 'POST' });
    setExtToken(res.api_token);
    pushToast('success', 'Token Ekstensi Dibuat', 'Salin token sekarang ke Chrome Extension SocialPilot Studio.');
  };

  const triggerBackup = async () => {
    try {
      const res = await apiFetch<{ download_url: string; backup_file: string }>('/api/v1/settings/backup', { method: 'POST' });
      pushToast('success', 'Backup Dibuat', res.backup_file);
      window.open(res.download_url, '_blank');
    } catch (err) {
      pushToast('error', 'Backup Gagal', err instanceof Error ? err.message : 'Error');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <Settings className="w-6 h-6 text-indigo-500" /> Settings
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">Pengaturan penyimpanan publik Meta, notifikasi Telegram/Email, token Chrome Extension, dan backup database.</p>
      </div>

      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <h3 className="text-sm font-bold text-slate-900 dark:text-white">Pengaturan Sistem & Notifikasi Eksternal</h3>
        <div className="grid md:grid-cols-2 gap-3 text-xs">
          {settings.map((s) => (
            <div key={s.key}>
              <label className="block font-semibold mb-1">{s.key}</label>
              <input
                type={s.is_secret ? 'password' : 'text'}
                value={edits[s.key] ?? ''}
                onChange={(e) => setEdits((prev) => ({ ...prev, [s.key]: e.target.value }))}
                placeholder={s.is_secret && s.has_value ? 'Terkonfigurasi (kosongkan jika tidak diubah)' : s.description}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
              />
              <p className="text-[10px] text-slate-400 mt-0.5">{s.description}</p>
            </div>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2 pt-2">
          <button onClick={saveSettings} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-semibold">
            <Save className="w-3.5 h-3.5" /> Simpan Pengaturan
          </button>
          <button
            onClick={async () => {
              const r = await apiFetch<{ ok: boolean; message: string }>('/api/v1/notifications/test-telegram', { method: 'POST' });
              pushToast(r.ok ? 'success' : 'error', 'Tes Telegram', r.message);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs"
          >
            <Send className="w-3.5 h-3.5" /> Tes Telegram
          </button>
          <button
            onClick={async () => {
              const r = await apiFetch<{ ok: boolean; message: string }>('/api/v1/notifications/test-email', { method: 'POST' });
              pushToast(r.ok ? 'success' : 'error', 'Tes Email SMTP', r.message);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs"
          >
            <Send className="w-3.5 h-3.5" /> Tes Email
          </button>
        </div>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Key className="w-4 h-4 text-indigo-500" /> Token Chrome Extension (Manifest V3)
          </h3>
          <p className="text-xs text-slate-500">Buat Bearer Token aman untuk menghubungkan ekstensi Chrome SocialPilot Studio ke backend Anda.</p>
          <button onClick={generateExtToken} className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-semibold">
            Buat / Reset Token Ekstensi
          </button>
          {extToken && (
            <div className="p-3 rounded-xl bg-slate-950 text-emerald-400 font-mono text-xs break-all select-all">
              {extToken}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Database className="w-4 h-4 text-emerald-500" /> Backup Database
          </h3>
          <p className="text-xs text-slate-500">Buat salinan cadangan database SQLite lokal secara aman ke folder <code>storage/backups/</code>.</p>
          <button onClick={triggerBackup} className="px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-semibold">
            Backup & Unduh Database
          </button>
        </div>
      </div>
    </div>
  );
}
