# Decisions

## The source is in the HttpArena repository

The code lives in HttpArena's `site/queue/`, beside the workflows that feed it
(`scripts/bench_queue.py`, `.github/workflows/queue.yml`, `pr-commands.yml`, `benchmark-pr.yml`), so a
change to the protocol is reviewed in one pull request. A version of the lambda is saved from there
(tests/README.md says how); nothing here is edited by hand.

## The lambda holds the order; GitHub holds what runs

The bench host runs pull requests' code, so what a job runs must not be up to this lambda. When a
maintainer approves a request on GitHub (the `runner` environment, as before), the approving job
pins the pull request's head commit and signs the job - pull request, commit, entries, tests,
flags - with `QUEUE_SIGNING_KEY`, a GitHub secret this lambda never sees. The lambda stores the
signature with the job and hands it back on `claim`; the queue workflow checks it before it starts
`benchmark-pr.yml`, and refuses (marks rejected) anything that does not verify. Whoever holds
`QUEUE_KEY` can reorder, hold or empty the queue, but cannot make the bench host run something
nobody approved. Because the commit is pinned at approval, code pushed after the approval is not
what runs.

## The workflows push; the lambda never calls out

The lambda needs no connectivity and no GitHub token: `pr-commands.yml` registers and approves
jobs, and `queue.yml` (every ten minutes, and at the end of every run) reports what GitHub says about
the job on the bench host, then claims the next one. Everything under `api/ops/` sits behind the
`X-Queue-Key` header (Keys.cs), compared in constant time, read per request so a new key needs no
deploy.

## One writer, and claims that cannot overlap

Every change takes `_write` (Queue.cs), a semaphore around a context of its own. `claim` therefore
sees and changes the state in one step: it hands out a job only when none is dispatched or running
and the bench host is not paused, and never the same job twice. The database is the platform's
SQLite, one writer anyway; the semaphore makes the rule hold without relying on that.

## The order is computed, never stored

Nothing about positions is kept: Planner.cs derives the order and the ETAs from the jobs and the
learned timings each time a snapshot is made, so a rule change applies to everything already
waiting. Its rules, as constants in Planner.cs:

- effective time = approval time − 4 h (every entry flagship or emerging) + 1 h per hour of the
  bench host the requester used lately, plus their own runs already placed ahead in this queue;
- usage counts runs that ended in the last 7 days, each run's hours halved every 48 h;
- requests from OWNER, MEMBER or COLLABORATOR are neither charged nor delayed;
- a bumped job goes first, earliest bump first.

Ties break on approval time, then id, so the order is stable. A job's effective time never moves
later once its requester stops asking, so nobody waits forever.

## Estimates are learned from the logs

`bench_queue.py` reads each finished run's job log (GitHub timestamps every line) and splits it at the
`##[group]benchmark <entry>` groups and the `=== <entry> / <test> / <N>c` banners into an image
build, each test, the compliance suites and the resilience suite. Queue.cs blends each sample into
`{entry}|{test}` (weight 0.5: an entry's last runs matter most) and `*|{test}` (0.2). Estimates.cs
uses the entry's own number, else the all-entries one, else built-in defaults - the medians of ~95
runs from December 2026. A pending job, not yet resolved into entries and tests, gets a rough guess.

## Times as ISO 8601 text, flags as 0 and 1

As demo-crud does: a value converter writes UTC times as `O`-format text, which sorts as it should
in SQL comparisons, and booleans as integers. Columns are snake_case and mapped explicitly in
Store.cs (the code guard refuses walking the model's properties).

## Live updates with server-sent events

`events` sends the whole snapshot when a page connects, whenever a job moves (Hub.cs puts one
signal in each page's queue of one), and once a minute regardless, since the ETAs move on with the
clock. Comments in between keep proxies from closing the stream. A snapshot is computed at most once
per change or 15 seconds, however many pages ask. The page counts down between snapshots against the
server's clock.

## The page

The board's rack look (http-arena.com): its colours, LEDs and LCDs, and its fonts copied into
`resources/web/fonts/` (all SIL OFL). The header links back to the board's sections. Everything the
pull request author wrote (the title) is escaped before it reaches the page, and only
`https://github.com/` links are followed. Avatars come from GitHub. `design/og.py` renders the social
card. The "Made with GenHTTP Lambda" line links with `rel="nofollow"` while the lambda has no domain
of its own; with one it becomes plain text.

## What was left out

- Requests cannot be cancelled from the page: there are no accounts. A maintainer cancels with
  `POST api/ops/jobs/{id}/cancel`, or cancels the run on GitHub once it started.
- Runs started by hand outside the queue are not tracked.
