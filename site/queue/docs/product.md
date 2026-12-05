# HttpArena benchmark queue

The live queue of HttpArena's benchmark runs: what is on the bench host now, what runs next, and
when each pull request's run is estimated to start. It also decides that order.

## Who it is for

- **Contributors** who asked for a run on their pull request (a benchmark, the compliance suites or
  the resilience suite) and want to know when it will happen, instead of watching GitHub's Actions tab.
- **Maintainers**, who approve runs and want to see the backlog, who is using the bench host, and
  whether something is stuck.

## What it does

- **Queues every run** asked for on a pull request. A request appears as soon as somebody comments,
  waits for a maintainer's approval on GitHub, then joins the queue. The bench host runs one job at a
  time; the next one starts by itself when the last one ends, without anybody approving it again.
- **Orders the queue fairly.** A run is placed by when it was approved, moved earlier when every
  entry in it is a flagship or emerging framework, and later the more of the bench host its
  requester used lately (hours halve every two days; a week back at most). Maintainers are not
  charged, and can move a run to the front. A newer request for the same run replaces the older one.
- **Estimates when each run starts and ends,** from what each test took for that entry the last
  times it ran, learned from the runs' logs. The estimates sharpen as runs finish.
- **Shows it live:** the run on the bench host with a countdown, the queue with start times and why
  each run sits where it does, the requests waiting for approval, who used the bench host lately,
  and what finished in the last week with how close its estimate was.
- **Finds your run:** search by pull request number, GitHub user or entry name, or link straight to
  `#pr-1844`, `#u-login` or `#job-<id>`.
- **Holds while maintainers use the bench host by hand** (GitHub's `RUNNER_LOCAL` variable):
  requests still queue, and the page says it is paused.

## What it does not do

- It never decides *what* runs. A maintainer approves each request on GitHub, which fixes the
  commit and signs the job; the queue only holds the order. See decisions.md.
- It does not run anything or call GitHub. HttpArena's workflows report to it and ask it what is next.
- No accounts: everything shown is public on GitHub already. Changes go through a key only the
  workflows hold.
- Runs started by hand outside the queue (the manual Benchmark workflow) are not shown, though they
  occupy the bench host.
