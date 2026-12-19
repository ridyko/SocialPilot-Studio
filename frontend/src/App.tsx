import React, { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  PlusSquare,
  Film,
  Calendar,
  CalendarClock,
  ListChecks,
  CheckCircle2,
  AlertOctagon,
  Share2,
  Layers,
  Sparkles,
  FolderSync,
  BarChart3,
  ScrollText,
  KeyRound,
  Settings,
  Bell,
  Moon,
  Sun,
  LogOut,
  Menu,
  X,
  Rocket,
} from 'lucide-react';
import { apiFetch } from './lib/api';
import { ToastProvider, useToast } from './components/ui/Toast';
import { AuthScreen } from './components/AuthScreen';
import { OverviewPage } from './pages/OverviewPage';
import { MediaLibraryPage } from './pages/MediaLibraryPage';
import { CreatePostPage } from './pages/CreatePostPage';
import { CalendarPage } from './pages/CalendarPage';
import { QueuePages } from './pages/QueuePages';
import { AccountsAndChannelsPage } from './pages/AccountsAndChannelsPage';
import { AiAssistantPage } from './pages/AiAssistantPage';
import { AutomationPage } from './pages/AutomationPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { ApiConfigPage } from './pages/ApiConfigPage';
import { LogsAndSettingsPage } from './pages/LogsAndSettingsPage';
import type { NotificationItem, PageId, User, Workspace } from './types';

const NAV_ITEMS: Array<{ id: PageId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'create-post', label: 'Create Post', icon: PlusSquare },
  { id: 'media-library', label: 'Media Library', icon: Film },
  { id: 'calendar', label: 'Content Calendar', icon: Calendar },
  { id: 'scheduled', label: 'Scheduled Posts', icon: CalendarClock },
  { id: 'queue', label: 'Upload Queue', icon: ListChecks },
  { id: 'published', label: 'Published Posts', icon: CheckCircle2 },
  { id: 'failed', label: 'Failed Posts', icon: AlertOctagon },
  { id: 'accounts', label: 'Social Accounts', icon: Share2 },
  { id: 'channels', label: 'Channel Management', icon: Layers },
  { id: 'ai-assistant', label: 'AI Content Assistant', icon: Sparkles },
  { id: 'automation', label: 'Automation', icon: FolderSync },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'activity-logs', label: 'Activity Logs', icon: ScrollText },
  { id: 'api-config', label: 'API Configuration', icon: KeyRound },
  { id: 'settings', label: 'Settings', icon: Settings },
];

function DashboardShell() {
  const { pushToast } = useToast();
  const [authReady, setAuthReady] = useState(false);
  const [initialized, setInitialized] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWsId, setActiveWsId] = useState<number | null>(null);
  const [page, setPage] = useState<PageId>('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [dark, setDark] = useState(() => {
    const saved = localStorage.getItem('sp_theme');
    return saved ? saved === 'dark' : true;
  });

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('sp_theme', dark ? 'dark' : 'light');
  }, [dark]);

  // Check URL params for OAuth callback results
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const p = params.get('page') as PageId | null;
    if (p && NAV_ITEMS.some((i) => i.id === p)) setPage(p);
    const okProv = params.get('oauth_success');
    const errProv = params.get('oauth_error');
    if (okProv) {
      pushToast('success', `OAuth ${okProv.toUpperCase()} Berhasil`, `${params.get('count') || 1} akun berhasil terhubung.`);
      window.history.replaceState({}, '', '/');
    } else if (errProv) {
      pushToast('error', 'OAuth Gagal', errProv);
      window.history.replaceState({}, '', '/');
    }
  }, []);

  const loadWorkspaces = async () => {
    const res = await apiFetch<{ workspaces: Workspace[] }>('/api/v1/workspaces');
    setWorkspaces(res.workspaces);
    if (res.workspaces.length > 0 && !res.workspaces.some((w) => w.id === activeWsId)) {
      setActiveWsId(res.workspaces[0].id);
    }
  };

  const loadNotifications = async () => {
    try {
      const res = await apiFetch<{ unread_count: number; notifications: NotificationItem[] }>('/api/v1/notifications');
      setNotifications(res.notifications);
      setUnreadCount(res.unread_count);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    (async () => {
      try {
        const st = await apiFetch<{ initialized: boolean }>('/api/v1/auth/status');
        setInitialized(st.initialized);
        const me = await apiFetch<{ user: User }>('/api/v1/auth/me');
        setUser(me.user);
      } catch {
        setUser(null);
      } finally {
        setAuthReady(true);
      }
    })();
  }, []);

  useEffect(() => {
    if (!user) return;
    loadWorkspaces();
    loadNotifications();
    const t = setInterval(loadNotifications, 15000);
    return () => clearInterval(t);
  }, [user]);

  const handleLogout = async () => {
    await apiFetch('/api/v1/auth/logout', { method: 'POST' });
    setUser(null);
  };

  if (!authReady) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300 text-sm">
        Memuat SocialPilot Studio...
      </div>
    );
  }

  if (!user) {
    return <AuthScreen initialized={initialized} onAuthenticated={(u) => setUser(u)} />;
  }

  const activeWorkspace = workspaces.find((w) => w.id === activeWsId) || workspaces[0] || null;

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      {/* Sidebar Desktop */}
      <aside className="hidden lg:flex lg:flex-col w-64 shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
        <div className="h-16 px-4 flex items-center gap-2.5 border-b border-slate-200 dark:border-slate-800">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center text-white shadow-md">
            <Rocket className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h1 className="text-sm font-bold truncate">SocialPilot Studio</h1>
            <p className="text-[10px] text-slate-500 truncate">Official API Publisher</p>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto p-2.5 space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const active = page === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setPage(item.id)}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium transition ${
                  active
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/80 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                <item.icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs">
          <div className="min-w-0">
            <p className="font-semibold truncate">{user.full_name || user.username}</p>
            <p className="text-[10px] text-slate-500 truncate">{user.email}</p>
          </div>
          <button onClick={handleLogout} title="Logout" className="p-1.5 rounded-lg text-slate-400 hover:text-rose-500">
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 flex flex-col">
            <div className="h-14 px-4 flex items-center justify-between border-b border-slate-200 dark:border-slate-800">
              <span className="font-bold text-sm">SocialPilot Studio</span>
              <button onClick={() => setMobileMenuOpen(false)}><X className="w-5 h-5" /></button>
            </div>
            <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
              {NAV_ITEMS.map((item) => (
                <button
                  key={item.id}
                  onClick={() => { setPage(item.id); setMobileMenuOpen(false); }}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium ${
                    page === item.id ? 'bg-indigo-600 text-white' : 'text-slate-600 dark:text-slate-300'
                  }`}
                >
                  <item.icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </button>
              ))}
            </nav>
          </div>
          <div className="flex-1 bg-black/50" onClick={() => setMobileMenuOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 px-4 lg:px-6 border-b border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 backdrop-blur flex items-center justify-between gap-3 sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileMenuOpen(true)} className="lg:hidden p-2 rounded-xl border border-slate-200 dark:border-slate-800">
              <Menu className="w-4 h-4" />
            </button>
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-semibold uppercase text-slate-400 hidden sm:inline">Workspace:</span>
              <select
                value={activeWsId || ''}
                onChange={(e) => setActiveWsId(Number(e.target.value))}
                className="px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs font-semibold"
              >
                {workspaces.map((w) => (
                  <option key={w.id} value={w.id}>{w.name} ({w.timezone})</option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setDark((d) => !d)}
              title="Ganti tema Light/Dark"
              className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {dark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-600" />}
            </button>
            <button
              onClick={() => setNotifOpen(true)}
              className="relative p-2 rounded-xl border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center">
                  {unreadCount > 9 ? '9+' : unreadCount}
                </span>
              )}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-7xl w-full mx-auto">
          {page === 'overview' && <OverviewPage workspace={activeWorkspace} onNavigate={setPage} />}
          {page === 'create-post' && <CreatePostPage workspace={activeWorkspace} onNavigate={setPage} />}
          {page === 'media-library' && <MediaLibraryPage workspace={activeWorkspace} />}
          {page === 'calendar' && <CalendarPage workspace={activeWorkspace} />}
          {page === 'scheduled' && <QueuePages mode="scheduled" workspace={activeWorkspace} />}
          {page === 'queue' && <QueuePages mode="queue" workspace={activeWorkspace} />}
          {page === 'published' && <QueuePages mode="published" workspace={activeWorkspace} />}
          {page === 'failed' && <QueuePages mode="failed" workspace={activeWorkspace} />}
          {page === 'accounts' && <AccountsAndChannelsPage mode="accounts" workspace={activeWorkspace} workspaces={workspaces} onWorkspacesChanged={loadWorkspaces} />}
          {page === 'channels' && <AccountsAndChannelsPage mode="channels" workspace={activeWorkspace} workspaces={workspaces} onWorkspacesChanged={loadWorkspaces} />}
          {page === 'ai-assistant' && <AiAssistantPage workspace={activeWorkspace} />}
          {page === 'automation' && <AutomationPage workspace={activeWorkspace} />}
          {page === 'analytics' && <AnalyticsPage workspace={activeWorkspace} />}
          {page === 'activity-logs' && <LogsAndSettingsPage mode="logs" />}
          {page === 'api-config' && <ApiConfigPage />}
          {page === 'settings' && <LogsAndSettingsPage mode="settings" />}
        </main>
      </div>

      {/* Notification Center Drawer */}
      {notifOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="flex-1 bg-black/50" onClick={() => setNotifOpen(false)} />
          <div className="w-full max-w-sm bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 flex flex-col shadow-2xl">
            <div className="p-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
              <h3 className="text-sm font-bold">Notification Center</h3>
              <div className="flex items-center gap-2">
                <button
                  onClick={async () => { await apiFetch('/api/v1/notifications/read-all', { method: 'POST' }); loadNotifications(); }}
                  className="text-[11px] text-indigo-500 hover:underline"
                >
                  Tandai semua dibaca
                </button>
                <button onClick={() => setNotifOpen(false)}><X className="w-4 h-4" /></button>
              </div>
            </div>
            <div className="flex-1 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
              {notifications.length === 0 ? (
                <p className="p-8 text-center text-xs text-slate-500">Belum ada notifikasi.</p>
              ) : (
                notifications.map((n) => (
                  <div key={n.id} className={`p-3.5 text-xs ${n.is_read ? 'opacity-65' : 'bg-indigo-50/40 dark:bg-indigo-950/20'}`}>
                    <p className="font-semibold text-slate-900 dark:text-white">{n.title}</p>
                    <p className="text-slate-600 dark:text-slate-400 mt-0.5">{n.message}</p>
                    <p className="text-[10px] text-slate-400 mt-1">{new Date(n.created_at).toLocaleString('id-ID')}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <DashboardShell />
    </ToastProvider>
  );
}
