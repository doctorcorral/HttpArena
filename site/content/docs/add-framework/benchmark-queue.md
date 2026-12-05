---
title: Benchmark Queue
seo_title: "HttpArena Benchmark Queue: when your pull request's run starts"
description: "How a benchmark, compliance or resilience run asked for on a pull request is approved, queued and ordered on HttpArena's single bench host, and where to see when it will start."
weight: 6
---

Every run asked for on a pull request goes through one queue, because there is one bench host and
each run needs all of it. The [queue's page](https://http-arena-queue.genhttp.run/) shows what is
running, everything behind it in order, and when each run is estimated to start. It updates live.

## Asking for a run

Comment on your pull request:

| Command | Runs |
|---|---|
| `/benchmark -f <entry> [-t <test>,...] [--save]` | the entry's tests, or the ones named |
| `/benchmark-multiple -f <entry>,<entry>` | several entries in one run |
| `/benchmark-test -t <test>` | every entry subscribed to a test (maintainers) |
| `/spec -f <entry> [--save]` | the compliance suites the entry lists in `spec` |
| `/resilience -f <entry> [--save]` | the [resilience suite](/docs/test-profiles/resilience/), for entries that opt in |

The request shows on the queue's page straight away, waiting for approval.

## Approval

A maintainer approves every request on GitHub before it joins the queue, because a run executes
the pull request's code on the bench host. The commit that was the pull request's head at the
approval is the commit measured: pushing again after the approval does not change the run, so ask
again for the new code. A new request for the same run replaces the older one that has not started.

Once approved, the request gets a comment with its place in the queue and its estimated start.
Nothing else needs approving: the next run starts by itself when the bench host is free.

## The order

The queue is ordered by approval time, adjusted two ways:

- **Priority:** a run whose entries are all `flagship` or `emerging` ([meta.json](../meta-json/)
  `type`, as on main) is placed as if it were approved **4 hours** earlier.
- **Fair share:** each hour of the bench host the requester used lately places it **1 hour**
  later. A run's hours count fully when it ends and halve every two days; nothing older than a week
  counts. The requester's own runs already ahead in the queue count too, so two requests from one
  person let somebody else's run in between.

Maintainers are not charged for the runs they start, and can move a run to the front. The page's
*Why here?* under each run shows its numbers.

## Estimates

A run's length is the sum of what each of its tests took for that entry on its recent runs, learned
from the runs' logs, or across all entries for a test the entry never ran. A run that goes over its
estimate pushes everything behind it. While maintainers use the bench host by hand, the queue holds
and the page says so; requests still queue.
