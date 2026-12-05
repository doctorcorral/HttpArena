// The queue's operations. The workflows call them through api/ops/ as a job goes along:
//
//   pending      registered from a PR comment; waits for a maintainer to approve it on GitHub
//   queued       approved, with the commit, the entries and GitHub's signature; waits its turn
//   dispatched   claimed by the queue workflow, which started benchmark-pr.yml for it
//   running      the run's benchmark job is on the bench host
//   done failed cancelled            how it ended
//   rejected superseded              not approved, or replaced by a newer approval of the same run
//
// Every change goes through one writer at a time (_write), so a claim cannot hand out a job
// twice or start one while another is on the bench host, whatever runs alongside it. Each
// change tells everybody listening on events (Hub.cs).
//
// What the snapshot shows comes from the records and the learned timings each time it is
// computed - nothing about the order is stored - and a snapshot is kept for a few seconds
// for the browsers that ask at the same moment.

using System.Security.Cryptography;
using System.Text.RegularExpressions;

public sealed class BenchQueue
{
    private static readonly string[] Commands = ["benchmark", "benchmark-multiple", "benchmark-test", "spec", "resilience"];

    private static readonly string[] Open = ["pending", "queued", "dispatched", "running"];

    private static readonly Regex Name = new("^[A-Za-z0-9._-]{1,64}$");

    private static readonly Regex Login = new(@"^[A-Za-z0-9-]{1,39}(\[bot\])?$");

    private static readonly Regex Hex40 = new("^[0-9a-f]{40}$");

    private static readonly Regex Hex64 = new("^[0-9a-f]{64}$");

    private static readonly Regex Word = new("^[A-Za-z_-]{0,32}$");

    private readonly SemaphoreSlim _write = new(1, 1);

    private readonly Hub _hub = new();

    private readonly SemaphoreSlim _compute = new(1, 1);

    private Snapshot _snapshot;

    private DateTime _computed;

    private long _version, _snapshotVersion = -1;

    public Listener Listen() => _hub.Listen();

    // ── what anybody reads ──────────────────────────────────────────────────────────────

    public async ValueTask<Snapshot> SnapshotAsync()
    {
        // one computation at a time; whoever waited gets the one just made
        await _compute.WaitAsync();

        try
        {
            var version = Interlocked.Read(ref _version);

            if (_snapshot != null && _snapshotVersion == version && DateTime.UtcNow - _computed < TimeSpan.FromSeconds(15))
            {
                return _snapshot;
            }

            await using var db = new QueueContext(await Database.GetConnectionAsync());

            _snapshot = await ComputeAsync(db, DateTime.UtcNow);
            _computed = DateTime.UtcNow;
            _snapshotVersion = version;

            return _snapshot;
        }
        finally
        {
            _compute.Release();
        }
    }

    public async ValueTask<JobView> JobAsync(string id)
    {
        var snapshot = await SnapshotAsync();

        var view = snapshot.Active.Concat(snapshot.Queue).Concat(snapshot.Pending).Concat(snapshot.Recent).FirstOrDefault(j => j.Id == id);

        if (view != null)
        {
            return view;
        }

        await using var db = new QueueContext(await Database.GetConnectionAsync());

        var job = await db.Jobs.AsNoTracking().FirstOrDefaultAsync(j => j.Id == id)
                  ?? throw new ProviderException(ResponseStatus.NotFound, "There is no job with that id.");

        var estimator = new Estimator(await LearnedAsync(db));
        var units = Units.Read(job.Units);
        var (estimate, estimated) = estimator.Job(job, units);

        return View(job, units, estimate, estimated);
    }

    // ── what the workflows do, behind the key ────────────────────────────────────────────────

    public async ValueTask<Registered> RegisterAsync(Registration r)
    {
        if (r == null || r.Pr <= 0 || r.Pr > 10_000_000 || !Commands.Contains(r.Command))
        {
            throw Bad("A registration needs a pull request and a command (" + string.Join(", ", Commands) + ").");
        }

        if (!Login.IsMatch(r.Requester ?? "") || !Frameworks(r.Framework) || !Profiles(r.Profile) ||
            !(string.IsNullOrEmpty(r.Compare) || Name.IsMatch(r.Compare)) || !Word.IsMatch(r.Association ?? ""))
        {
            throw Bad("The requester, entries, tests or comparison are not names this queue takes.");
        }

        var job = new Job
        {
            Id = NewId(),
            State = "pending",
            Pr = r.Pr,
            PrTitle = Clip(r.PrTitle, 300),
            PrAuthor = Login.IsMatch(r.PrAuthor ?? "") ? r.PrAuthor : "",
            Requester = r.Requester,
            Association = (r.Association ?? "").ToUpperInvariant(),
            Command = r.Command,
            Framework = r.Framework,
            Profile = r.Profile ?? "",
            Save = r.Save,
            Compare = r.Compare ?? "",
            SpecOnly = r.SpecOnly,
            ResilienceOnly = r.ResilienceOnly,
            CommentUrl = GitHubUrl(r.CommentUrl),
            RequestUrl = GitHubUrl(r.RequestUrl),
            RequestedAt = DateTime.UtcNow
        };

        await WriteAsync(async db =>
        {
            db.Jobs.Add(job);
            await db.SaveChangesAsync();
        });

        return new Registered(job.Id);
    }

    public async ValueTask<Placed> ApproveAsync(string id, Approval a)
    {
        if (a == null || !Hex40.IsMatch(a.Sha ?? "") || !Hex64.IsMatch(a.Signature ?? "") || a.Units == null || a.Units.Count > 1000 ||
            a.Units.Any(u => u == null || !Name.IsMatch(u.Framework ?? "") || !Word.IsMatch(u.Type ?? "") ||
                             u.Profiles == null || u.Profiles.Count > 64 || u.Profiles.Any(p => !Name.IsMatch(p ?? ""))))
        {
            throw Bad("An approval needs the commit, the entries with their tests, and the signature.");
        }

        var replaced = 0;

        await WriteAsync(async db =>
        {
            var job = await Find(db, id);

            if (job.State != "pending")
            {
                throw new ProviderException(ResponseStatus.Conflict, $"The job is {job.State}, not pending.");
            }

            var now = DateTime.UtcNow;

            job.Sha = a.Sha;
            job.Units = Units.Write(a.Units);
            job.Signature = a.Signature;
            job.ApprovedAt = now;
            job.State = "queued";

            // the same run asked for again: the newest approval measures the newest commit
            var older = await db.Jobs.Where(j => j.State == "queued" && j.Id != job.Id && j.Pr == job.Pr && j.Command == job.Command &&
                                                 j.Framework == job.Framework && j.Profile == job.Profile && j.Save == job.Save &&
                                                 j.Compare == job.Compare && j.SpecOnly == job.SpecOnly && j.ResilienceOnly == job.ResilienceOnly)
                                     .ToListAsync();

            foreach (var o in older)
            {
                o.State = "superseded";
                o.FinishedAt = now;
                o.Note = $"Replaced by {job.Id}, approved later for the same run.";
            }

            replaced = older.Count;

            await db.SaveChangesAsync();
        });

        var snapshot = await SnapshotAsync();
        var placed = snapshot.Queue.FirstOrDefault(j => j.Id == id);

        return new Placed(id, placed?.Position, placed?.EtaStart, placed?.EstimateSeconds ?? 0, replaced, snapshot.Runner.Paused);
    }

    public ValueTask RejectAsync(string id, Reason reason) => End(id, ["pending", "queued"], "rejected", reason?.Note ?? "Not approved.");

    /// <summary>A maintainer takes a job out before it runs. One on the bench host is cancelled on GitHub instead.</summary>
    public ValueTask CancelAsync(string id, Reason reason) => End(id, ["pending", "queued"], "cancelled", reason?.Note ?? "Cancelled by a maintainer.");

    public ValueTask BumpAsync(string id) => WriteAsync(async db =>
    {
        var job = await Find(db, id);

        if (job.State != "queued")
        {
            throw new ProviderException(ResponseStatus.Conflict, $"Only a queued job can be bumped; this one is {job.State}.");
        }

        job.BumpedAt = DateTime.UtcNow;

        await db.SaveChangesAsync();
    });

    public async ValueTask<Claim> ClaimAsync()
    {
        Claim claim = null;

        await WriteAsync(async db =>
        {
            if (await PausedAsync(db))
            {
                claim = new Claim(null, "paused");
                return;
            }

            if (await db.Jobs.AnyAsync(j => j.State == "dispatched" || j.State == "running"))
            {
                claim = new Claim(null, "busy");
                return;
            }

            var now = DateTime.UtcNow;
            var plan = Planner.Make(await RelevantAsync(db, now), new Estimator(await LearnedAsync(db)), now);

            if (plan.Queue.Count == 0)
            {
                claim = new Claim(null, "empty");
                return;
            }

            var job = await Find(db, plan.Queue[0].Job.Id);

            job.State = "dispatched";
            job.DispatchedAt = now;

            await db.SaveChangesAsync();

            claim = new Claim(new JobSpec(job.Id, job.Pr, job.Sha, job.Framework, job.Profile, job.Save, job.Compare,
                                          job.SpecOnly, job.ResilienceOnly, job.Signature), "claimed");
        });

        return claim;
    }

    public ValueTask DispatchedAsync(string id, Dispatch d) => WriteAsync(async db =>
    {
        var job = await Find(db, id);

        if (job.State is not ("dispatched" or "running"))
        {
            throw new ProviderException(ResponseStatus.Conflict, $"The job is {job.State}, not dispatched.");
        }

        job.RunId = d?.RunId;
        job.RunUrl = GitHubUrl(d?.RunUrl);

        await db.SaveChangesAsync();
    });

    /// <summary>Back in line - the dispatch failed, or the run never got to the bench host.</summary>
    public ValueTask RequeueAsync(string id, Reason reason) => WriteAsync(async db =>
    {
        var job = await Find(db, id);

        if (job.State is not ("dispatched" or "running"))
        {
            throw new ProviderException(ResponseStatus.Conflict, $"The job is {job.State}, not dispatched.");
        }

        job.State = "queued";
        job.DispatchedAt = null;
        job.StartedAt = null;
        job.RunId = null;
        job.RunUrl = "";
        job.Note = Clip(reason?.Note, 300);

        await db.SaveChangesAsync();
    });

    public ValueTask StartAsync(string id, Start s) => WriteAsync(async db =>
    {
        var job = await Find(db, id);

        if (job.State == "running")
        {
            return;
        }

        if (job.State != "dispatched")
        {
            throw new ProviderException(ResponseStatus.Conflict, $"The job is {job.State}, not dispatched.");
        }

        job.State = "running";
        job.StartedAt = Past(s?.StartedAt) ?? DateTime.UtcNow;

        await db.SaveChangesAsync();
    });

    public ValueTask FinishAsync(string id, Finish f) => WriteAsync(async db =>
    {
        var job = await Find(db, id);

        if (job.State is not ("dispatched" or "running"))
        {
            throw new ProviderException(ResponseStatus.Conflict, $"The job is {job.State}, not on the bench host.");
        }

        var now = DateTime.UtcNow;

        job.Conclusion = Clip(f?.Conclusion, 32);
        job.State = job.Conclusion switch
        {
            "success" => "done",
            "cancelled" => "cancelled",
            "rejected" => "rejected",
            _ => "failed"
        };
        job.StartedAt = Past(f?.StartedAt) ?? job.StartedAt;
        job.FinishedAt = Past(f?.FinishedAt) ?? now;
        job.Note = Clip(f?.Note, 300);

        if (job.StartedAt > job.FinishedAt)
        {
            job.StartedAt = job.FinishedAt;
        }

        await LearnAsync(db, f?.Timings);
        await db.SaveChangesAsync();
    });

    /// <summary>Timings without a job: what the repository's logs held before the queue existed.</summary>
    public async ValueTask<Learned> TimingsAsync(TimingBatch batch)
    {
        var learned = 0;

        await WriteAsync(async db =>
        {
            learned = await LearnAsync(db, batch?.Timings);
            await db.SaveChangesAsync();
        });

        return new Learned(learned, await CountTimingsAsync());
    }

    public ValueTask SetRunnerAsync(RunnerState state) => WriteAsync(async db =>
    {
        await SetAsync(db, "paused", state?.Paused == true ? "true" : "false");
        await SetAsync(db, "last_seen", DateTime.UtcNow.ToString("O"));
        await db.SaveChangesAsync();
    });

    public async ValueTask<Current> CurrentAsync()
    {
        await using var db = new QueueContext(await Database.GetConnectionAsync());

        var active = await db.Jobs.AsNoTracking().Where(j => j.State == "dispatched" || j.State == "running").ToListAsync();

        return new Current(await PausedAsync(db),
                           active.OrderBy(j => j.DispatchedAt)
                                 .Select(j => new ActiveJob(j.Id, j.State, j.RunId, j.RunUrl, j.DispatchedAt, j.StartedAt))
                                 .ToList());
    }

    // ── the snapshot ────────────────────────────────────────────────────────────────────

    private static async Task<Snapshot> ComputeAsync(QueueContext db, DateTime now)
    {
        var jobs = await RelevantAsync(db, now);
        var estimator = new Estimator(await LearnedAsync(db));
        var plan = Planner.Make(jobs, estimator, now);

        var paused = await PausedAsync(db);
        var lastSeen = await GetAsync(db, "last_seen");

        var active = plan.Running.Select(a => View(a.Job, a.Units, a.Estimate, a.Estimated) with { EtaEnd = a.EtaEnd }).ToList();

        var queue = plan.Queue.Select(p => View(p.Job, p.Units, p.Estimate, p.Estimated) with
        {
            Position = p.Position,
            EtaStart = p.EtaStart,
            EtaEnd = p.EtaEnd,
            CreditHours = Math.Round(p.Credit, 2),
            UsageHours = Math.Round(p.Used, 2),
            AheadHours = Math.Round(p.Ahead, 2),
            PenaltyHours = Math.Round(p.Penalty, 2)
        }).ToList();

        var pending = jobs.Where(j => j.State == "pending")
                          .OrderBy(j => j.RequestedAt)
                          .Select(j => Estimated(j, estimator))
                          .ToList();

        var recent = jobs.Where(j => !Open.Contains(j.State) && j.FinishedAt != null)
                         .OrderByDescending(j => j.FinishedAt)
                         .Take(40)
                         .Select(j => Estimated(j, estimator))
                         .ToList();

        var usage = plan.Usage.Where(u => u.Value.Hours > 0)
                        .OrderByDescending(u => u.Value.Decayed)
                        .Take(12)
                        .Select(u => new UsageView(u.Key, Math.Round(u.Value.Hours, 2), Math.Round(u.Value.Decayed, 2), u.Value.Runs))
                        .ToList();

        var state = paused ? "paused"
                  : plan.Running.Any(a => a.Job.State == "running") ? "running"
                  : plan.Running.Count > 0 ? "starting"
                  : "idle";

        var day = now.AddDays(-1);

        var busy = jobs.Where(j => j.StartedAt != null && (j.FinishedAt ?? now) > day)
                       .Sum(j => ((j.FinishedAt ?? now) - (j.StartedAt.Value < day ? day : j.StartedAt.Value)).TotalSeconds);

        var totals = new Totals(queue.Count, Math.Round(plan.Queue.Sum(p => p.Estimate)), pending.Count,
                                jobs.Count(j => j.FinishedAt > day && j.StartedAt != null && !Open.Contains(j.State)),
                                Math.Round(Math.Max(0, busy)));

        return new Snapshot(now, new RunnerView(state, paused, lastSeen == null ? null : Parse(lastSeen)),
                            active, queue, pending, recent, usage, Planner.Rules, totals);
    }

    private static JobView Estimated(Job job, Estimator estimator)
    {
        var units = Units.Read(job.Units);
        var (estimate, estimated) = estimator.Job(job, units);

        return View(job, units, estimate, estimated);
    }

    private static JobView View(Job j, List<Unit> units, double estimate, bool estimated)
    {
        var entries = units.Count > 0
                    ? units.Select(u => new EntryView(u.Framework, u.Type)).ToList()
                    : j.Framework == "all" ? [] : j.Framework.Split(',', StringSplitOptions.RemoveEmptyEntries).Select(n => new EntryView(n, "")).ToList();

        var tests = units.Count > 0 ? units.Sum(u => u.Profiles.Count) : 0;

        return new JobView(j.Id, j.State, j.Pr, j.PrTitle, j.PrAuthor, j.Requester, Planner.Maintainer(j), j.Command, j.Framework,
                           j.Profile, j.Save, j.Compare, j.SpecOnly, j.ResilienceOnly, entries, tests,
                           j.Sha.Length >= 7 ? j.Sha[..7] : "", j.RequestedAt, j.ApprovedAt, j.DispatchedAt, j.StartedAt, j.FinishedAt,
                           j.Conclusion, j.RunUrl, j.CommentUrl, j.RequestUrl, Math.Round(estimate), estimated,
                           null, null, null, 0, 0, 0, 0, j.BumpedAt != null, j.Note);
    }

    // ── helpers ─────────────────────────────────────────────────────────────────────────

    private async ValueTask WriteAsync(Func<QueueContext, Task> work)
    {
        await _write.WaitAsync();

        try
        {
            await using var db = new QueueContext(await Database.GetConnectionAsync());

            await work(db);
        }
        finally
        {
            _write.Release();
        }

        Interlocked.Increment(ref _version);
        _hub.Tell();
    }

    private ValueTask End(string id, string[] from, string state, string note) => WriteAsync(async db =>
    {
        var job = await Find(db, id);

        if (!from.Contains(job.State))
        {
            throw new ProviderException(ResponseStatus.Conflict, $"The job is {job.State}.");
        }

        job.State = state;
        job.FinishedAt = DateTime.UtcNow;
        job.Note = Clip(note, 300);

        await db.SaveChangesAsync();
    });

    /// <summary>Open jobs, and those that ended inside the usage window.</summary>
    private static async Task<List<Job>> RelevantAsync(QueueContext db, DateTime now)
    {
        var since = now.AddDays(-Planner.WindowDays);

        return await db.Jobs.AsNoTracking()
                       .Where(j => j.State == "pending" || j.State == "queued" || j.State == "dispatched" || j.State == "running" || j.FinishedAt >= since)
                       .ToListAsync();
    }

    private static async Task<Dictionary<string, double>> LearnedAsync(QueueContext db)
        => await db.Timings.AsNoTracking().ToDictionaryAsync(t => t.Key, t => t.Seconds);

    private static async Task<int> CountTimingsAsync()
    {
        await using var db = new QueueContext(await Database.GetConnectionAsync());

        return await db.Timings.CountAsync();
    }

    /// <summary>
    /// Blends each sample into what is known: quickly for one entry (its last runs matter most),
    /// slowly across all of them. Returns how many samples were taken.
    /// </summary>
    private static async Task<int> LearnAsync(QueueContext db, List<TimingSample> samples)
    {
        if (samples == null)
        {
            return 0;
        }

        var taken = 0;

        foreach (var s in samples.Take(20_000))
        {
            var key = s?.Kind switch
            {
                "profile" when Name.IsMatch(s.Profile ?? "") => s.Profile,
                "build" => "@build",
                "spec" => "@spec",
                "resilience" => "@resilience",
                "job" => "@job",
                _ => null
            };

            if (key == null || !(s.Seconds > 0 && s.Seconds <= 2 * 86400))
            {
                continue;
            }

            if (key != "@job" && Name.IsMatch(s.Framework ?? ""))
            {
                await BlendAsync(db, s.Framework + "|" + key, s.Seconds, 0.5);
            }

            await BlendAsync(db, "*|" + key, s.Seconds, 0.2);

            taken++;
        }

        return taken;
    }

    private static async Task BlendAsync(QueueContext db, string key, double seconds, double weight)
    {
        // FindAsync sees rows added earlier in this batch too
        var timing = await db.Timings.FindAsync(key);

        if (timing == null)
        {
            db.Timings.Add(new Timing { Key = key, Seconds = seconds, Samples = 1, UpdatedAt = DateTime.UtcNow });
            return;
        }

        timing.Seconds += weight * (seconds - timing.Seconds);
        timing.Samples++;
        timing.UpdatedAt = DateTime.UtcNow;
    }

    private static async Task<bool> PausedAsync(QueueContext db) => await GetAsync(db, "paused") == "true";

    private static async Task<string> GetAsync(QueueContext db, string name)
        => (await db.Settings.AsNoTracking().FirstOrDefaultAsync(s => s.Name == name))?.Value;

    private static async Task SetAsync(QueueContext db, string name, string value)
    {
        var setting = await db.Settings.FindAsync(name);

        if (setting == null)
        {
            db.Settings.Add(new Setting { Name = name, Value = value });
        }
        else
        {
            setting.Value = value;
        }
    }

    private static async Task<Job> Find(QueueContext db, string id)
        => await db.Jobs.FindAsync(id ?? "") ?? throw new ProviderException(ResponseStatus.NotFound, "There is no job with that id.");

    private static bool Frameworks(string value)
        => value == "all" || (!string.IsNullOrEmpty(value) && value.Length <= 8000 && value.Split(',').All(Name.IsMatch));

    private static bool Profiles(string value)
        => string.IsNullOrEmpty(value) || (value.Length <= 2000 && value.Split(',').All(Name.IsMatch));

    private static string GitHubUrl(string url)
        => url != null && url.Length <= 300 && url.StartsWith("https://github.com/", StringComparison.Ordinal) && !url.Any(char.IsWhiteSpace) ? url : "";

    private static string Clip(string text, int length)
    {
        text = (text ?? "").Trim();

        return text.Length <= length ? text : text[..length];
    }

    /// <summary>A time from a workflow, as long as it is not in the future (clocks differ a little).</summary>
    private static DateTime? Past(DateTime? value)
    {
        if (value == null)
        {
            return null;
        }

        var utc = value.Value.ToUniversalTime();
        var now = DateTime.UtcNow;

        return utc > now ? now : utc;
    }

    private static DateTime? Parse(string value)
        => DateTime.TryParse(value, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind, out var at) ? at.ToUniversalTime() : null;

    private static ProviderException Bad(string message) => new(ResponseStatus.BadRequest, message);

    /// <summary>Six letters and digits that cannot be mistaken for each other.</summary>
    private static string NewId()
    {
        const string alphabet = "23456789abcdefghjkmnpqrstuvwxyz";

        return string.Create(6, alphabet, (span, letters) =>
        {
            for (var i = 0; i < span.Length; i++)
            {
                span[i] = letters[RandomNumberGenerator.GetInt32(letters.Length)];
            }
        });
    }
}
