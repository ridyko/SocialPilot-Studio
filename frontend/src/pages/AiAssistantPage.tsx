import React, { useState } from 'react';
import { Sparkles, Copy, ShieldCheck } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { Workspace } from '../types';

interface Props {
  workspace: Workspace | null;
}

const TASKS = [
  { id: 'full_metadata', label: 'Paket Lengkap (Title, Desc, Caption, Hashtags, SEO, Hooks, CTA)' },
  { id: 'title', label: 'AI Title Generator' },
  { id: 'description', label: 'AI Description Generator' },
  { id: 'caption', label: 'AI Caption Generator' },
  { id: 'hashtags', label: 'AI Hashtag Generator' },
  { id: 'seo_keywords', label: 'AI SEO Keywords' },
  { id: 'hooks', label: 'AI Hook Generator' },
  { id: 'cta', label: 'AI Call to Action' },
  { id: 'translation', label: 'Automatic Translation (ID <-> EN)' },
  { id: 'grammar_correction', label: 'Grammar Correction' },
  { id: 'summary', label: 'Content Summary' },
];

export function AiAssistantPage({ workspace }: Props) {
  const { pushToast } = useToast();
  const [task, setTask] = useState('full_metadata');
  const [platform, setPlatform] = useState('all');
  const [targetLanguage, setTargetLanguage] = useState(workspace?.language || 'Indonesian');
  const [filename, setFilename] = useState('');
  const [description, setDescription] = useState('');
  const [transcript, setTranscript] = useState('');
  const [loading, setLoading] = useState(false);
  const [resultText, setResultText] = useState('');

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!workspace) return;
    setLoading(true);
    try {
      const res = await apiFetch<{ result: Record<string, unknown>; model: string }>('/api/v1/ai/generate', {
        method: 'POST',
        body: JSON.stringify({
          workspace_id: workspace.id,
          task,
          platform,
          target_language: targetLanguage,
          filename,
          description,
          transcript,
        }),
      });
      setResultText(JSON.stringify(res.result, null, 2));
      pushToast('success', 'Selesai', `Dihasilkan oleh ${res.model}. Silakan edit sesuai kebutuhan.`);
    } catch (err) {
      pushToast('error', 'Gemini AI Error', err instanceof Error ? err.message : 'Error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <Sparkles className="w-6 h-6 text-violet-500" /> AI Content Assistant (Gemini)
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Didukung Google Gemini API resmi. Tidak mengarang klaim faktual dan tidak menjanjikan viralitas.
        </p>
      </div>

      <div className="rounded-xl bg-indigo-50/70 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-900 p-3 flex items-center gap-2.5 text-xs text-indigo-900 dark:text-indigo-200">
        <ShieldCheck className="w-4 h-4 shrink-0" />
        <span>Konteks aktif: <b>{workspace?.name}</b> ({workspace?.niche} · {workspace?.language} · {workspace?.target_audience})</span>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <form onSubmit={handleGenerate} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3.5 text-xs">
          <div>
            <label className="block font-semibold mb-1">Mode AI</label>
            <select value={task} onChange={(e) => setTask(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
              {TASKS.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-semibold mb-1">Platform</label>
              <select value={platform} onChange={(e) => setPlatform(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                <option value="all">Semua Platform</option>
                <option value="youtube">YouTube</option>
                <option value="instagram">Instagram</option>
                <option value="tiktok">TikTok</option>
                <option value="facebook">Facebook</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold mb-1">Bahasa Output</label>
              <select value={targetLanguage} onChange={(e) => setTargetLanguage(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                <option value="Indonesian">Bahasa Indonesia</option>
                <option value="English">English</option>
              </select>
            </div>
          </div>
          <input value={filename} onChange={(e) => setFilename(e.target.value)} placeholder="Nama file video (mis. cara_kerja_baterai_solid_state.mp4)" className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
          <textarea rows={4} required value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Jelaskan isi video secara faktual..." className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
          <textarea rows={3} value={transcript} onChange={(e) => setTranscript(e.target.value)} placeholder="Transkrip video (opsional)..." className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
          <button type="submit" disabled={loading} className="w-full py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-white font-semibold">
            {loading ? 'Memanggil Gemini API...' : 'Generate Metadata'}
          </button>
        </form>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Hasil AI (Dapat Diedit)</h3>
            {resultText && (
              <button
                onClick={() => { navigator.clipboard.writeText(resultText); pushToast('info', 'Disalin ke clipboard'); }}
                className="inline-flex items-center gap-1 text-xs text-indigo-500 hover:underline"
              >
                <Copy className="w-3.5 h-3.5" /> Salin
              </button>
            )}
          </div>
          <textarea
            rows={16}
            value={resultText}
            onChange={(e) => setResultText(e.target.value)}
            placeholder="Hasil metadata dari Gemini API akan muncul di sini dan dapat diedit bebas sebelum digunakan."
            className="flex-1 w-full p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-xs"
          />
        </div>
      </div>
    </div>
  );
}
