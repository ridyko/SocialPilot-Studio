import React, { useEffect, useState } from 'react';
import { KeyRound, Copy, CheckCircle2, AlertCircle, Save, FlaskConical } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { ApiConfigItem } from '../types';

const GUIDES: Record<string, { title: string; steps: string[] }> = {
  youtube: {
    title: 'Google Cloud Console — YouTube Data API v3 & Analytics',
    steps: [
      'Buka Google Cloud Console, buat project baru, lalu aktifkan YouTube Data API v3 dan YouTube Analytics API.',
      'Konfigurasi OAuth Consent Screen dan tambahkan akun Google Anda sebagai Test User (bila masih mode Testing).',
      'Buat OAuth 2.0 Client ID (tipe Web Application) dan salin Redirect URI di bawah ke Authorized redirect URIs.',
      'Tempel Client ID & Client Secret di form ini, klik Simpan, lalu hubungkan akun di menu Social Accounts.',
    ],
  },
  meta: {
    title: 'Meta for Developers — Instagram Graph API & Facebook Pages',
    steps: [
      'Buka developers.facebook.com, buat App bertipe Business.',
      'Tambahkan produk Facebook Login for Business & Instagram Graph API.',
      'Tambahkan Redirect URI di bawah ke Valid OAuth Redirect URIs.',
      'Pastikan akun Instagram berstatus Business dan terhubung ke Facebook Page.',
    ],
  },
  tiktok: {
    title: 'TikTok for Developers — Content Posting API v2',
    steps: [
      'Buka developers.tiktok.com, buat aplikasi baru dan aktifkan Login Kit + Content Posting API.',
      'Tambahkan Redirect URI di bawah pada konfigurasi Login Kit.',
      'Aplikasi yang belum lolos audit hanya dapat Direct Post dengan status SELF_ONLY; gunakan mode Inbox/Draft atau ajukan Audit di portal TikTok.',
    ],
  },
  gemini: {
    title: 'Google AI Studio — Gemini API',
    steps: [
      'Buka aistudio.google.com dan buat API Key.',
      'Tempel API Key di bawah (disimpan terenkripsi Fernet di backend, tidak pernah dikirim ke frontend).',
      'Pilih model (rekomendasi: gemini-2.5-flash) lalu klik Test Connection.',
    ],
  },
};

export function ApiConfigPage() {
  const { pushToast } = useToast();
  const [configs, setConfigs] = useState<ApiConfigItem[]>([]);
  const [drafts, setDrafts] = useState<Record<string, { client_id: string; client_secret: string; redirect_uri: string; scopes: string; model_name: string; app_review_status: string; audit_status: string }>>({});

  const load = async () => {
    const res = await apiFetch<{ configurations: ApiConfigItem[] }>('/api/v1/api-config');
    setConfigs(res.configurations);
    const map: typeof drafts = {};
    for (const c of res.configurations) {
      map[c.provider] = {
        client_id: c.client_id,
        client_secret: '',
        redirect_uri: c.redirect_uri,
        scopes: c.scopes,
        model_name: c.model_name,
        app_review_status: c.app_review_status,
        audit_status: c.audit_status,
      };
    }
    setDrafts(map);
  };

  useEffect(() => {
    load();
  }, []);

  const saveProvider = async (provider: string) => {
    const d = drafts[provider];
    try {
      await apiFetch(`/api/v1/api-config/${provider}`, {
        method: 'PUT',
        body: JSON.stringify(d),
      });
      pushToast('success', `${provider.toUpperCase()} Disimpan`, 'Kredensial disimpan terenkripsi di backend.');
      await load();
    } catch (err) {
      pushToast('error', 'Gagal Menyimpan', err instanceof Error ? err.message : 'Error');
    }
  };

  const testProvider = async (provider: string) => {
    try {
      const res = await apiFetch<{ ok: boolean; message: string }>(`/api/v1/api-config/${provider}/test`, { method: 'POST' });
      pushToast(res.ok ? 'success' : 'error', `Test ${provider.toUpperCase()}`, res.message);
      await load();
    } catch (err) {
      pushToast('error', 'Test Gagal', err instanceof Error ? err.message : 'Error');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <KeyRound className="w-6 h-6 text-indigo-500" /> API Configuration
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Semua Client Secret dan API Key dienkripsi dengan Fernet di backend dan tidak pernah ditampilkan terbuka.
        </p>
      </div>

      <div className="grid xl:grid-cols-2 gap-5">
        {configs.map((c) => {
          const d = drafts[c.provider];
          if (!d) return null;
          const guide = GUIDES[c.provider];
          const setField = (k: string, v: string) =>
            setDrafts((prev) => ({ ...prev, [c.provider]: { ...prev[c.provider], [k]: v } }));

          return (
            <div key={c.provider} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-base font-bold uppercase text-slate-900 dark:text-white">{c.provider}</h3>
                  <p className="text-[11px] text-slate-500">{guide?.title}</p>
                </div>
                <span className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold ${
                  c.last_test_status === 'ok'
                    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
                    : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                }`}>
                  {c.last_test_status === 'ok' ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
                  {c.has_secret ? `Terkonfigurasi (${c.secret_masked})` : 'Belum Diisi'}
                </span>
              </div>

              <div className="space-y-2.5 text-xs">
                {c.provider !== 'gemini' && (
                  <div>
                    <label className="block font-medium mb-1">{c.provider === 'tiktok' ? 'Client Key' : c.provider === 'meta' ? 'App ID' : 'Client ID'}</label>
                    <input value={d.client_id} onChange={(e) => setField('client_id', e.target.value)} className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
                  </div>
                )}

                <div>
                  <label className="block font-medium mb-1">
                    {c.provider === 'gemini' ? 'Gemini API Key' : c.provider === 'meta' ? 'App Secret' : 'Client Secret'}
                  </label>
                  <input
                    type="password"
                    value={d.client_secret}
                    onChange={(e) => setField('client_secret', e.target.value)}
                    placeholder={c.has_secret ? `Kosongkan jika tidak ingin mengubah (${c.secret_masked})` : 'Masukkan secret baru...'}
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
                  />
                </div>

                {c.provider === 'gemini' ? (
                  <div>
                    <label className="block font-medium mb-1">Model Gemini</label>
                    <select value={d.model_name} onChange={(e) => setField('model_name', e.target.value)} className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                      <option value="gemini-2.5-flash">gemini-2.5-flash (Recommended)</option>
                      <option value="gemini-2.5-pro">gemini-2.5-pro</option>
                      <option value="gemini-2.0-flash">gemini-2.0-flash</option>
                    </select>
                  </div>
                ) : (
                  <>
                    <div>
                      <label className="block font-medium mb-1">OAuth Redirect URI</label>
                      <div className="flex gap-2">
                        <input value={d.redirect_uri} onChange={(e) => setField('redirect_uri', e.target.value)} className="flex-1 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 font-mono text-[11px]" />
                        <button
                          type="button"
                          onClick={() => { navigator.clipboard.writeText(d.redirect_uri); pushToast('info', 'Redirect URI Disalin'); }}
                          className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700"
                        >
                          <Copy className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="block font-medium mb-1">App Review Status</label>
                        <select value={d.app_review_status} onChange={(e) => setField('app_review_status', e.target.value)} className="w-full px-2.5 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                          <option value="development">Development / Testing</option>
                          <option value="in_review">In Review</option>
                          <option value="approved">Approved (Live)</option>
                        </select>
                      </div>
                      <div>
                        <label className="block font-medium mb-1">Audit Status</label>
                        <select value={d.audit_status} onChange={(e) => setField('audit_status', e.target.value)} className="w-full px-2.5 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                          <option value="unaudited">Unaudited (Restricted)</option>
                          <option value="submitted">Submitted</option>
                          <option value="approved">Audit Approved</option>
                        </select>
                      </div>
                    </div>
                  </>
                )}
              </div>

              {guide && (
                <details className="rounded-xl bg-slate-50 dark:bg-slate-950 p-3 text-xs">
                  <summary className="cursor-pointer font-semibold text-indigo-600 dark:text-indigo-400">Panduan Setup Langkah-demi-Langkah</summary>
                  <ol className="list-decimal list-inside space-y-1 mt-2 text-slate-600 dark:text-slate-400">
                    {guide.steps.map((s, i) => <li key={i}>{s}</li>)}
                  </ol>
                </details>
              )}

              {c.last_test_message && (
                <p className="text-[11px] text-slate-500">{c.last_test_message}</p>
              )}

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button onClick={() => testProvider(c.provider)} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold">
                  <FlaskConical className="w-3.5 h-3.5" /> Test Connection
                </button>
                <button onClick={() => saveProvider(c.provider)} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold">
                  <Save className="w-3.5 h-3.5" /> Simpan Konfigurasi
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
