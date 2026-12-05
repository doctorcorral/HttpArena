// The queue, live: the server sends the whole snapshot on `events` when the page opens, whenever
// a job moves and once a minute; this draws it. Between snapshots the clock runs here - the
// countdown every second, the "in 2 h" texts every half minute - against the server's time.

const REPO = 'https://github.com/http-arena/HttpArena';
const $ = (id) => document.getElementById(id);

let snap = null;
let skew = 0;           // server clock minus this one, in ms
let query = '';

const now = () => Date.now() + skew;

// ── formatting ────────────────────────────────────────────────────────────────

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const time = (iso) => (iso ? new Date(iso).getTime() : NaN);

function dur(seconds, short = false) {
  seconds = Math.max(0, Math.round(seconds));
  if (seconds < 60) return short ? '<1m' : 'under a minute';
  const m = Math.round(seconds / 60);
  if (m < 60) return short ? `${m}m` : `${m} min`;
  const h = Math.floor(m / 60), r = m % 60;
  if (short) return r ? `${h}h ${r}m` : `${h}h`;
  return r ? `${h} h ${r} min` : `${h} h`;
}

function rel(ms) {
  const d = ms - now();
  if (Math.abs(d) < 45e3) return d >= 0 ? 'any moment' : 'just now';
  return d > 0 ? `in ${dur(d / 1e3)}` : `${dur(-d / 1e3)} ago`;
}

const clockFmt = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' });
const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'short' });
const fullFmt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

function clock(ms) {
  const d = new Date(ms), today = new Date(now());
  const same = d.toDateString() === today.toDateString();
  return same ? clockFmt.format(d) : `${dayFmt.format(d)} ${clockFmt.format(d)}`;
}

function lcdTime(seconds) {
  seconds = Math.max(0, Math.round(seconds));
  const h = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60), s = seconds % 60;
  const p = (n) => String(n).padStart(2, '0');
  return h ? `${h}:${p(m)}:${p(s)}` : `${p(m)}:${p(s)}`;
}

const hours = (h) => (h >= 10 ? Math.round(h) : Math.round(h * 10) / 10) + ' h';

const safeUrl = (u) => (typeof u === 'string' && u.startsWith('https://github.com/') ? u : '');

// ── pieces ────────────────────────────────────────────────────────────────────

const who = (login) => login
  ? `<a class="who" href="https://github.com/${esc(login)}" title="${esc(login)} on GitHub"><img src="https://github.com/${esc(login)}.png?size=64" alt="" loading="lazy" width="20" height="20">${esc(login)}</a>`
  : '';

const prLink = (j) => `<a href="${REPO}/pull/${j.pr}"><span class="pr">#${j.pr}</span>${esc(j.prTitle || 'Pull request')}</a>`;

function entries(j, max = 6) {
  if (j.framework === 'all' && !j.entries.length) return '<span class="chip">every subscribed entry</span>';
  const list = j.entries.slice(0, max).map((e) =>
    `<span class="chip t-${esc(e.type || 'none')}" title="${esc(e.type || 'type known once approved')}"><i class="led"></i>${esc(e.name)}</span>`).join('');
  const more = j.entries.length > max ? `<span class="more">+${j.entries.length - max} more</span>` : '';
  return list + more;
}

function what(j) {
  if (j.specOnly) return 'compliance suites';
  if (j.resilienceOnly) return 'resilience suite';
  const tests = j.profile ? j.profile.split(',').join(', ') : 'every test';
  const n = j.tests ? ` · ${j.tests} test run${j.tests === 1 ? '' : 's'}` : '';
  return tests + n;
}

function flags(j) {
  const out = [`<span class="chip c-flag">${esc(j.command)}</span>`];
  if (j.save) out.push('<span class="chip c-flag" title="Results are committed to the pull request">--save</span>');
  if (j.compare) out.push(`<span class="chip c-flag">compare ${esc(j.compare)}</span>`);
  return out.join('');
}

function badges(j) {
  const out = [];
  if (j.bumped) out.push('<span class="chip c-bump">moved to the front</span>');
  if (j.creditHours > 0) out.push(`<span class="chip c-tier" title="Every entry is flagship or emerging">priority +${hours(j.creditHours)}</span>`);
  if (j.penaltyHours > 0.05) out.push(`<span class="chip c-share" title="Recent use of the bench host">fair share −${hours(j.penaltyHours)}</span>`);
  if (j.maintainer) out.push('<span class="chip c-maint">maintainer</span>');
  return out.join('');
}

function why(j) {
  if (j.bumped) return 'A maintainer moved this run to the front of the queue.';
  const approved = time(j.approvedAt);
  const parts = [`Approved ${clock(approved)} (${rel(approved)}).`];
  if (j.creditHours > 0) parts.push(`Every entry it runs is flagship or emerging, so it is placed as if approved ${hours(j.creditHours)} earlier.`);
  if (j.maintainer) parts.push(`${esc(j.requester)} is a maintainer, so their runs are not charged.`);
  else if (j.penaltyHours > 0.05) {
    const bits = [];
    if (j.usageHours > 0.05) bits.push(`${hours(j.usageHours)} of the bench host ${esc(j.requester)} used lately, as it counts now`);
    if (j.aheadHours > 0.05) bits.push(`${hours(j.aheadHours)} of their own runs ahead of it in this queue`);
    parts.push(`It is placed ${hours(j.penaltyHours)} later for ${bits.join(' and ')}.`);
  } else parts.push(`${esc(j.requester)} has not used the bench host lately, so nothing is added.`);
  const effective = approved + (j.penaltyHours - j.creditHours) * 3600e3;
  parts.push(`Its place is therefore ${clock(effective)}; the runs above it are placed earlier.`);
  if (!j.estimated) parts.push('The estimate is a rough guess until the entries are resolved.');
  return parts.join(' ');
}

function matches(j) {
  if (!query) return true;
  const q = query.replace(/^#/, '').replace(/^@/, '').toLowerCase();
  if (/^\d+$/.test(q)) return String(j.pr) === q;
  return [j.requester, j.prAuthor, j.prTitle, j.id, ...j.entries.map((e) => e.name)]
    .some((s) => (s || '').toLowerCase().includes(q));
}

// ── drawing ───────────────────────────────────────────────────────────────────

function drawStatus() {
  const r = snap.runner;
  const led = $('runner-led');
  led.className = 'led ' + ({ running: 'g blink', starting: 'b blink', idle: 'g', paused: 'a' }[r.state] || '');
  $('runner-state').textContent = { running: 'Running', starting: 'Starting', idle: 'Idle', paused: 'Paused' }[r.state] || r.state;
  $('runner-sub').textContent = r.state === 'paused' ? 'maintainers are using it'
    : r.lastSeen ? `checked ${rel(time(r.lastSeen))}` : 'not checked in yet';

  const t = snap.totals;
  $('lcd-queued').textContent = String(t.queued);
  $('queued-sub').textContent = t.queued ? `≈ ${dur(t.queuedSeconds)} of runs` : 'nothing waiting';
  const busy = Math.min(100, Math.round((t.busySecondsDay / 86400) * 100));
  $('lcd-busy').textContent = String(busy);
  $('busy-sub').textContent = `${t.finishedDay} run${t.finishedDay === 1 ? '' : 's'} finished`;
}

function drawNow() {
  const body = $('now-body'), bay = $('now');
  bay.classList.toggle('paused', snap.runner.paused);
  const a = snap.active[0];

  if (!a) {
    body.innerHTML = snap.runner.paused
      ? '<p class="empty"><b>Paused.</b> Maintainers are running benchmarks on the bench host by hand, so the queue holds until they are done. The times below assume it resumes now.</p>'
      : snap.queue.length
        ? '<p class="empty"><b>Free.</b> The next run is being started.</p>'
        : '<p class="empty"><b>Free.</b> Nothing is waiting: a run starts within minutes of being approved.</p>';
    return;
  }

  const started = a.state === 'running' && a.startedAt;
  const run = safeUrl(a.runUrl);
  body.innerHTML = `
    <div class="run">
      ${who(a.requester)}
      <div class="title">${prLink(a)}</div>
      <div class="side" id="now-side"></div>
      <div class="meta">${entries(a, 10)}</div>
      <div class="meta" style="grid-column:2/4">${flags(a)}<span>${esc(what(a))}</span>${a.sha ? `<span>commit <code>${esc(a.sha)}</code></span>` : ''}</div>
      <div class="progress${started ? '' : ' wait'}" id="now-bar"><i></i></div>
      <div class="line" id="now-line"></div>
      <div class="line">${run ? `<a href="${esc(run)}">Run log on GitHub</a>` : ''}${safeUrl(a.commentUrl) ? `<a href="${esc(a.commentUrl)}">The request</a>` : ''}</div>
    </div>`;
  tickNow();
}

/** The countdown, the bar and the line under it: every second. */
function tickNow() {
  const a = snap && snap.active[0];
  const lcd = $('lcd-left');
  if (!a) {
    lcd.textContent = '--:--';
    $('left-sub').textContent = snap && snap.runner.paused ? 'paused' : 'nothing running';
    return;
  }
  const end = time(a.etaEnd), left = (end - now()) / 1e3;
  const started = a.state === 'running' && a.startedAt ? time(a.startedAt) : null;

  if (!started) {
    lcd.textContent = lcdTime(a.estimateSeconds);
    $('left-sub').textContent = 'waiting for the runner';
    const line = $('now-line');
    if (line) line.innerHTML = `<span>Handed to GitHub ${rel(time(a.dispatchedAt))}, waiting for the runner to pick it up</span><span>takes ≈ ${dur(a.estimateSeconds)}</span>`;
    return;
  }

  const elapsed = (now() - started) / 1e3;
  const over = elapsed > a.estimateSeconds;
  lcd.textContent = over ? lcdTime(0) : lcdTime(left);
  $('left-sub').textContent = over ? `over by ${dur(elapsed - a.estimateSeconds)}` : `ends ≈ ${clock(end)}`;

  const bar = $('now-bar'), line = $('now-line'), side = $('now-side');
  if (bar) {
    bar.classList.toggle('over', over);
    bar.firstElementChild.style.width = `${Math.min(100, (elapsed / Math.max(1, a.estimateSeconds)) * 100)}%`;
  }
  if (line) {
    line.innerHTML = `<span>started ${clock(started)}</span><span>${dur(elapsed)} of ≈ ${dur(a.estimateSeconds)}</span>` +
      (over ? `<span class="off">over its estimate by ${dur(elapsed - a.estimateSeconds)}</span>` : `<span>ends ≈ ${clock(end)}</span>`);
  }
  if (side) side.innerHTML = `approved ${rel(time(a.approvedAt))}`;
}

function drawQueue() {
  const list = $('queue');
  const shown = snap.queue.filter(matches);
  $('next-sum').textContent = snap.queue.length
    ? `${snap.queue.length} run${snap.queue.length === 1 ? '' : 's'} · ≈ ${dur(snap.totals.queuedSeconds)}${snap.runner.paused ? ' · times assume the pause ends now' : ''}`
    : '';

  if (!snap.queue.length) {
    list.innerHTML = '<li class="empty">The queue is empty.</li>';
    return;
  }
  if (!shown.length) {
    list.innerHTML = '<li class="empty">No queued run matches.</li>';
    return;
  }

  // a redraw keeps the explanations somebody opened open
  const open = new Set([...list.querySelectorAll('details[open]')].map((d) => d.closest('li').id));

  list.innerHTML = shown.map((j) => {
    const start = time(j.etaStart);
    return `
    <li class="job${query ? ' hit' : ''}" id="job-${esc(j.id)}">
      <div class="slot" title="Position in the queue"><b>${j.position}</b></div>
      <div class="eta" title="Estimated start: ${esc(fullFmt.format(new Date(start)))}"><b>${clock(start)}</b><span>${rel(start)}</span></div>
      <div class="main">
        <div class="title">${prLink(j)}</div>
        <div class="meta">${who(j.requester)}${entries(j)}</div>
        <div class="meta">${flags(j)}<span>${esc(what(j))}</span></div>
      </div>
      <div class="right"><span class="dur" title="Estimated length">≈ ${dur(j.estimateSeconds)}</span>${badges(j)}</div>
      <details class="why"${open.has(`job-${j.id}`) ? ' open' : ''}><summary>Why here?</summary><p>${why(j)}</p></details>
    </li>`;
  }).join('');
}

function drawPending() {
  const list = $('pending-list');
  const shown = snap.pending.filter(matches);
  $('pending-sum').textContent = snap.pending.length ? `${snap.pending.length}` : '';

  if (!snap.pending.length) {
    list.innerHTML = '<li class="empty">No request is waiting for approval.</li>';
    return;
  }
  if (!shown.length) {
    list.innerHTML = '<li class="empty">No request waiting for approval matches.</li>';
    return;
  }

  list.innerHTML = shown.map((j) => {
    const approve = safeUrl(j.requestUrl);
    return `
    <li class="job${query ? ' hit' : ''}" id="job-${esc(j.id)}">
      <div class="main">
        <div class="title">${prLink(j)}</div>
        <div class="meta">${who(j.requester)}${entries(j)}${flags(j)}<span>${esc(what(j))}</span></div>
      </div>
      <div class="right">
        <span class="dur" title="Rough length">≈ ${dur(j.estimateSeconds)}</span>
        <span class="more">asked ${rel(time(j.requestedAt))}</span>
        ${approve ? `<a class="more" href="${esc(approve)}" title="Maintainers approve it on GitHub">review on GitHub</a>` : ''}
      </div>
    </li>`;
  }).join('');
}

function drawShare() {
  const list = $('share-list');
  const rows = snap.usage;
  if (!rows.length) {
    list.innerHTML = '<li class="empty">Nobody has used the bench host in the last 7 days.</li>';
    return;
  }
  const top = Math.max(...rows.map((u) => u.decayedHours), 0.1);
  list.innerHTML = rows.map((u) => `
    <li title="${u.runs} run${u.runs === 1 ? '' : 's'}, ${hours(u.hours)} in 7 days; counts ${hours(u.decayedHours)} now">
      ${who(u.login)}
      <span class="bar"><i style="width:${Math.max(2, (u.decayedHours / top) * 100)}%"></i></span>
      <span class="h">${hours(u.decayedHours)}</span>
    </li>`).join('');
}

function drawRules() {
  const r = snap.rules;
  document.querySelectorAll('[data-rule="credit"]').forEach((e) => { e.textContent = `${r.creditHours} hours`; });
  document.querySelectorAll('[data-rule="penalty"]').forEach((e) => { e.textContent = r.penaltyPerHour === 1 ? '1 hour' : `${r.penaltyPerHour} hours`; });
  document.querySelectorAll('[data-rule="half"]').forEach((e) => { e.textContent = r.halfLifeHours % 24 === 0 ? `${r.halfLifeHours / 24} days` : `${r.halfLifeHours} hours`; });
}

const RESULT = {
  done: ['g', 'Done'], failed: ['r', 'Failed'], cancelled: ['', 'Cancelled'],
  rejected: ['', 'Not approved'], superseded: ['', 'Replaced']
};

function drawRecent() {
  const body = $('recent-body');
  const shown = snap.recent.filter(matches);
  $('recent-sum').textContent = 'last 7 days';
  if (!shown.length) {
    body.innerHTML = `<tr><td colspan="7" class="empty">${snap.recent.length ? 'Nothing recent matches.' : 'Nothing finished in the last 7 days.'}</td></tr>`;
    return;
  }
  body.innerHTML = shown.map((j) => {
    const [led, label] = RESULT[j.state] || ['', j.state];
    const took = j.startedAt && j.finishedAt ? (time(j.finishedAt) - time(j.startedAt)) / 1e3 : null;
    const off = took != null && j.estimateSeconds ? (took - j.estimateSeconds) / j.estimateSeconds : null;
    const run = safeUrl(j.runUrl), req = safeUrl(j.commentUrl);
    return `
    <tr id="job-${esc(j.id)}">
      <td><span class="res"><i class="led ${led}"></i>${label}</span>${j.note ? `<span class="sub">${esc(j.note)}</span>` : ''}</td>
      <td>${prLink(j)}<span class="sub">${j.entries.slice(0, 4).map((e) => esc(e.name)).join(', ')}${j.entries.length > 4 ? ` +${j.entries.length - 4}` : ''} · ${esc(what(j))}</span></td>
      <td>${who(j.requester)}</td>
      <td class="n">${took != null ? dur(took, true) : '—'}</td>
      <td class="n">${took != null ? `<span class="${Math.abs(off) <= 0.15 ? 'on-est' : 'off'}" title="Estimated ${dur(j.estimateSeconds)}">${off >= 0 ? '+' : '−'}${Math.round(Math.abs(off) * 100)}%</span>` : '—'}</td>
      <td title="${esc(fullFmt.format(new Date(time(j.finishedAt))))}">${clock(time(j.finishedAt))}</td>
      <td>${run ? `<a href="${esc(run)}">log</a>` : req ? `<a href="${esc(req)}">request</a>` : ''}</td>
    </tr>`;
  }).join('');
}

function draw() {
  if (!snap) return;
  drawStatus();
  drawNow();
  drawQueue();
  drawPending();
  drawShare();
  drawRules();
  drawRecent();
  const hits = query ? [...snap.queue, ...snap.pending, ...snap.recent, ...snap.active].filter(matches).length : null;
  $('find-note').textContent = query ? `${hits} match${hits === 1 ? '' : 'es'}` : '';
}

// ── finding a run ─────────────────────────────────────────────────────────────

function fromHash() {
  const h = decodeURIComponent(location.hash.slice(1));
  const m = h.match(/^(?:pr-(\d+)|u-([A-Za-z0-9-]+)|job-([a-z0-9]+))$/);
  if (!m) return;
  query = m[1] ? m[1] : m[2] ? m[2] : m[3];
  $('find').value = m[1] ? `#${m[1]}` : m[2] ? `@${m[2]}` : m[3];
}

$('find').addEventListener('input', (e) => {
  query = e.target.value.trim();
  draw();
});

window.addEventListener('hashchange', () => { fromHash(); draw(); });
fromHash();

// ── theme ─────────────────────────────────────────────────────────────────────

$('theme').addEventListener('click', () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark';
  try { localStorage.setItem('theme', root.dataset.theme); } catch { /* private mode */ }
});

// ── the stream ────────────────────────────────────────────────────────────────

const live = $('live');
const stream = new EventSource('events');

stream.addEventListener('message', (event) => {
  snap = JSON.parse(event.data);
  skew = time(snap.now) - Date.now();
  draw();
});

function status() {
  const on = stream.readyState === EventSource.OPEN;
  live.classList.toggle('on', on);
  live.lastElementChild.textContent = on ? 'Live' : 'Reconnecting';
}

stream.addEventListener('open', status);
stream.addEventListener('error', status);

setInterval(tickNow, 1000);
setInterval(draw, 30000);
