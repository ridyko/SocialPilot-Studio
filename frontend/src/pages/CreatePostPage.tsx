import React, { useEffect, useState } from 'react';
import {
  Sparkles,
  Upload,
  CheckCircle2,
  ShieldCheck,
  Calendar,
  Save,
  Send,
  Film,
  AlertTriangle,
} from 'lucide-react';
import { apiFetch, formatBytes, formatDuration } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { MediaFileItem, PageId, SocialAccount, Workspace } from '../types';

interface Props {
  workspace: Workspace | null;
  onNavigate?: (page: PageId) => void;
}

const PLATFORMS = ['youtube', 'instagram', 'tiktok', 'facebook'] as const;
type PlatformKey = (typeof PLATFORMS)[number];

interface TargetState {
  enabled: boolean;
  social_account_id: number | null;
  content_format: string;
  title: string;
  description: string;
  caption: string;
  hashtags: string;
  privacy_status: string;
  made_for_kids: boolean;
  category_id: string;
  playlist_id: string;
  allow_comments: boolean;
  allow_duet: boolean;
  allow_stitch: boolean;
  tiktok_publish_mode: 'inbox' | 'direct' | 'manual';
  branded_content: boolean;
  your_brand: boolean;
  custom_thumbnail_media_id: number | null;
  custom_thumbnail_preview: string | null;
  scheduled_at: string;
}

export function CreatePostPage({ workspace, onNavigate }: Props) {
  const { pushToast } = useToast();
  const [mediaList, setMediaList] = useState<MediaFileItem[]>([]);
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [selectedMediaId, setSelectedMediaId] = useState<number | null>(null);
  const [baseTitle, setBaseTitle] = useState('');
  const [baseDescription, setBaseDescription] = useState('');
  const [transcript, setTranscript] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [showReviewModal, setShowReviewModal] = useState(false);
  const [pendingAction, setPendingAction] = useState<'draft' | 'publish_now' | 'schedule'>('publish_now');
  const [consentChecked, setConsentChecked] = useState(false);

  const [targets, setTargets] = useState<Record<PlatformKey, TargetState>>({
    youtube: {
      enabled: true, social_account_id: null, content_format: 'short', title: '', description: '', caption: '',
      hashtags: '', privacy_status: 'private', made_for_kids: false, category_id: '22', playlist_id: '',
      allow_comments: true, allow_duet: true, allow_stitch: true, tiktok_publish_mode: 'inbox',
      branded_content: false, your_brand: false, custom_thumbnail_media_id: null, custom_thumbnail_preview: null, scheduled_at: '',
    },
    instagram: {
      enabled: false, social_account_id: null, content_format: 'reel', title: '', description: '', caption: '',
      hashtags: '', privacy_status: 'public', made_for_kids: false, category_id: '22', playlist_id: '',
      allow_comments: true, allow_duet: true, allow_stitch: true, tiktok_publish_mode: 'inbox',
      branded_content: false, your_brand: false, custom_thumbnail_media_id: null, custom_thumbnail_preview: null, scheduled_at: '',
    },
    tiktok: {
      enabled: false, social_account_id: null, content_format: 'short', title: '', description: '', caption: '',
      hashtags: '', privacy_status: 'SELF_ONLY', made_for_kids: false, category_id: '22', playlist_id: '',
      allow_comments: true, allow_duet: true, allow_stitch: true, tiktok_publish_mode: 'inbox',
      branded_content: false, your_brand: false, custom_thumbnail_media_id: null, custom_thumbnail_preview: null, scheduled_at: '',
    },
    facebook: {
      enabled: false, social_account_id: null, content_format: 'reel', title: '', description: '', caption: '',
      hashtags: '', privacy_status: 'public', made_for_kids: false, category_id: '22', playlist_id: '',
      allow_comments: true, allow_duet: true, allow_stitch: true, tiktok_publish_mode: 'inbox',
      branded_content: false, your_brand: false, custom_thumbnail_media_id: null, custom_thumbnail_preview: null, scheduled_at: '',
    },
  });

  useEffect(() => {
    if (!workspace) return;
    apiFetch<{ media: MediaFileItem[] }>(`/api/v1/media?workspace_id=${workspace.id}`).then((r) => setMediaList(r.media));
    apiFetch<{ accounts: SocialAccount[] }>(`/api/v1/accounts?workspace_id=${workspace.id}`).then((r) => {
      setAccounts(r.accounts);
      setTargets((prev) => {
        const next = { ...prev };
        for (const p of PLATFORMS) {
          const firstAcct = r.accounts.find((a) => a.platform === p && a.is_active);
          next[p] = {
            ...next[p],
            social_account_id: firstAcct ? firstAcct.id : null,
            hashtags: next[p].hashtags || workspace.default_hashtags,
          };
        }
        return next;
      });
    });
  }, [workspace?.id]);

  const selectedMedia = mediaList.find((m) => m.id === selectedMediaId) || null;
  const enabledPlatforms = PLATFORMS.filter((p) => targets[p].enabled);
  const readyThumbnails = mediaList.filter((m) => m.media_kind === 'image' && !(m.used_platforms || []).includes('youtube'));
  const readyVideos = mediaList.filter((m) => {
    if (m.media_kind !== 'video') return false;
    if (enabledPlatforms.length === 0) return m.usage_status === 'ready';
    const used = m.used_platforms || [];
    return enabledPlatforms.some((p) => !used.includes(p));
  });

  const handleQuickUpload = async (files: FileList | null) => {
    if (!files || !files[0] || !workspace) return;
    const fd = new FormData();
    fd.append('workspace_id', String(workspace.id));
    fd.append('file', files[0]);
    try {
      const res = await apiFetch<{ media: MediaFileItem }>('/api/v1/media/upload', { method: 'POST', body: fd });
      setMediaList((prev) => [res.media, ...prev.filter((m) => m.id !== res.media.id)]);
      setSelectedMediaId(res.media.id);
      if (!baseTitle) setBaseTitle(res.media.original_filename.replace(/\.[^/.]+$/, '').replace(/[_-]+/g, ' '));
      pushToast('success', 'Video Siap', `${res.media.original_filename} tervalidasi.`);
    } catch (err) {
      pushToast('error', 'Upload Gagal', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleAiFill = async () => {
    if (!workspace) return;
    setAiLoading(true);
    try {
      const res = await apiFetch<{ result: Record<string, unknown> }>('/api/v1/ai/generate', {
        method: 'POST',
        body: JSON.stringify({
          workspace_id: workspace.id,
          task: 'full_metadata',
          filename: selectedMedia?.original_filename || baseTitle,
          description: baseDescription || baseTitle,
          transcript,
        }),
      });
      const r = res.result;
      const aiTitle = String(r.title || baseTitle);
      const aiDesc = String(r.description || baseDescription);
      const aiCaption = String(r.caption || aiDesc);
      const aiTags = Array.isArray(r.hashtags) ? r.hashtags.join(' ') : workspace.default_hashtags;
      setBaseTitle(aiTitle);
      setBaseDescription(aiDesc);
      setTargets((prev) => {
        const next = { ...prev };
        for (const p of PLATFORMS) {
          next[p] = { ...next[p], title: aiTitle, description: aiDesc, caption: aiCaption, hashtags: aiTags };
        }
        return next;
      });
      pushToast('success', 'Metadata AI Siap', 'Anda dapat mengedit semua teks sebelum publikasi.');
    } catch (err) {
      pushToast('error', 'AI Assistant', err instanceof Error ? err.message : 'Gagal menghubungi Gemini API');
    } finally {
      setAiLoading(false);
    }
  };

  const openReview = (action: 'draft' | 'publish_now' | 'schedule') => {
    if (enabledPlatforms.length === 0) {
      pushToast('warning', 'Pilih Platform', 'Aktifkan minimal satu platform tujuan.');
      return;
    }
    if (action === 'draft') {
      submitPost('draft', false);
      return;
    }
    setPendingAction(action);
    setConsentChecked(false);
    setShowReviewModal(true);
  };

  const submitPost = async (action: 'draft' | 'publish_now' | 'schedule', confirmed: boolean) => {
    if (!workspace) return;
    setSubmitting(true);
    try {
      const payload = {
        workspace_id: workspace.id,
        media_file_id: selectedMediaId,
        title: baseTitle,
        description: baseDescription,
        transcript,
        action,
        user_consent_confirmed: confirmed,
        targets: enabledPlatforms.map((p) => ({
          platform: p,
          social_account_id: targets[p].social_account_id,
          content_format: targets[p].content_format,
          title: targets[p].title || baseTitle,
          description: targets[p].description || baseDescription,
          caption: targets[p].caption || baseDescription,
          hashtags: targets[p].hashtags,
          privacy_status: targets[p].privacy_status,
          made_for_kids: targets[p].made_for_kids,
          category_id: targets[p].category_id,
          playlist_id: targets[p].playlist_id,
          allow_comments: targets[p].allow_comments,
          allow_duet: targets[p].allow_duet,
          allow_stitch: targets[p].allow_stitch,
          tiktok_publish_mode: targets[p].tiktok_publish_mode,
          commercial_content: {
            branded_content: targets[p].branded_content,
            your_brand: targets[p].your_brand,
          },
          custom_thumbnail_media_id: targets[p].custom_thumbnail_media_id,
          scheduled_at: targets[p].scheduled_at || null,
          timezone: workspace.timezone,
        })),
      };
      await apiFetch('/api/v1/posts', { method: 'POST', body: JSON.stringify(payload) });
      setShowReviewModal(false);
      pushToast(
        'success',
        action === 'draft' ? 'Draft Disimpan' : action === 'schedule' ? 'Post Dijadwalkan' : 'Masuk Antrean Upload',
        `Berhasil memproses ${enabledPlatforms.length} target platform.`
      );
      if (action !== 'draft' && onNavigate) {
        onNavigate('queue');
      }
    } catch (err) {
      pushToast('error', 'Gagal Menyimpan Post', err instanceof Error ? err.message : 'Error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white">Universal Post Composer</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Unggah satu video dan sesuaikan metadata, privasi, serta jadwal berbeda untuk setiap platform.
          </p>
        </div>
        <button
          onClick={handleAiFill}
          disabled={aiLoading}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-white text-xs font-semibold shadow-md"
        >
          <Sparkles className="w-4 h-4" /> {aiLoading ? 'Menghasilkan dengan Gemini...' : 'Bantu Isi Metadata (Gemini AI)'}
        </button>
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Left: Media & Base Details */}
        <div className="lg:col-span-5 space-y-4">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
              <Film className="w-4 h-4 text-indigo-500" /> 1. Pilih atau Unggah Video
            </h3>
            <label className="block cursor-pointer rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-4 text-center hover:border-indigo-500 transition">
              <input type="file" accept="video/*,image/*" className="hidden" onChange={(e) => handleQuickUpload(e.target.files)} />
              <Upload className="w-5 h-5 text-indigo-500 mx-auto mb-1" />
              <span className="text-xs font-medium text-slate-700 dark:text-slate-300">Unggah file baru dari komputer</span>
            </label>
            <select
              value={selectedMediaId || ''}
              onChange={(e) => setSelectedMediaId(e.target.value ? Number(e.target.value) : null)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            >
              <option value="">
                — Atau pilih video siap posting ({readyVideos.length}) —
              </option>
              {readyVideos.map((m) => {
                const used = m.used_platforms || [];
                const suffix = used.length > 0 ? ` [Sudah: ${used.join(', ')}]` : '';
                return (
                  <option key={m.id} value={m.id}>
                    {m.original_filename} ({m.aspect_ratio}, {formatDuration(m.duration_sec)}){suffix}
                  </option>
                );
              })}
            </select>

            {selectedMedia && (
              <div className="space-y-2 pt-2">
                <div className="rounded-xl overflow-hidden bg-black flex justify-center max-h-64">
                  {selectedMedia.media_kind === 'video' ? (
                    <video src={selectedMedia.stream_url} controls className="max-h-64" />
                  ) : (
                    <img src={selectedMedia.stream_url} alt={selectedMedia.original_filename} className="max-h-64" />
                  )}
                </div>
                <div className="grid grid-cols-3 gap-2 text-[11px] text-center">
                  <div className="rounded-lg bg-slate-100 dark:bg-slate-800 p-1.5">
                    <span className="text-slate-400 block">Resolusi</span>
                    <b>{selectedMedia.width}×{selectedMedia.height}</b>
                  </div>
                  <div className="rounded-lg bg-slate-100 dark:bg-slate-800 p-1.5">
                    <span className="text-slate-400 block">Rasio / Durasi</span>
                    <b>{selectedMedia.aspect_ratio} · {formatDuration(selectedMedia.duration_sec)}</b>
                  </div>
                  <div className="rounded-lg bg-slate-100 dark:bg-slate-800 p-1.5">
                    <span className="text-slate-400 block">Ukuran</span>
                    <b>{formatBytes(selectedMedia.file_size_bytes)}</b>
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">2. Metadata Utama</h3>
            <input
              value={baseTitle}
              onChange={(e) => setBaseTitle(e.target.value)}
              placeholder="Judul utama konten..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            />
            <textarea
              rows={3}
              value={baseDescription}
              onChange={(e) => setBaseDescription(e.target.value)}
              placeholder="Deskripsi atau konteks video (digunakan juga oleh Gemini AI)..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            />
            <textarea
              rows={2}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder="Transkrip video (opsional, membantu akurasi Gemini AI)..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            />
          </div>
        </div>

        {/* Right: Platform-Specific Metadata */}
        <div className="lg:col-span-7 space-y-4">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-4">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">3. Pilih Platform & Pengaturan Spesifik</h3>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {PLATFORMS.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setTargets((prev) => ({ ...prev, [p]: { ...prev[p], enabled: !prev[p].enabled } }))}
                  className={`px-3 py-2.5 rounded-xl border text-xs font-semibold capitalize transition ${
                    targets[p].enabled
                      ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-950/50 text-indigo-700 dark:text-indigo-300'
                      : 'border-slate-200 dark:border-slate-800 text-slate-500'
                  }`}
                >
                  {targets[p].enabled ? '✓ ' : ''}{p}
                </button>
              ))}
            </div>

            <div className="space-y-4">
              {enabledPlatforms.map((p) => {
                const t = targets[p];
                const platAccounts = accounts.filter((a) => a.platform === p);
                const updateT = (patch: Partial<TargetState>) =>
                  setTargets((prev) => ({ ...prev, [p]: { ...prev[p], ...patch } }));

                return (
                  <div key={p} className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3 bg-slate-50/50 dark:bg-slate-950/40">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-bold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">{p}</span>
                      <select
                        value={t.social_account_id || ''}
                        onChange={(e) => updateT({ social_account_id: e.target.value ? Number(e.target.value) : null })}
                        className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                      >
                        <option value="">
                          {platAccounts.length === 0 ? `Belum ada akun ${p} terhubung` : `Pilih akun ${p}...`}
                        </option>
                        {platAccounts.map((a) => (
                          <option key={a.id} value={a.id}>{a.display_name} ({a.connection_status})</option>
                        ))}
                      </select>
                    </div>

                    <div className="grid sm:grid-cols-2 gap-2.5">
                      <input
                        value={t.title}
                        onChange={(e) => updateT({ title: e.target.value })}
                        placeholder={`Judul ${p} (kosongkan = ikut judul utama)`}
                        className="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                      />
                      <input
                        type="datetime-local"
                        value={t.scheduled_at}
                        onChange={(e) => updateT({ scheduled_at: e.target.value })}
                        className="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                      />
                    </div>

                    <textarea
                      rows={2}
                      value={p === 'youtube' ? t.description : t.caption}
                      onChange={(e) => updateT(p === 'youtube' ? { description: e.target.value } : { caption: e.target.value })}
                      placeholder={p === 'youtube' ? 'Deskripsi YouTube...' : `Caption ${p}...`}
                      className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                    />
                    <input
                      value={t.hashtags}
                      onChange={(e) => updateT({ hashtags: e.target.value })}
                      placeholder="#hashtag1 #hashtag2"
                      className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                    />

                    {/* Platform-specific controls */}
                    {p === 'youtube' && (
                      <div className="space-y-2.5 text-xs">
                        <div className="flex flex-wrap items-center gap-3">
                          <select
                            value={t.privacy_status}
                            onChange={(e) => updateT({ privacy_status: e.target.value })}
                            className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                          >
                            <option value="private">Private</option>
                            <option value="unlisted">Unlisted</option>
                            <option value="public">Public</option>
                          </select>
                          <select
                            value={t.content_format}
                            onChange={(e) => updateT({ content_format: e.target.value })}
                            className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                          >
                            <option value="short">YouTube Shorts</option>
                            <option value="video">Video Panjang</option>
                          </select>
                          <label className="inline-flex items-center gap-1.5">
                            <input type="checkbox" checked={t.made_for_kids} onChange={(e) => updateT({ made_for_kids: e.target.checked })} />
                            Made for Kids
                          </label>
                        </div>
                        <div className="flex flex-wrap items-center gap-2.5 pt-1">
                          <select
                            value={t.custom_thumbnail_media_id || ''}
                            onChange={(e) => {
                              const id = e.target.value ? Number(e.target.value) : null;
                              const img = mediaList.find((m) => m.id === id);
                              updateT({
                                custom_thumbnail_media_id: id,
                                custom_thumbnail_preview: img ? img.stream_url : null,
                              });
                            }}
                            className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 max-w-[260px]"
                          >
                            <option value="">— Pilih Thumbnail dari Media Library ({readyThumbnails.length}) —</option>
                            {readyThumbnails.map((img) => (
                              <option key={img.id} value={img.id}>
                                {img.original_filename}
                              </option>
                            ))}
                          </select>
                          <label className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-dashed border-slate-300 dark:border-slate-700 cursor-pointer hover:border-indigo-500 bg-white dark:bg-slate-900">
                            <Upload className="w-3.5 h-3.5 text-indigo-500" />
                            <span>{t.custom_thumbnail_media_id ? 'Atau Upload Baru' : 'Atau Upload Baru (JPG/PNG)'}</span>
                            <input
                              type="file"
                              accept="image/jpeg,image/png"
                              className="hidden"
                              onChange={async (e) => {
                                const f = e.target.files?.[0];
                                if (!f || !workspace) return;
                                const fd = new FormData();
                                fd.append('workspace_id', String(workspace.id));
                                fd.append('file', f);
                                try {
                                  const res = await apiFetch<{ media: MediaFileItem }>('/api/v1/media/upload', { method: 'POST', body: fd });
                                  setMediaList((prev) => [res.media, ...prev.filter((m) => m.id !== res.media.id)]);
                                  updateT({
                                    custom_thumbnail_media_id: res.media.id,
                                    custom_thumbnail_preview: res.media.stream_url,
                                  });
                                  pushToast('success', 'Thumbnail Siap', `${f.name} akan diunggah ke YouTube bersama video.`);
                                } catch (err) {
                                  pushToast('error', 'Upload Thumbnail Gagal', err instanceof Error ? err.message : 'Error');
                                }
                              }}
                            />
                          </label>
                          {t.custom_thumbnail_preview && (
                            <div className="flex items-center gap-1.5">
                              <img src={t.custom_thumbnail_preview} alt="Thumbnail preview" className="h-12 w-auto rounded-lg border border-slate-700" />
                              <button
                                type="button"
                                onClick={() => updateT({ custom_thumbnail_media_id: null, custom_thumbnail_preview: null })}
                                className="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-[10px] hover:bg-rose-600 hover:text-white"
                                title="Hapus pilihan thumbnail"
                              >
                                ×
                              </button>
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    {p === 'tiktok' && (
                      <div className="space-y-2 text-xs">
                        <div className="flex flex-wrap items-center gap-2">
                          <select
                            value={t.tiktok_publish_mode}
                            onChange={(e) => updateT({ tiktok_publish_mode: e.target.value as 'inbox' | 'direct' | 'manual' })}
                            className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                          >
                            <option value="inbox">TikTok Inbox / Draft (Disarankan jika belum diaudit)</option>
                            <option value="direct">Direct Post (Wajib lolos audit untuk Public)</option>
                            <option value="manual">Tandai Manual Publishing</option>
                          </select>
                          <select
                            value={t.privacy_status}
                            onChange={(e) => updateT({ privacy_status: e.target.value })}
                            className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                          >
                            <option value="SELF_ONLY">Private (SELF_ONLY)</option>
                            <option value="MUTUAL_FOLLOW_FRIENDS">Friends</option>
                            <option value="PUBLIC_TO_EVERYONE">Public (Butuh Audit TikTok)</option>
                          </select>
                        </div>
                        <div className="flex flex-wrap gap-4">
                          <label className="inline-flex items-center gap-1.5">
                            <input type="checkbox" checked={t.allow_comments} onChange={(e) => updateT({ allow_comments: e.target.checked })} /> Comments
                          </label>
                          <label className="inline-flex items-center gap-1.5">
                            <input type="checkbox" checked={t.allow_duet} onChange={(e) => updateT({ allow_duet: e.target.checked })} /> Duet
                          </label>
                          <label className="inline-flex items-center gap-1.5">
                            <input type="checkbox" checked={t.allow_stitch} onChange={(e) => updateT({ allow_stitch: e.target.checked })} /> Stitch
                          </label>
                          <label className="inline-flex items-center gap-1.5">
                            <input type="checkbox" checked={t.branded_content} onChange={(e) => updateT({ branded_content: e.target.checked })} /> Branded Content
                          </label>
                          <label className="inline-flex items-center gap-1.5">
                            <input type="checkbox" checked={t.your_brand} onChange={(e) => updateT({ your_brand: e.target.checked })} /> Promosi Brand Sendiri
                          </label>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Action Buttons */}
            <div className="flex flex-wrap items-center justify-end gap-3 pt-3 border-t border-slate-200 dark:border-slate-800">
              <button
                type="button"
                onClick={() => openReview('draft')}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-semibold"
              >
                <Save className="w-4 h-4" /> Simpan Draft
              </button>
              <button
                type="button"
                onClick={() => openReview('schedule')}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold"
              >
                <Calendar className="w-4 h-4" /> Jadwalkan Post
              </button>
              <button
                type="button"
                onClick={() => openReview('publish_now')}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-md"
              >
                <Send className="w-4 h-4" /> Review & Publikasikan
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Mandatory Review & User Consent Modal */}
      {showReviewModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 space-y-4 shadow-2xl">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="w-6 h-6 text-indigo-500" />
              <h3 className="text-base font-bold text-slate-900 dark:text-white">Review & Persetujuan Publikasi</h3>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-slate-950 p-3.5 text-xs space-y-2">
              <p><b>Media:</b> {selectedMedia ? selectedMedia.original_filename : 'Belum dipilih'}</p>
              <p><b>Judul:</b> {baseTitle || '—'}</p>
              <p><b>Target Platform:</b> {enabledPlatforms.map((p) => `${p.toUpperCase()} (${targets[p].privacy_status})`).join(', ')}</p>
              <p><b>Aksi:</b> {pendingAction === 'schedule' ? 'Jadwalkan via Persistent Scheduler' : 'Masukkan ke Upload Queue sekarang'}</p>
            </div>
            <div className="rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 p-3 text-xs text-amber-900 dark:text-amber-200 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>
                Status publikasi akhir mengikuti kebijakan resmi masing-masing platform (termasuk pembatasan audit YouTube/TikTok/Meta).
              </span>
            </div>
            <label className="flex items-start gap-2.5 text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => setConsentChecked(e.target.checked)}
                className="mt-0.5 accent-indigo-600"
              />
              <span>
                Saya telah meninjau video, caption, hashtag, pengaturan privasi, dan menyetujui pengiriman konten ini melalui API resmi platform terkait.
              </span>
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setShowReviewModal(false)}
                className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-semibold"
              >
                Batal
              </button>
              <button
                disabled={!consentChecked || submitting}
                onClick={() => submitPost(pendingAction, true)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-white text-xs font-semibold"
              >
                <CheckCircle2 className="w-4 h-4" /> {submitting ? 'Memproses...' : 'Setujui & Lanjutkan'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
