import React, { useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, Calendar as CalIcon } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../components/ui/Toast';
import type { Workspace } from '../types';

interface CalendarEvent {
  id: number;
  post_id: number;
  workspace_id: number;
  platform: string;
  title: string;
  status: string;
  scheduled_at: string | null;
  timezone: string;
}

interface Props {
  workspace: Workspace | null;
}

export function CalendarPage({ workspace }: Props) {
  const { pushToast } = useToast();
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [viewMode, setViewMode] = useState<'month' | 'week' | 'day'>('month');
  const [platformFilter, setPlatformFilter] = useState('');
  const [cursorDate, setCursorDate] = useState(() => new Date());
  const [dragEventId, setDragEventId] = useState<number | null>(null);

  const loadEvents = async () => {
    const params = new URLSearchParams();
    if (workspace) params.set('workspace_id', String(workspace.id));
    if (platformFilter) params.set('platform', platformFilter);
    const res = await apiFetch<{ events: CalendarEvent[] }>(`/api/v1/posts/calendar?${params}`);
    setEvents(res.events);
  };

  useEffect(() => {
    loadEvents();
  }, [workspace?.id, platformFilter]);

  const daysToRender = useMemo(() => {
    const year = cursorDate.getFullYear();
    const month = cursorDate.getMonth();
    if (viewMode === 'day') {
      return [new Date(year, month, cursorDate.getDate())];
    }
    if (viewMode === 'week') {
      const start = new Date(cursorDate);
      start.setDate(cursorDate.getDate() - start.getDay());
      return Array.from({ length: 7 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i));
    }
    // month grid (35 cells)
    const firstOfMonth = new Date(year, month, 1);
    const startOffset = firstOfMonth.getDay();
    return Array.from({ length: 35 }, (_, i) => new Date(year, month, 1 - startOffset + i));
  }, [cursorDate, viewMode]);

  const handleDropOnDay = async (day: Date) => {
    if (!dragEventId || !workspace) return;
    const ev = events.find((e) => e.id === dragEventId);
    setDragEventId(null);
    if (!ev) return;

    const orig = ev.scheduled_at ? new Date(ev.scheduled_at) : new Date();
    const updated = new Date(day.getFullYear(), day.getMonth(), day.getDate(), orig.getHours(), orig.getMinutes());
    try {
      const res = await apiFetch<{ schedule_conflict: boolean }>(`/api/v1/posts/targets/${ev.id}/reschedule`, {
        method: 'PATCH',
        body: JSON.stringify({ scheduled_at: updated.toISOString(), timezone: workspace.timezone }),
      });
      pushToast(
        res.schedule_conflict ? 'warning' : 'success',
        res.schedule_conflict ? 'Dijadwalkan Ulang (Ada Konflik Waktu)' : 'Jadwal Diperbarui',
        `Dipindahkan ke ${updated.toLocaleDateString('id-ID')}`
      );
      await loadEvents();
    } catch (err) {
      pushToast('error', 'Gagal Reschedule', err instanceof Error ? err.message : 'Error');
    }
  };

  const stepCalendar = (delta: number) => {
    const d = new Date(cursorDate);
    if (viewMode === 'month') d.setMonth(d.getMonth() + delta);
    else if (viewMode === 'week') d.setDate(d.getDate() + delta * 7);
    else d.setDate(d.getDate() + delta);
    setCursorDate(d);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <CalIcon className="w-6 h-6 text-indigo-500" /> Content Calendar
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Seret & lepaskan (drag & drop) kartu konten ke tanggal lain untuk menjadwalkan ulang secara instan.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={platformFilter}
            onChange={(e) => setPlatformFilter(e.target.value)}
            className="px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs"
          >
            <option value="">Semua Platform</option>
            <option value="youtube">YouTube</option>
            <option value="instagram">Instagram</option>
            <option value="tiktok">TikTok</option>
            <option value="facebook">Facebook</option>
          </select>

          <div className="flex rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden text-xs bg-white dark:bg-slate-900">
            {(['month', 'week', 'day'] as const).map((m) => (
              <button
                key={m}
                onClick={() => setViewMode(m)}
                className={`px-3 py-1.5 capitalize ${viewMode === m ? 'bg-indigo-600 text-white font-semibold' : 'text-slate-500'}`}
              >
                {m}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1">
            <button onClick={() => stepCalendar(-1)} className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-800"><ChevronLeft className="w-4 h-4" /></button>
            <span className="text-xs font-semibold px-2 min-w-[120px] text-center">
              {cursorDate.toLocaleDateString('id-ID', { month: 'long', year: 'numeric' })}
            </span>
            <button onClick={() => stepCalendar(1)} className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-800"><ChevronRight className="w-4 h-4" /></button>
          </div>
        </div>
      </div>

      <div className={`grid gap-2 ${viewMode === 'day' ? 'grid-cols-1' : 'grid-cols-7'}`}>
        {viewMode !== 'day' && ['Min', 'Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab'].map((d) => (
          <div key={d} className="text-center text-[11px] font-semibold text-slate-400 py-1">{d}</div>
        ))}
        {daysToRender.map((day) => {
          const pad = (n: number) => String(n).padStart(2, '0');
          const dayKey = `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`;
          const dayEvents = events.filter((e) => {
            if (!e.scheduled_at) return false;
            const evKey = new Date(e.scheduled_at).toLocaleDateString('en-CA', {
              timeZone: workspace?.timezone || undefined,
            });
            return evKey === dayKey;
          });
          return (
            <div
              key={dayKey}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => handleDropOnDay(day)}
              className="min-h-[110px] rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2 space-y-1.5"
            >
              <div className="text-[11px] font-semibold text-slate-500 flex justify-between">
                <span>{day.getDate()}</span>
                {dayEvents.length > 0 && <span className="text-[10px] text-indigo-500">{dayEvents.length}</span>}
              </div>
              {dayEvents.map((ev) => (
                <div
                  key={ev.id}
                  draggable
                  onDragStart={() => setDragEventId(ev.id)}
                  className="cursor-grab active:cursor-grabbing rounded-lg bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200/70 dark:border-indigo-800/70 px-2 py-1 text-[11px]"
                >
                  <p className="font-semibold text-indigo-900 dark:text-indigo-200 truncate">{ev.title}</p>
                  <p className="text-[10px] text-indigo-600 dark:text-indigo-400 uppercase">{ev.platform} · {ev.status}</p>
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}
