// The whole life of jobs, through api/ops/ as the workflows drive it. It writes: run it against
// a feature's preview only, with that feature's QUEUE_KEY:
//
//   QUEUE_KEY=... node tests/flow.mjs https://http-arena-queue.genhttp.run/features/<feature>/
//
// It expects a queue with nothing on the bench host and nothing waiting when it starts, which a
// fresh feature has. Exits 0 when everything passed.

const base = new URL(process.argv[2] || '');
const key = process.env.QUEUE_KEY;
if (!key || !base.pathname.includes('/features/')) {
  console.error('usage: QUEUE_KEY=... node tests/flow.mjs <a feature preview url>');
  process.exit(2);
}

const failures = [];
const check = (ok, what) => { if (!ok) failures.push(what); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}`); };

async function call(method, path, body) {
  const r = await fetch(new URL(path, base), {
    method,
    headers: { 'X-Queue-Key': key, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(15000)
  });
  const text = await r.text();
  return { status: r.status, json: text ? JSON.parse(text) : null };
}

const snapshot = async () => (await fetch(new URL('api/queue', base))).json();
const sha = (c) => c.repeat(40);
const sig = (c) => c.repeat(64);

function registration(pr, requester, framework, extra = {}) {
  return {
    pr, prTitle: `Test <b>${pr}</b>`, prAuthor: requester, requester, association: 'CONTRIBUTOR',
    command: 'benchmark', framework, profile: 'baseline,json-tls', save: false, compare: '',
    specOnly: false, resilienceOnly: false, commentUrl: `https://github.com/http-arena/HttpArena/pull/${pr}#issuecomment-1`,
    requestUrl: 'https://github.com/http-arena/HttpArena/actions/runs/1', ...extra
  };
}

const unit = (framework, type) => ({ framework, type, profiles: ['baseline', 'json-tls'], spec: false, resilience: false });

const start = await snapshot();
check(start.active.length === 0 && start.queue.length === 0, 'the preview starts with an empty queue');
await call('POST', 'api/ops/runner', { paused: false });

// an experimental entry asks first, a flagship one second
const a = (await call('POST', 'api/ops/jobs', registration(9001, 'alice', 'exp-fw'))).json.id;
const b = (await call('POST', 'api/ops/jobs', registration(9002, 'bob', 'flag-fw'))).json.id;
let s = await snapshot();
check(s.pending.some((j) => j.id === a) && s.pending.some((j) => j.id === b), 'registered jobs wait for approval');

let r = await call('POST', `api/ops/jobs/${a}/approve`, { sha: sha('a'), units: [unit('exp-fw', 'experimental')], signature: sig('a') });
check(r.status === 200 && r.json.position === 1, 'the first approval is placed first');
r = await call('POST', `api/ops/jobs/${b}/approve`, { sha: sha('b'), units: [unit('flag-fw', 'flagship')], signature: sig('b') });
check(r.status === 200 && r.json.position === 1, 'a flagship job approved later goes ahead of it');

s = await snapshot();
check(s.queue.map((j) => j.id).join() === [b, a].join(), 'the queue is flagship first');
check(s.queue[0].creditHours === 4 && s.queue[1].creditHours === 0, 'only the flagship job has the credit');
check(s.queue[1].etaStart === s.queue[0].etaEnd, 'the second starts when the first ends');
check(s.queue[0].prTitle === 'Test <b>9002</b>', 'the title is kept as text');

r = await call('POST', `api/ops/jobs/${a}/approve`, { sha: sha('a'), units: [], signature: sig('a') });
check(r.status === 409, 'a job is approved once');

// the same run asked for again replaces the older one
const a2 = (await call('POST', 'api/ops/jobs', registration(9001, 'alice', 'exp-fw'))).json.id;
r = await call('POST', `api/ops/jobs/${a2}/approve`, { sha: sha('c'), units: [unit('exp-fw', 'experimental')], signature: sig('c') });
s = await snapshot();
check(s.recent.some((j) => j.id === a && j.state === 'superseded') && s.queue.some((j) => j.id === a2), 'a newer approval of the same run replaces the older');

// claim, run, finish
r = await call('POST', 'api/ops/claim');
check(r.json.reason === 'claimed' && r.json.job.id === b && r.json.job.signature === sig('b') && r.json.job.sha === sha('b'), 'claim hands out the first job with its signature');
r = await call('POST', 'api/ops/claim');
check(r.json.reason === 'busy' && !r.json.job, 'nothing else is claimed while one is dispatched');

await call('POST', `api/ops/jobs/${b}/dispatched`, { runId: 42, runUrl: 'https://github.com/http-arena/HttpArena/actions/runs/42' });
r = await call('GET', 'api/ops/current');
check(r.json.active.length === 1 && r.json.active[0].runId === 42, 'current names the run on the bench host');

const started = new Date(Date.now() - 20 * 60e3).toISOString();
await call('POST', `api/ops/jobs/${b}/start`, { startedAt: started });
s = await snapshot();
check(s.runner.state === 'running' && s.active[0].id === b, 'the started job is running');

r = await call('POST', `api/ops/jobs/${b}/finish`, {
  conclusion: 'success', startedAt: started, finishedAt: new Date().toISOString(),
  timings: [{ framework: 'flag-fw', kind: 'profile', profile: 'baseline', seconds: 500 }, { framework: '', kind: 'job', profile: '', seconds: 40 }]
});
check(r.status === 204, 'finish is taken');
s = await snapshot();
check(s.recent.some((j) => j.id === b && j.state === 'done') && s.runner.state === 'idle', 'the finished job is recent and the host idle');
check(s.usage.some((u) => u.login === 'bob' && u.hours > 0.3), 'bob is charged for his run');

// bob asks again: his new job goes behind alice's, though flagship
const b2 = (await call('POST', 'api/ops/jobs', registration(9003, 'bob', 'flag-fw'))).json.id;
await call('POST', `api/ops/jobs/${b2}/approve`, { sha: sha('d'), units: [unit('flag-fw', 'flagship')], signature: sig('d') });
s = await snapshot();
const mine = s.queue.find((j) => j.id === b2);
check(mine && mine.penaltyHours > 0 && mine.usageHours > 0, 'bob\'s next job carries his fair share');

// pause holds the queue
await call('POST', 'api/ops/runner', { paused: true });
r = await call('POST', 'api/ops/claim');
check(r.json.reason === 'paused', 'a paused bench host gets nothing');
s = await snapshot();
check(s.runner.state === 'paused', 'the page says paused');
await call('POST', 'api/ops/runner', { paused: false });

// requeue: the run never got going
r = await call('POST', 'api/ops/claim');
const claimed = r.json.job.id;
await call('POST', `api/ops/jobs/${claimed}/requeue`, { note: 'dispatch failed' });
s = await snapshot();
check(s.queue.some((j) => j.id === claimed) && s.active.length === 0, 'a requeued job is back in line');

// bump, cancel, reject
const last = s.queue[s.queue.length - 1].id;
await call('POST', `api/ops/jobs/${last}/bump`);
s = await snapshot();
check(s.queue[0].id === last && s.queue[0].bumped, 'a bumped job goes first');

for (const j of s.queue) await call('POST', `api/ops/jobs/${j.id}/cancel`, { note: 'test over' });
const c = (await call('POST', 'api/ops/jobs', registration(9004, 'carol', 'exp-fw'))).json.id;
await call('POST', `api/ops/jobs/${c}/reject`, { note: 'not approved' });
s = await snapshot();
check(s.queue.length === 0 && s.pending.length === 0, 'cancelled and rejected jobs leave the queue');
check(s.recent.some((j) => j.id === c && j.state === 'rejected'), 'a rejected job is listed as such');

r = await call('POST', 'api/ops/jobs', { pr: 1, requester: 'x y', command: 'benchmark', framework: 'a;b' });
check(r.status === 400, 'a registration with bad names is refused');

if (failures.length) {
  console.log(`\n${failures.length} failed`);
  process.exit(1);
}
console.log('\nall passed');
