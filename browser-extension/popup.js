const backendUrlEl = document.getElementById('backendUrl');
const apiTokenEl = document.getElementById('apiToken');
const statusMsgEl = document.getElementById('statusMsg');
const wsSelectEl = document.getElementById('workspaceSelect');
const queueListEl = document.getElementById('queueList');
const videoFileEl = document.getElementById('videoFile');

async function getConfig() {
  const data = await chrome.storage.local.get(['backendUrl', 'apiToken']);
  return {
    backendUrl: (data.backendUrl || 'http://localhost:8000').replace(/\/$/, ''),
    apiToken: data.apiToken || '',
  };
}

async function apiCall(path, options = {}) {
  const { backendUrl, apiToken } = await getConfig();
  if (!apiToken) throw new Error('Token belum diisi. Buat token di Settings > Token Chrome Extension.');
  const headers = new Headers(options.headers || {});
  headers.set('Authorization', `Bearer ${apiToken}`);
  const resp = await fetch(`${backendUrl}${path}`, { ...options, headers });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${resp.status}`);
  }
  return resp.json();
}

async function syncAll() {
  try {
    statusMsgEl.textContent = 'Menghubungkan...';
    const wsRes = await apiCall('/api/v1/workspaces');
    wsSelectEl.innerHTML = '';
    for (const w of wsRes.workspaces || []) {
      const opt = document.createElement('option');
      opt.value = String(w.id);
      opt.textContent = `${w.name} (${w.timezone})`;
      wsSelectEl.appendChild(opt);
    }

    const qRes = await apiCall('/api/v1/queue');
    queueListEl.innerHTML = '';
    const jobs = (qRes.jobs || []).slice(0, 10);
    if (jobs.length === 0) {
      queueListEl.textContent = 'Antrean kosong.';
    } else {
      for (const j of jobs) {
        const div = document.createElement('div');
        div.className = 'job';
        const t = document.createElement('div');
        t.className = 'job-title';
        t.textContent = `[${j.platform.toUpperCase()}] ${j.title}`;
        const m = document.createElement('div');
        m.className = 'job-meta';
        m.textContent = `${j.status} · ${Math.round(j.progress_pct)}%`;
        div.appendChild(t);
        div.appendChild(m);
        queueListEl.appendChild(div);
      }
    }
    statusMsgEl.textContent = 'Terhubung ke backend.';
  } catch (err) {
    statusMsgEl.textContent = err.message;
  }
}

document.getElementById('saveConfigBtn').addEventListener('click', async () => {
  await chrome.storage.local.set({
    backendUrl: backendUrlEl.value.trim() || 'http://localhost:8000',
    apiToken: apiTokenEl.value.trim(),
  });
  await syncAll();
});

document.getElementById('openDashboardBtn').addEventListener('click', () => {
  chrome.tabs.create({ url: 'http://localhost:5173' });
});

document.getElementById('uploadBtn').addEventListener('click', async () => {
  const file = videoFileEl.files?.[0];
  const wsId = wsSelectEl.value;
  if (!file || !wsId) {
    statusMsgEl.textContent = 'Pilih workspace dan file video terlebih dahulu.';
    return;
  }
  try {
    statusMsgEl.textContent = 'Mengunggah video...';
    const fd = new FormData();
    fd.append('workspace_id', wsId);
    fd.append('file', file);
    await apiCall('/api/v1/media/upload', { method: 'POST', body: fd });
    statusMsgEl.textContent = `Berhasil mengunggah ${file.name} ke Media Library.`;
    videoFileEl.value = '';
  } catch (err) {
    statusMsgEl.textContent = `Gagal upload: ${err.message}`;
  }
});

(async () => {
  const cfg = await getConfig();
  backendUrlEl.value = cfg.backendUrl;
  apiTokenEl.value = cfg.apiToken;
  if (cfg.apiToken) await syncAll();
})();
