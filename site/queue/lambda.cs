// HttpArena's benchmark queue. Every run asked for on a pull request - a benchmark, the
// compliance suites, the resilience suite - waits here for the one bench host, in an order that
// puts flagship and emerging entries first and makes whoever used the bench host a lot lately
// wait a little longer. The page shows the queue live, with when each run should start.
//
// HttpArena's workflows keep it (the repository's scripts/bench_queue.py):
//   pr-commands.yml    registers a request, and once a maintainer approved it on GitHub, queues it
//   queue.yml          every few minutes, and when a run ends: reports what the bench host did,
//                      then claims the next job and starts benchmark-pr.yml for it
//
//   GET  api/queue                       the snapshot: running, the queue with ETAs, awaiting approval, recent
//   GET  api/jobs/{id}                   one job, as the snapshot has it
//   GET  events                          text/event-stream: the snapshot, again whenever it changes
//
//   POST api/ops/jobs                    register a request                  \
//   POST api/ops/jobs/{id}/approve       queue it: commit, entries, signature |
//   POST api/ops/jobs/{id}/reject        it was not approved                  |
//   POST api/ops/jobs/{id}/cancel        take it out before it runs           |
//   POST api/ops/jobs/{id}/bump          run it next                          |  X-Queue-Key:
//   POST api/ops/claim                   the next job to start, if the host is free   |  QUEUE_KEY
//   POST api/ops/jobs/{id}/dispatched    the run that was started for it      |
//   POST api/ops/jobs/{id}/requeue       the run never got going: back in line |
//   POST api/ops/jobs/{id}/start         it is on the bench host              |
//   POST api/ops/jobs/{id}/finish        how it ended, and what its tests took |
//   GET  api/ops/current                 what the queue thinks is on the host |
//   POST api/ops/runner                  whether the bench host is paused     |
//   POST api/ops/timings                 timings learned outside a job        /
//
// The files: Queue.cs keeps the jobs and answers the routes, Planner.cs decides the order and the
// ETAs, Estimates.cs how long a job takes, Store.cs maps the tables of resources/migrations/,
// Hub.cs tells the open pages, Keys.cs checks the key; the page is resources/web/.

// every version reads the same database, so each brings it up to the schema it
// expects first; Evolve applies what is new in resources/migrations/, once each
await using (var connection = await Database.GetConnectionAsync())
{
    var evolve = new Evolve(connection, message => Console.WriteLine(message))
    {
        Locations = [Resources.Root + "migrations"],
        IsEraseDisabled = true
    };

    evolve.Migrate();
}

var queue = new BenchQueue();

var key = ApiKeyAuthentication.Create()
                              .WithHeader("X-Queue-Key")
                              .Authenticator(async (_, given) => await Keys.AuthenticateAsync(given));

var ops = Inline.Create()
                .Post("jobs", (Registration body) => queue.RegisterAsync(body))
                .Post("jobs/:id/approve", (string id, Approval body) => queue.ApproveAsync(id, body))
                .Post("jobs/:id/reject", (string id, Reason body) => queue.RejectAsync(id, body))
                .Post("jobs/:id/cancel", (string id, Reason body) => queue.CancelAsync(id, body))
                .Post("jobs/:id/bump", (string id) => queue.BumpAsync(id))
                .Post("jobs/:id/dispatched", (string id, Dispatch body) => queue.DispatchedAsync(id, body))
                .Post("jobs/:id/requeue", (string id, Reason body) => queue.RequeueAsync(id, body))
                .Post("jobs/:id/start", (string id, Start body) => queue.StartAsync(id, body))
                .Post("jobs/:id/finish", (string id, Finish body) => queue.FinishAsync(id, body))
                .Post("claim", () => queue.ClaimAsync())
                .Get("current", () => queue.CurrentAsync())
                .Post("runner", (RunnerState body) => queue.SetRunnerAsync(body))
                .Post("timings", (TimingBatch body) => queue.TimingsAsync(body))
                .Authentication(key);

var api = Inline.Create()
                .Get("queue", () => queue.SnapshotAsync())
                .Get("jobs/:id", (string id) => queue.JobAsync(id));

/*
 * One generator per open page, for as long as it stays: the snapshot when it connects, again
 * whenever a job moves, and once a minute anyway, since the estimated times move on with the
 * clock (a run over its estimate pushes everything behind it). A comment in between keeps
 * proxies from closing a response that looks idle.
 */
var events = EventSource.Create()
                        .Generator(async connection =>
                        {
                            using var listener = queue.Listen();

                            if (!await connection.DataAsync(await queue.SnapshotAsync()))
                            {
                                return;
                            }

                            var quiet = 0;

                            while (connection.Connected)
                            {
                                var changed = await listener.ChangedAsync(TimeSpan.FromSeconds(20));

                                bool sent;

                                if (changed || ++quiet >= 3)
                                {
                                    quiet = 0;
                                    sent = await connection.DataAsync(await queue.SnapshotAsync());
                                }
                                else
                                {
                                    sent = await connection.CommentAsync("still here");
                                }

                                if (!sent)
                                {
                                    break;
                                }
                            }
                        });

return Layout.Create()
             .Add("api", Layout.Create().Add("ops", ops).Add(api))
             .Add("events", events)
             .Add(Resources.App("web"));
