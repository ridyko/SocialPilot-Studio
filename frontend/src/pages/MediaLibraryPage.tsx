import React, { useEffect, useRef, useState } from 'react';
import {
  UploadCloud,
  Grid,
  List,
  Search,
  Trash2,
  Play,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  HardDrive,
  Sliders,
  X,
} from 'lucide-react';
import { apiFetch, formatBytes, formatDuration } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { MediaFileItem, Workspace } from '../types';

interface Props {
  workspace: Workspace | null;
}

export function MediaLibraryPage({ workspace }: Props) {
  const { pushToast } = useToast();
  const [items, setItems] = useState<MediaFileItem[]>([]);
  const [storage, setStorage] = useState({ total_files: 0, total_bytes: 0, total_mb: 0 });
  const [view, setView] = useState<'grid' | 'list'>('grid');
  const [search, setSearch] = useState('');
  const [aspectFilter, setAspectFilter] = useState('');
  const [platformFilter, setPlatformFilter] = useState('');
  const [sort, setSort] = useState('newest');
  const [usageTab, setUsageTab] = useState<'videos' | 'thumbnails' | 'used' | 'all'>('videos');
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<{ current: number; total: number; filename: string; pct: number } | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [previewItem, setPreviewItem] = useState<MediaFileItem | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadMedia = async () => {
    if (!workspace) return;
    const params = new URLSearchParams({ workspace_id: String(workspace.id), sort });
    if (search.trim()) params.set('search', search.trim());
    if (aspectFilter) params.set('aspect_ratio', aspectFilter);
    const res = await apiFetch<{ media: MediaFileItem[]; storage: typeof storage }>(`/api/v1/media?${params}`);
    setItems(res.media);
    setStorage(res.storage);
  };

  useEffect(() => {
    loadMedia();
  }, [workspace?.id, search, aspectFilter, sort]);

  const uploadSingleWithProgress = (
    formData: FormData,
    onPct: (pct: number) => void
  ): Promise<{ duplicate: boolean; message?: string }> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', '/api/v1/media/upload');
      xhr.withCredentials = true;
      const csrfMatch = document.cookie.match(/(^| )sp_csrf=([^;]+)/);
      if (csrfMatch) xhr.setRequestHeader('X-CSRF-Token', decodeURIComponent(csrfMatch[2]));
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) onPct(Math.round((ev.loaded / ev.total) * 100));
      };
      xhr.onload = () => {
        try {
          const data = JSON.parse(xhr.responseText || '{}');
          if (xhr.status >= 200 && xhr.status < 300) resolve(data);
          else reject(new Error(data.detail || `HTTP ${xhr.status}`));
        } catch {
          reject(new Error(`HTTP ${xhr.status}`));
        }
      };
      xhr.onerror = () => reject(new Error('Koneksi terputus saat mengunggah file.'));
      xhr.send(formData);
    });

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || !workspace) return;
    const files = Array.from(fileList);
    setUploading(true);
    try {
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        setUploadProgress({ current: i + 1, total: files.length, filename: file.name, pct: 0 });
        const fd = new FormData();
        fd.append('workspace_id', String(workspace.id));
        fd.append('file', file);
        const res = await uploadSingleWithProgress(fd, (pct) =>
          setUploadProgress({ current: i + 1, total: files.length, filename: file.name, pct })
        );
        if (res.duplicate) {
          pushToast('warning', 'Duplikasi Terdeteksi', res.message);
        } else {
          pushToast('success', 'Media Diunggah', `${file.name} berhasil divalidasi dengan FFprobe.`);
        }
      }
      await loadMedia();
    } catch (err) {
      pushToast('error', 'Gagal Upload Media', err instanceof Error ? err.message : 'Error');
    } finally {
      setUploading(false);
      setUploadProgress(null);
    }
  };

  const handleBulkDelete = async () => {
    if (selectedIds.length === 0) return;
    await apiFetch('/api/v1/media/bulk-delete', {
      method: 'POST',
      body: JSON.stringify({ ids: selectedIds }),
    });
    pushToast('info', 'Media Dihapus', `${selectedIds.length} item dihapus dari Media Library.`);
    setSelectedIds([]);
    await loadMedia();
  };

  const handleConvert = async (item: MediaFileItem) => {
    const ok = window.confirm(
      `Konversi salinan baru '${item.original_filename}' ke MP4 H.264/AAC (1080p)? File video asli tidak akan diubah.`
    );
    if (!ok) return;
    try {
      await apiFetch(`/api/v1/media/${item.id}/convert`, {
        method: 'POST',
        body: JSON.stringify({ user_approved: true, crf: 23, max_height: 1080 }),
      });
      pushToast('success', 'Konversi Selesai', 'Salinan MP4 H.264/AAC baru berhasil dibuat.');
      await loadMedia();
    } catch (err) {
      pushToast('error', 'Konversi Gagal', err instanceof Error ? err.message : 'Error');
    }
  };

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const matchesPlatformFilter = (m: MediaFileItem) => {
    if (!platformFilter) return true;
    const [mode, plat] = platformFilter.split(':');
    const used = m.used_platforms || [];
    return mode === 'unposted' ? !used.includes(plat) : used.includes(plat);
  };

  const filteredByPlatform = items.filter(matchesPlatformFilter);
  const readyVideos = filteredByPlatform.filter((m) =>
    platformFilter.startsWith('unposted:') ? m.media_kind === 'video' : m.media_kind === 'video' && m.usage_status === 'ready'
  );
  const readyThumbnails = filteredByPlatform.filter((m) => m.media_kind === 'image' && m.usage_status === 'ready');
  const usedItems = filteredByPlatform.filter((m) => m.usage_status !== 'ready');
  const visibleItems =
    usageTab === 'videos'
      ? readyVideos
      : usageTab === 'thumbnails'
        ? readyThumbnails
        : usageTab === 'used'
          ? usedItems
          : filteredByPlatform;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white">Media Library</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Validasi otomatis FFprobe, thumbnail FFmpeg, dan deteksi duplikasi SHA-256.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-600 dark:text-slate-300 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 px-3.5 py-2 rounded-xl">
          <HardDrive className="w-4 h-4 text-indigo-500" />
          <span>{storage.total_files} file · {storage.total_mb} MB</span>
        </div>
      </div>

      {/* Drag & Drop Zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => { e.preventDefault(); setDragOver(false); handleFiles(e.dataTransfer.files); }}
        onClick={() => fileInputRef.current?.click()}
        className={`cursor-pointer rounded-2xl border-2 border-dashed p-8 text-center transition ${
          dragOver
            ? 'border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/30'
            : 'border-slate-300 dark:border-slate-700 hover:border-indigo-400 bg-white dark:bg-slate-900'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept="video/*,image/*"
          className="hidden"
          onChange={(e) => handleFiles(e.target.files)}
        />
        <UploadCloud className="w-10 h-10 text-indigo-500 mx-auto mb-2" />
        <p className="text-sm font-semibold text-slate-900 dark:text-white">
          {uploading && uploadProgress
            ? uploadProgress.pct < 100
              ? `Mengunggah (${uploadProgress.current}/${uploadProgress.total}): ${uploadProgress.filename} — ${uploadProgress.pct}%`
              : `Menganalisis dengan FFprobe (${uploadProgress.current}/${uploadProgress.total}): ${uploadProgress.filename}...`
            : 'Drag & drop video/gambar di sini, atau klik untuk memilih'}
        </p>
        {uploading && uploadProgress && (
          <div className="max-w-md mx-auto mt-3 h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
            <div className="h-full bg-indigo-600 transition-all duration-150" style={{ width: `${uploadProgress.pct}%` }} />
          </div>
        )}
        <p className="text-xs text-slate-500 mt-1">Mendukung MP4, MOV, MKV, WebM (9:16, 16:9, 1:1) & JPG/PNG</p>
      </div>

      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 flex-1">
          <div className="relative flex-1 min-w-[200px] max-w-xs">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Cari nama file..."
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs"
            />
          </div>
          <select
            value={aspectFilter}
            onChange={(e) => setAspectFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs"
          >
            <option value="">Semua Rasio</option>
            <option value="9:16">Vertical 9:16</option>
            <option value="16:9">Horizontal 16:9</option>
            <option value="1:1">Square 1:1</option>
          </select>
          <select
            value={platformFilter}
            onChange={(e) => setPlatformFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs"
          >
            <option value="">Semua Platform</option>
            <option value="unposted:youtube">Belum di YouTube</option>
            <option value="unposted:instagram">Belum di Instagram</option>
            <option value="unposted:tiktok">Belum di TikTok</option>
            <option value="unposted:facebook">Belum di Facebook</option>
            <option value="posted:youtube">Sudah di YouTube</option>
            <option value="posted:instagram">Sudah di Instagram</option>
            <option value="posted:tiktok">Sudah di TikTok</option>
            <option value="posted:facebook">Sudah di Facebook</option>
          </select>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs"
          >
            <option value="newest">Terbaru</option>
            <option value="oldest">Terlama</option>
            <option value="largest">Ukuran Terbesar</option>
            <option value="name">Nama A-Z</option>
          </select>
        </div>

        <div className="flex items-center gap-2">
          {selectedIds.length > 0 && (
            <button
              onClick={handleBulkDelete}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold"
            >
              <Trash2 className="w-3.5 h-3.5" /> Hapus ({selectedIds.length})
            </button>
          )}
          <div className="flex rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden bg-white dark:bg-slate-900">
            <button onClick={() => setView('grid')} className={`p-2 ${view === 'grid' ? 'bg-indigo-600 text-white' : 'text-slate-500'}`}>
              <Grid className="w-4 h-4" />
            </button>
            <button onClick={() => setView('list')} className={`p-2 ${view === 'list' ? 'bg-indigo-600 text-white' : 'text-slate-500'}`}>
              <List className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Usage Tabs: Pisahkan Video Siap Posting, Thumbnail, dan Sudah Dijadwalkan/Diposting */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 dark:border-slate-800 pb-3">
        <button
          onClick={() => setUsageTab('videos')}
          className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
            usageTab === 'videos'
              ? 'bg-indigo-600 text-white shadow-sm'
              : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300'
          }`}
        >
          Video Siap Posting ({readyVideos.length})
        </button>
        <button
          onClick={() => setUsageTab('thumbnails')}
          className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
            usageTab === 'thumbnails'
              ? 'bg-sky-600 text-white shadow-sm'
              : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300'
          }`}
        >
          Thumbnail / Gambar ({readyThumbnails.length})
        </button>
        <button
          onClick={() => setUsageTab('used')}
          className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
            usageTab === 'used'
              ? 'bg-emerald-600 text-white shadow-sm'
              : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300'
          }`}
        >
          Sudah Dijadwalkan / Diposting ({usedItems.length})
        </button>
        <button
          onClick={() => setUsageTab('all')}
          className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
            usageTab === 'all'
              ? 'bg-slate-700 text-white shadow-sm'
              : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300'
          }`}
        >
          Semua ({items.length})
        </button>
      </div>

      {/* Items */}
      {visibleItems.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-12 text-center text-sm text-slate-500">
          {usageTab === 'videos'
            ? 'Semua video di workspace ini sudah dijadwalkan atau diposting. Unggah video baru atau cek tab "Sudah Dijadwalkan / Diposting".'
            : usageTab === 'thumbnails'
              ? 'Belum ada thumbnail/gambar yang belum terpakai.'
              : 'Belum ada media pada kategori ini.'}
        </div>
      ) : view === 'grid' ? (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {visibleItems.map((m) => (
            <div
              key={m.id}
              className={`rounded-2xl border bg-white dark:bg-slate-900 overflow-hidden transition ${
                selectedIds.includes(m.id) ? 'border-indigo-500 ring-2 ring-indigo-500/30' : 'border-slate-200 dark:border-slate-800'
              }`}
            >
              <div className="relative aspect-video bg-slate-950 flex items-center justify-center overflow-hidden">
                {m.thumbnail_url ? (
                  <img src={m.thumbnail_url} alt={m.original_filename} className="w-full h-full object-cover" />
                ) : (
                  <Play className="w-8 h-8 text-slate-600" />
                )}
                <input
                  type="checkbox"
                  checked={selectedIds.includes(m.id)}
                  onChange={() => toggleSelect(m.id)}
                  className="absolute top-2.5 left-2.5 w-4 h-4 accent-indigo-600"
                />
                <span className="absolute bottom-2 right-2 px-2 py-0.5 rounded-md bg-black/75 text-white text-[11px] font-mono">
                  {formatDuration(m.duration_sec)} · {m.aspect_ratio}
                </span>
                <button
                  onClick={() => setPreviewItem(m)}
                  className="absolute inset-0 m-auto w-10 h-10 rounded-full bg-black/60 hover:bg-indigo-600 text-white flex items-center justify-center transition"
                >
                  <Play className="w-4 h-4 ml-0.5" />
                </button>
              </div>
              <div className="p-3.5 space-y-2">
                <p className="text-xs font-semibold text-slate-900 dark:text-white truncate" title={m.original_filename}>
                  {m.original_filename}
                </p>
                <div className="flex items-center justify-between text-[11px] text-slate-500">
                  <span>{m.width && m.height ? `${m.width}×${m.height}` : m.media_kind} · {formatBytes(m.file_size_bytes)}</span>
                  <span className="inline-flex items-center gap-1">
                    {m.validation_status === 'valid' && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />}
                    {m.validation_status === 'warning' && <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />}
                    {m.validation_status === 'invalid' && <XCircle className="w-3.5 h-3.5 text-rose-500" />}
                    {m.validation_status}
                  </span>
                </div>
                <div className="flex items-center justify-between pt-1">
                  <span className="text-[10px] text-slate-400 font-mono">{m.video_codec || 'img'}/{m.audio_codec || '-'}</span>
                  {m.media_kind === 'video' && (
                    <button
                      onClick={() => handleConvert(m)}
                      className="inline-flex items-center gap-1 text-[11px] text-indigo-600 dark:text-indigo-400 hover:underline"
                    >
                      <Sliders className="w-3 h-3" /> Optimasi MP4
                    </button>
                  )}
                </div>
                {m.platform_badges.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {m.platform_badges.map((b, i) => (
                      <span
                        key={i}
                        className="px-1.5 py-0.5 rounded bg-emerald-100 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300 text-[10px] font-semibold uppercase"
                      >
                        {b.platform}: {b.status}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
              <tr>
                <th className="p-3 w-8"></th>
                <th className="p-3">Nama File</th>
                <th className="p-3">Resolusi & Rasio</th>
                <th className="p-3">Durasi</th>
                <th className="p-3">Codec</th>
                <th className="p-3">Ukuran</th>
                <th className="p-3">Validasi</th>
                <th className="p-3 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {visibleItems.map((m) => (
                <tr key={m.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                  <td className="p-3">
                    <input type="checkbox" checked={selectedIds.includes(m.id)} onChange={() => toggleSelect(m.id)} />
                  </td>
                  <td className="p-3 font-medium text-slate-900 dark:text-white">{m.original_filename}</td>
                  <td className="p-3">{m.width}×{m.height} ({m.aspect_ratio})</td>
                  <td className="p-3">{formatDuration(m.duration_sec)}</td>
                  <td className="p-3 font-mono">{m.video_codec}/{m.audio_codec}</td>
                  <td className="p-3">{formatBytes(m.file_size_bytes)}</td>
                  <td className="p-3">{m.validation_status}</td>
                  <td className="p-3 text-right space-x-2">
                    <button onClick={() => setPreviewItem(m)} className="text-indigo-500 hover:underline">Preview</button>
                    {m.media_kind === 'video' && (
                      <button onClick={() => handleConvert(m)} className="text-slate-500 hover:underline">Konversi</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Video Preview Modal */}
      {previewItem && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="w-full max-w-2xl rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200 dark:border-slate-800">
              <p className="text-sm font-semibold text-slate-900 dark:text-white truncate">{previewItem.original_filename}</p>
              <button onClick={() => setPreviewItem(null)} className="text-slate-400 hover:text-white"><X className="w-5 h-5" /></button>
            </div>
            <div className="bg-black flex justify-center max-h-[60vh]">
              {previewItem.media_kind === 'video' ? (
                <video src={previewItem.stream_url} controls className="max-h-[60vh] w-auto" />
              ) : (
                <img src={previewItem.stream_url} alt={previewItem.original_filename} className="max-h-[60vh] w-auto" />
              )}
            </div>
            <div className="p-4 text-xs space-y-2">
              <p className="text-slate-500">
                Resolusi: <b>{previewItem.width}×{previewItem.height}</b> · Rasio: <b>{previewItem.aspect_ratio}</b> · Codec: <b>{previewItem.video_codec}/{previewItem.audio_codec}</b> · SHA-256: <code className="text-[10px]">{previewItem.sha256_hash.slice(0, 16)}…</code>
              </p>
              {previewItem.validation_notes?.warnings && previewItem.validation_notes.warnings.length > 0 && (
                <div className="rounded-lg bg-amber-50 dark:bg-amber-950/30 p-2 text-amber-800 dark:text-amber-300">
                  {previewItem.validation_notes.warnings.join(' · ')}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
