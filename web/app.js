const state = {
  projects: [],
  open: new Set(),
  logs: {},
  disk: {},
  diskLoading: new Set(),
  busy: new Set(),
  root: '',
  groups: [],
  autostart: null,
  ports: [],
  activity: [],
  system: null,
};

const grid = document.getElementById('grid');
const empty = document.getElementById('empty');
const summary = document.getElementById('summary');
const rootInput = document.getElementById('root');
const errorBox = document.getElementById('error');
const rescanBtn = document.getElementById('rescan');
const cardTpl = document.getElementById('card-tpl');
const groupSelect = document.getElementById('group');
const groupStart = document.getElementById('groupStart');
const groupStop = document.getElementById('groupStop');
const portsBtn = document.getElementById('portsBtn');
const startupBtn = document.getElementById('startupBtn');
const wslSelect = document.getElementById('wsl');
const modal = document.getElementById('modal');
const modalClose = document.getElementById('modalClose');
const portsList = document.getElementById('portsList');
const attentionList = document.getElementById('attention');
const activityList = document.getElementById('activity');
const attentionCount = document.getElementById('attentionCount');
const activityCount = document.getElementById('activityCount');
const machineEl = document.getElementById('machine');
const machineCount = document.getElementById('machineCount');
const recentList = document.getElementById('recent');
const recentCount = document.getElementById('recentCount');

const STATUS_LABEL = {
  running: 'running',
  ready: 'ready',
  'needs-setup': 'needs setup',
  'port-busy': 'port busy',
  unknown: 'unknown',
};

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
}

function clearError() {
  errorBox.hidden = true;
}

function fmt(bytes) {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value >= 10 || index === 0 ? Math.round(value) : value.toFixed(1)} ${units[index]}`;
}

function relTime(iso) {
  if (!iso) return '';
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return '';
  const diff = Date.now() - then;
  const minutes = Math.round(diff / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} d ago`;
  const months = Math.round(days / 30);
  if (months < 12) return `${months} mo ago`;
  return `${Math.round(months / 12)} y ago`;
}

function chip(label, status, title) {
  const el = document.createElement('span');
  el.className = `chip ${status || ''}`.trim();
  el.textContent = label;
  if (title) el.title = title;
  return el;
}

function needsFix(project) {
  if (project.running) return false;
  const envMissing = project.checks.env && project.checks.env.status === 'missing';
  const portBusy = project.checks.port && project.checks.port.status === 'busy';
  const setup = project.checks.status === 'needs-setup';
  const hasInstall = project.install_cmds && project.install_cmds.length > 0;
  return Boolean(envMissing || portBusy || (setup && hasInstall));
}

function buildCard(project) {
  const node = cardTpl.content.firstElementChild.cloneNode(true);
  node.dataset.id = project.id;

  node.querySelector('.name').textContent = project.name;
  node.querySelector('.badge').textContent = project.framework;
  node.querySelector('.path').textContent = project.path;
  node.querySelector('.path').title = project.path;

  if (project.pm && project.stack === 'node') {
    const badge = node.querySelector('.badge.pm');
    badge.textContent = project.pm;
    badge.hidden = false;
  }
  if (project.wsl) {
    const badge = node.querySelector('.badge.wsl');
    badge.textContent = `WSL ${project.wsl}`;
    badge.hidden = false;
  }

  const pill = node.querySelector('.pill');
  pill.textContent = STATUS_LABEL[project.checks.status] || project.checks.status;
  pill.classList.add(project.checks.status);

  const git = project.checks.git;
  const gitEl = node.querySelector('.git');
  if (git) {
    const dirty = git.dirty ? ` · ${git.dirty} changed` : '';
    gitEl.textContent = `${git.branch || 'git'} · ${relTime(git.last_commit)}${dirty}`;
  } else {
    gitEl.textContent = 'no git';
  }

  const chips = node.querySelector('.chips');
  chips.append(chip('DEPS', project.checks.deps.status, project.checks.deps.detail));

  const envCheck = project.checks.env;
  const envTitle = envCheck.missing_keys && envCheck.missing_keys.length
    ? `missing: ${envCheck.missing_keys.slice(0, 8).join(', ')}`
    : envCheck.detail;
  chips.append(chip('ENV', envCheck.status, envTitle));

  const portCheck = project.checks.port;
  if (portCheck.port) {
    const owner = portCheck.owner;
    const label = owner && owner.process ? `PORT ${portCheck.port} · ${owner.process}` : `PORT ${portCheck.port}`;
    chips.append(chip(label, portCheck.status, portCheck.detail));
  }

  for (const db of project.checks.db || []) {
    chips.append(chip(`DB ${db.kind}`, 'free', db.detail));
  }

  if (git) {
    chips.append(chip('GIT', git.dirty ? 'partial' : 'ok', git.last_commit || ''));
  }

  const runtime = project.checks.runtime;
  if (runtime && runtime.ok === false) {
    chips.append(
      chip(
        `${runtime.runtime.toUpperCase()} ${runtime.required} ≠ ${runtime.installed}`,
        'warn',
        `required ${runtime.required}, installed ${runtime.installed}`
      )
    );
  }

  const secrets = project.checks.secrets;
  if (secrets && secrets.status !== 'ok') {
    const title = (secrets.findings || []).map((f) => `${f.file}: ${f.kind}`).join('\n');
    chips.append(chip('SECRETS', secrets.status === 'danger' ? 'danger' : 'warn', title));
  }

  const disk = state.disk[project.id];
  if (disk && disk.cleanable > 0) {
    const title = disk.items.map((item) => `${item.name}: ${fmt(item.size)}`).join('\n');
    chips.append(chip(`DISK ${fmt(disk.cleanable)}`, 'disk', title));
  }

  const runBtn = node.querySelector('.run');
  if (project.running) {
    runBtn.textContent = 'Stop';
    runBtn.classList.add('stop');
    runBtn.dataset.action = 'stop';
  } else {
    runBtn.textContent = 'Run';
    if (!project.run_cmd) {
      runBtn.disabled = true;
      runBtn.title = 'no run command detected for this stack';
    } else {
      runBtn.title = project.run_cmd.join(' ');
    }
  }

  const fixBtn = node.querySelector('.fix');
  if (needsFix(project)) {
    fixBtn.hidden = false;
    fixBtn.title = 'create .env, install dependencies, move off a busy port';
  }

  if (project.fixing) {
    runBtn.disabled = true;
    fixBtn.disabled = true;
    fixBtn.hidden = false;
    runBtn.textContent = 'Working…';
    fixBtn.textContent = 'Fixing…';
  }

  if (state.busy.has(project.id)) {
    runBtn.disabled = true;
    fixBtn.disabled = true;
    if (!project.fixing) runBtn.textContent = project.running ? 'Stopping…' : 'Starting…';
  }

  const cleanBtn = node.querySelector('.clean');
  if (disk && disk.cleanable > 0) {
    cleanBtn.hidden = false;
    cleanBtn.disabled = project.running;
    cleanBtn.title = `free ${fmt(disk.cleanable)}`;
  }

  const openLink = node.querySelector('.open');
  if (project.url) {
    openLink.href = project.url;
    openLink.hidden = false;
  }

  const logbox = node.querySelector('.logbox');
  if (state.open.has(project.id)) {
    logbox.hidden = false;
    const lines = state.logs[project.id] || [];
    logbox.textContent = lines.join('\n') || 'waiting for output…';
    if (project.running || project.fixing) {
      logbox.scrollTop = logbox.scrollHeight;
    }
  }

  return node;
}

function render() {
  const running = state.projects.filter((p) => p.running).length;
  const needs = state.projects.filter((p) => p.checks.status === 'needs-setup').length;
  const risky = state.projects.filter((p) => p.checks.secrets && p.checks.secrets.status === 'danger').length;
  const extra = risky ? ` · ${risky} with secrets` : '';
  summary.textContent = `${state.projects.length} projects · ${running} running · ${needs} ${needs === 1 ? 'needs' : 'need'} setup${extra}`;

  grid.replaceChildren();
  for (const project of state.projects) {
    grid.append(buildCard(project));
  }
  empty.hidden = state.projects.length > 0;
  if (!rootInput.matches(':focus')) {
    rootInput.value = state.root;
  }
  renderAttention();
  renderMachine();
  renderRecent();
}

function issueRank(level) {
  return { red: 0, amber: 1, blue: 2 }[level] ?? 3;
}

function collectIssues() {
  const issues = [];
  for (const project of state.projects) {
    const checks = project.checks;
    if (checks.secrets && checks.secrets.status === 'danger') {
      const finding = (checks.secrets.findings || [])[0];
      issues.push({
        id: project.id,
        level: 'red',
        what: `${project.name} · ${finding ? `${finding.file}: ${finding.kind}` : 'secret in repo'}`,
        meta: 'secrets',
      });
    }
    if (checks.runtime && checks.runtime.ok === false) {
      issues.push({
        id: project.id,
        level: 'amber',
        what: `${project.name} · ${checks.runtime.runtime} ${checks.runtime.required} required, ${checks.runtime.installed} installed`,
        meta: 'runtime',
      });
    }
    if (checks.deps && checks.deps.status === 'missing') {
      issues.push({ id: project.id, level: 'amber', what: `${project.name} · dependencies not installed`, meta: 'deps' });
    }
    if (checks.env && checks.env.status === 'missing') {
      issues.push({ id: project.id, level: 'amber', what: `${project.name} · no .env`, meta: 'env' });
    }
    if (checks.port && checks.port.status === 'busy' && !project.running) {
      issues.push({ id: project.id, level: 'amber', what: `${project.name} · port ${checks.port.port} busy`, meta: 'port' });
    }
    const disk = state.disk[project.id];
    if (disk && disk.cleanable > 0) {
      issues.push({ id: project.id, level: 'blue', what: `${project.name} · ${fmt(disk.cleanable)} of caches`, meta: 'disk' });
    }
  }
  issues.sort((left, right) => issueRank(left.level) - issueRank(right.level));
  return issues.slice(0, 8);
}

function scrollToProject(id) {
  const card = document.querySelector(`.card[data-id="${id}"]`);
  if (!card) return;
  card.scrollIntoView({ behavior: 'smooth', block: 'center' });
  card.classList.add('flash');
  setTimeout(() => card.classList.remove('flash'), 1300);
}

function feedRow(level, what, meta, onClick) {
  const li = document.createElement('li');
  const dot = document.createElement('span');
  dot.className = `dot ${level}`;
  const text = document.createElement('span');
  text.className = 'what';
  text.textContent = what;
  text.title = what;
  const metaEl = document.createElement('span');
  metaEl.className = 'meta';
  metaEl.textContent = meta;
  li.append(dot, text, metaEl);
  if (onClick) {
    li.addEventListener('click', onClick);
  } else {
    li.classList.add('emptyline');
  }
  return li;
}

function renderAttention() {
  const issues = collectIssues();
  attentionCount.textContent = issues.length ? `${issues.length} item${issues.length === 1 ? '' : 's'}` : '';
  attentionList.replaceChildren();
  if (!issues.length) {
    attentionList.append(feedRow('green', 'Nothing needs attention', '', null));
    return;
  }
  for (const issue of issues) {
    attentionList.append(feedRow(issue.level, issue.what, issue.meta, () => scrollToProject(issue.id)));
  }
}

function activityLevel(action) {
  if (action === 'started' || action === 'fix done') return 'green';
  if (action === 'stopped') return 'blue';
  if (action === 'fix started') return 'amber';
  return 'red';
}

function formatClock(ts) {
  const date = new Date(ts * 1000);
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function renderActivity() {
  activityCount.textContent = state.activity.length ? `${state.activity.length} events` : '';
  activityList.replaceChildren();
  if (!state.activity.length) {
    activityList.append(feedRow('blue', 'No activity yet — run something', '', null));
    return;
  }
  for (const event of state.activity.slice(0, 10)) {
    const detail = event.detail ? ` (${event.detail})` : '';
    activityList.append(
      feedRow(
        activityLevel(event.action),
        `${event.project} · ${event.action}${detail}`,
        formatClock(event.ts),
        () => {
          const project = state.projects.find((item) => item.path === event.path);
          if (project) scrollToProject(project.id);
        }
      )
    );
  }
}

async function fetchActivity() {
  try {
    const res = await fetch('/api/activity');
    if (!res.ok) return;
    const data = await res.json();
    state.activity = data.events || [];
    renderActivity();
  } catch {
    /* ignore */
  }
}

function renderMachine() {
  if (!machineEl) return;
  const stacks = {};
  for (const project of state.projects) {
    stacks[project.stack] = (stacks[project.stack] || 0) + 1;
  }
  const stackText = Object.entries(stacks)
    .map(([name, count]) => `${count} ${name}`)
    .join(' · ') || '—';
  const caches = Object.values(state.disk).reduce((sum, item) => sum + (item.cleanable || 0), 0);
  const info = state.system || {};
  const rows = [
    ['Node', info.node || '—'],
    ['Python', info.python || '—'],
    ['Projects', stackText],
    ['Open ports', info.ports ?? '—'],
    ['Caches', fmt(caches)],
    ['Startup', info.autostart ? 'on' : 'off'],
    ['WSL', info.wsl && info.wsl.length ? info.wsl.join(', ') : '—'],
  ];
  machineEl.replaceChildren();
  for (const [label, value] of rows) {
    const key = document.createElement('div');
    key.className = 'stat-label';
    key.textContent = label;
    const val = document.createElement('div');
    val.className = 'stat-value';
    val.textContent = String(value);
    val.title = String(value);
    machineEl.append(key, val);
  }
  if (machineCount) {
    machineCount.textContent = info.version ? `v${info.version}` : '';
  }
}

function renderRecent() {
  if (!recentList) return;
  const items = state.projects
    .map((project) => {
      const git = project.checks.git;
      const stamp = git && git.last_commit
        ? new Date(git.last_commit).getTime()
        : (project.mtime || 0) * 1000;
      return { project, git, stamp };
    })
    .sort((left, right) => right.stamp - left.stamp)
    .slice(0, 6);
  recentCount.textContent = items.length ? `${items.length} repos` : '';
  recentList.replaceChildren();
  if (!items.length) {
    recentList.append(feedRow('blue', 'No projects yet', '', null));
    return;
  }
  for (const { project, git, stamp } of items) {
    const when = stamp ? relTime(new Date(stamp).toISOString()) : '—';
    const dirty = git && git.dirty ? ` · ${git.dirty} changed` : '';
    const what = git && git.last_commit ? `${project.name} · ${git.branch || 'git'}` : `${project.name} · no git`;
    recentList.append(
      feedRow('blue', what, `${when}${dirty}`, () => scrollToProject(project.id))
    );
  }
}

async function fetchSystem() {
  try {
    const res = await fetch('/api/system');
    if (!res.ok) return;
    state.system = await res.json();
    renderMachine();
  } catch {
    /* ignore */
  }
}

async function fetchLogs(id) {
  try {
    const res = await fetch(`/api/projects/${id}/logs`);
    if (!res.ok) return;
    const data = await res.json();
    state.logs[id] = data.lines || [];
  } catch {
    /* server went away; keep old logs */
  }
}

async function fetchDisk(id) {
  if (state.disk[id] || state.diskLoading.has(id)) return;
  state.diskLoading.add(id);
  try {
    const res = await fetch(`/api/projects/${id}/disk`);
    if (res.ok) {
      state.disk[id] = await res.json();
      render();
    }
  } catch {
    /* ignore */
  } finally {
    state.diskLoading.delete(id);
  }
}

async function fetchGroups() {
  try {
    const res = await fetch('/api/groups');
    if (!res.ok) return;
    const data = await res.json();
    state.groups = data.groups || [];
    const current = groupSelect.value;
    groupSelect.replaceChildren(new Option('All groups', ''));
    for (const group of state.groups) {
      groupSelect.append(new Option(`${group.name} (${group.projects.length})`, group.name));
    }
    if (current && state.groups.some((group) => group.name === current)) {
      groupSelect.value = current;
    }
  } catch {
    /* ignore */
  }
}

async function fetchAutostart() {
  try {
    const res = await fetch('/api/autostart');
    if (!res.ok) return;
    state.autostart = await res.json();
    startupBtn.textContent = `Startup: ${state.autostart.enabled ? 'on' : 'off'}`;
    startupBtn.disabled = !state.autostart.supported;
    startupBtn.title = state.autostart.path || 'not supported on this platform';
  } catch {
    /* ignore */
  }
}

async function fetchWsl() {
  try {
    const res = await fetch('/api/wsl');
    if (!res.ok) return;
    const data = await res.json();
    if (!data.available) return;
    wslSelect.hidden = false;
    wslSelect.replaceChildren(new Option('WSL…', ''));
    for (const distro of data.distros) {
      wslSelect.append(new Option(distro.name, distro.root));
    }
  } catch {
    /* ignore */
  }
}

async function load() {
  const root = rootInput.value.trim();
  const url = root ? `/api/projects?root=${encodeURIComponent(root)}` : '/api/projects';
  try {
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.statusText);
    state.projects = data.projects || [];
    state.root = data.root || '';
    localStorage.setItem('shelf.root', state.root);
    clearError();
  } catch (err) {
    showError(`Cannot scan: ${err.message}`);
    return;
  }

  const wanted = state.projects.filter((p) => state.open.has(p.id) || p.running || p.fixing);
  await Promise.all(wanted.map((p) => fetchLogs(p.id)));
  await fetchGroups();
  await fetchActivity();
  await fetchSystem();
  for (const project of state.projects) {
    fetchDisk(project.id);
  }
  render();
  if (!modal.hidden) refreshPorts();
}

async function runAction(id, action) {
  state.busy.add(id);
  render();
  try {
    const res = await fetch(`/api/projects/${id}/${action}`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.statusText);
    if (action === 'run' || action === 'fix') {
      state.open.add(id);
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
  } catch (err) {
    showError(err.message);
  } finally {
    state.busy.delete(id);
    await load();
  }
}

async function cleanAction(id) {
  const disk = state.disk[id];
  const project = state.projects.find((p) => p.id === id);
  if (!disk || !project) return;
  const names = disk.items.map((item) => item.name);
  if (!confirm(`Delete in ${project.name}:\n\n${names.join(', ')}\n\nThis frees ${fmt(disk.cleanable)}.`)) {
    return;
  }
  try {
    const res = await fetch(`/api/projects/${id}/clean`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items: names }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.statusText);
    delete state.disk[id];
    showError(`Freed ${fmt(data.freed)} in ${project.name}`);
    setTimeout(clearError, 4000);
    await load();
  } catch (err) {
    showError(err.message);
  }
}

async function refreshPorts() {
  try {
    const res = await fetch('/api/ports');
    if (!res.ok) return;
    const data = await res.json();
    state.ports = data.ports || [];
    renderPorts();
  } catch {
    /* ignore */
  }
}

function renderPorts() {
  portsList.replaceChildren();
  if (!state.ports.length) {
    portsList.textContent = 'No listening ports.';
    return;
  }
  const head = document.createElement('div');
  head.className = 'port-row head';
  for (const text of ['Port', 'Process', 'PID', 'Project', 'Action']) {
    const cell = document.createElement('span');
    cell.textContent = text;
    head.append(cell);
  }
  portsList.append(head);
  for (const row of state.ports) {
    const line = document.createElement('div');
    line.className = 'port-row';
    const port = document.createElement('span');
    port.className = 'port-num';
    port.textContent = row.port;
    const proc = document.createElement('span');
    proc.className = 'port-proc';
    proc.textContent = row.process || '—';
    const pid = document.createElement('span');
    pid.className = 'port-pid';
    pid.textContent = row.pid ? String(row.pid) : '';
    const project = document.createElement('span');
    project.className = 'port-proj';
    project.textContent = row.project || '';
    const kill = document.createElement('button');
    kill.className = 'btn ghost';
    kill.textContent = 'Kill';
    kill.disabled = !row.pid || row.own;
    kill.addEventListener('click', async () => {
      const res = await fetch(`/api/ports/${row.port}/kill`, { method: 'POST' });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        showError(data.detail || 'cannot kill this process');
      }
      refreshPorts();
    });
    line.append(port, proc, pid, project, kill);
    portsList.append(line);
  }
}

grid.addEventListener('click', async (event) => {
  const target = event.target.closest('[data-action]');
  if (!target) return;
  const card = target.closest('.card');
  if (!card) return;
  const id = card.dataset.id;
  const action = target.dataset.action;

  if (action === 'logs') {
    if (state.open.has(id)) {
      state.open.delete(id);
    } else {
      state.open.add(id);
      await fetchLogs(id);
    }
    render();
    return;
  }
  if (action === 'clean') {
    await cleanAction(id);
    return;
  }
  if (action === 'run' || action === 'stop' || action === 'fix') {
    await runAction(id, action);
  }
});

rootInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    rootInput.blur();
    load();
  }
});

rescanBtn.addEventListener('click', () => {
  rootInput.blur();
  load();
});

groupStart.addEventListener('click', async () => {
  const name = groupSelect.value;
  if (!name) {
    showError('Choose a group first');
    return;
  }
  const res = await fetch('/api/groups/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    showError(data.detail || 'cannot start group');
  }
  setTimeout(load, 600);
});

groupStop.addEventListener('click', async () => {
  const name = groupSelect.value;
  if (!name) {
    showError('Choose a group first');
    return;
  }
  await fetch('/api/groups/stop', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  });
  setTimeout(load, 400);
});

startupBtn.addEventListener('click', async () => {
  if (!state.autostart) return;
  const res = await fetch('/api/autostart', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled: !state.autostart.enabled }),
  });
  if (res.ok) {
    await fetchAutostart();
  }
});

wslSelect.addEventListener('change', () => {
  if (wslSelect.value) {
    rootInput.value = wslSelect.value;
    load();
  }
});

portsBtn.addEventListener('click', async () => {
  modal.hidden = false;
  await refreshPorts();
});

modalClose.addEventListener('click', () => {
  modal.hidden = true;
});

modal.addEventListener('click', (event) => {
  if (event.target === modal) modal.hidden = true;
});

const savedRoot = localStorage.getItem('shelf.root');
if (savedRoot) rootInput.value = savedRoot;

load();
fetchAutostart();
fetchWsl();
setInterval(() => {
  if (!document.hidden && state.busy.size === 0) load();
}, 4000);
