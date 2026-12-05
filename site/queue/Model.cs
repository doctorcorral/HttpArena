// What goes in and out: the bodies HttpArena's workflows send to api/ops/, and what anybody
// reads from api/ and events. JSON in camel case both ways.

/// <summary>A request as a PR comment made it, before anybody approved it.</summary>
public record Registration(int Pr, string PrTitle, string PrAuthor, string Requester, string Association,
                           string Command, string Framework, string Profile, bool Save, string Compare,
                           bool SpecOnly, bool ResilienceOnly, string CommentUrl, string RequestUrl);

public record Registered(string Id);

/// <summary>One entry a job runs: its type (flagship, emerging, ...) and the tests it will run.</summary>
/// <param name="Spec">whether it lists compliance suites, which a full run also runs</param>
/// <param name="Resilience">whether it opted into the resilience suite</param>
public record Unit(string Framework, string Type, List<string> Profiles, bool Spec, bool Resilience);

/// <summary>What the approval adds: the commit approved, the entries resolved, GitHub's signature.</summary>
public record Approval(string Sha, List<Unit> Units, string Signature);

/// <summary>Where an approved job landed in the queue.</summary>
public record Placed(string Id, int? Position, DateTime? EtaStart, double EstimateSeconds, int Replaced, bool Paused);

/// <summary>What benchmark-pr.yml is dispatched with, and the signature it is checked against.</summary>
public record JobSpec(string Id, int Pr, string Sha, string Framework, string Profile, bool Save, string Compare,
                      bool SpecOnly, bool ResilienceOnly, string Signature);

/// <summary>The next job to dispatch, or why there is none: busy, paused or empty.</summary>
public record Claim(JobSpec Job, string Reason);

public record Dispatch(long? RunId, string RunUrl);

public record Start(DateTime? StartedAt);

/// <param name="Conclusion">GitHub's: success, failure, cancelled, timed_out - or rejected</param>
public record Finish(string Conclusion, DateTime? StartedAt, DateTime? FinishedAt, List<TimingSample> Timings, string Note);

/// <param name="Kind">profile, build, spec, resilience or job</param>
public record TimingSample(string Framework, string Kind, string Profile, double Seconds);

public record TimingBatch(List<TimingSample> Timings);

public record Learned(int Samples, int Keys);

public record Reason(string Note);

public record RunnerState(bool Paused);

/// <summary>For the workflow: whether the queue holds, and the jobs it thinks are on the bench host.</summary>
public record Current(bool Paused, List<ActiveJob> Active);

public record ActiveJob(string Id, string State, long? RunId, string RunUrl, DateTime? DispatchedAt, DateTime? StartedAt);

// ── what anybody reads ──────────────────────────────────────────────────────────────────────

public record Snapshot(DateTime Now, RunnerView Runner, List<JobView> Active, List<JobView> Queue,
                       List<JobView> Pending, List<JobView> Recent, List<UsageView> Usage, Rules Rules, Totals Totals);

/// <param name="State">running, starting, idle or paused</param>
/// <param name="LastSeen">when the workflow last looked in</param>
public record RunnerView(string State, bool Paused, DateTime? LastSeen);

public record EntryView(string Name, string Type);

public record JobView(string Id, string State, int Pr, string PrTitle, string PrAuthor, string Requester, bool Maintainer,
                      string Command, string Framework, string Profile, bool Save, string Compare, bool SpecOnly,
                      bool ResilienceOnly, List<EntryView> Entries, int Tests, string Sha,
                      DateTime RequestedAt, DateTime? ApprovedAt, DateTime? DispatchedAt, DateTime? StartedAt,
                      DateTime? FinishedAt, string Conclusion, string RunUrl, string CommentUrl, string RequestUrl,
                      double EstimateSeconds, bool Estimated, int? Position, DateTime? EtaStart, DateTime? EtaEnd,
                      double CreditHours, double UsageHours, double AheadHours, double PenaltyHours, bool Bumped, string Note);

/// <summary>How much of the bench host somebody used lately, as the queue counts it.</summary>
public record UsageView(string Login, double Hours, double DecayedHours, int Runs);

public record Rules(double CreditHours, string[] CreditTypes, double HalfLifeHours, int WindowDays, double PenaltyPerHour,
                    string[] ExemptAssociations);

public record Totals(int Queued, double QueuedSeconds, int Pending, int FinishedDay, double BusySecondsDay);
