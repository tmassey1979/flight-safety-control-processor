using System.Security.Cryptography;
using System.Text;

namespace Fscp.ControlStation.Services;

/// <summary>
/// Deterministic, non-actuating C# execution of the repository's Python architecture-model contracts.
/// Mirrors the bounded sensor-ingress, freshness/coherence and fail-closed governor semantics.
/// This is a software architecture model, not an aircraft dynamics or control-law implementation.
/// </summary>
internal sealed class FscpSimulationEngine
{
    private sealed class Channel
    {
        public required string Id { get; init; }
        public required int Capacity { get; init; }
        public required long MaxAgeNs { get; init; }
        public Queue<(long Sequence, long TimestampNs)> Queue { get; } = new();
        public long? LatestSequence { get; set; }
        public long? LatestTimestampNs { get; set; }
        public int HighWatermark { get; set; }
        public long Accepted { get; set; }
        public long Overflow { get; set; }
        public bool OverflowLatched { get; set; }
    }

    private readonly Channel[] _channels =
    [
        new() { Id = "imu-a", Capacity = 8, MaxAgeNs = 500_000_000 },
        new() { Id = "gnss-a", Capacity = 8, MaxAgeNs = 2_000_000_000 },
        new() { Id = "range-a", Capacity = 8, MaxAgeNs = 1_000_000_000 }
    ];
    private readonly List<string> _events = [];
    private readonly List<SimulationFrame> _recording = [];
    private long _tick;
    private bool _imuFault, _gpsFault, _rangeFault, _holdDrain, _supervisorFault, _deadlineFault, _environmentFault;
    private int _replayIndex = -1;

    internal sealed record SimulationFrame(
        long Tick, long TimestampNs, string FabricValidity, string DecisionKind,
        string DecisionReason, SensorFrame[] Sensors, bool SupervisorHealthy,
        bool DeadlineMet, bool OverflowInjectionEnabled, double Roll, double Pitch,
        double Heading, double Altitude, double Speed, double Battery,
        double[] FeedbackRpm, string[] Events, bool EnvironmentalSensorHealthy, EnvironmentalTrackFrame[] EnvironmentalTracks, string Hash);
    internal sealed record EnvironmentalTrackFrame(string TrackId, string Kind, string Status, string Reason, double RelativeX, double RelativeY, double RangeMeters, double Confidence, double? TimeToClosestApproachSeconds, double? ClosestApproachMeters);
    internal sealed record SensorFrame(
        string SourceId, string Validity, string Reason, long? Sequence,
        double? AgeMilliseconds, int QueueDepth, int QueueCapacity, int HighWatermark,
        long AcceptedCount, long OverflowCount, bool OverflowLatched);

    internal long Tick => _tick;
    internal int RecordedFrames => _recording.Count;
    internal bool IsReplaying => _replayIndex >= 0;
    internal int ReplayIndex => _replayIndex;
    internal IReadOnlyList<SimulationFrame> Recording => _recording;

    internal void ToggleImuFault() { _imuFault = !_imuFault; AddEvent(_imuFault ? "FAULT INJECTED: IMU SAMPLE SUPPRESSED" : "FAULT CLEARED: IMU RESTORED"); }
    internal void ToggleGpsFault() { _gpsFault = !_gpsFault; AddEvent(_gpsFault ? "FAULT INJECTED: GNSS SAMPLE SUPPRESSED" : "FAULT CLEARED: GNSS RESTORED"); }
    internal void ToggleRangeFault() { _rangeFault = !_rangeFault; AddEvent(_rangeFault ? "FAULT INJECTED: RANGE SAMPLE SUPPRESSED" : "FAULT CLEARED: RANGE RESTORED"); }
    internal void ToggleOverflowInjection() { _holdDrain = !_holdDrain; AddEvent(_holdDrain ? "FAULT INJECTED: INGRESS DRAIN HELD" : "FAULT CLEARED: INGRESS DRAIN RESUMED"); }
    internal void ToggleSupervisorFault() { _supervisorFault = !_supervisorFault; AddEvent(_supervisorFault ? "FAULT INJECTED: SUPERVISOR UNHEALTHY" : "FAULT CLEARED: SUPERVISOR HEALTHY"); }
    internal void ToggleDeadlineFault() { _deadlineFault = !_deadlineFault; AddEvent(_deadlineFault ? "FAULT INJECTED: DEADLINE MISS" : "FAULT CLEARED: DEADLINE RESTORED"); }
    internal void ToggleEnvironmentalSensorFault() { _environmentFault = !_environmentFault; AddEvent(_environmentFault ? "FAULT INJECTED: ENVIRONMENT FEED UNAVAILABLE" : "FAULT CLEARED: ENVIRONMENT FEED RESTORED"); }

    internal void Reset()
    {
        _tick = 0; _replayIndex = -1;
        _imuFault = _gpsFault = _rangeFault = _holdDrain = _supervisorFault = _deadlineFault = _environmentFault = false;
        foreach (var c in _channels)
        {
            c.Queue.Clear(); c.LatestSequence = null; c.LatestTimestampNs = null;
            c.HighWatermark = 0; c.Accepted = 0; c.Overflow = 0; c.OverflowLatched = false;
        }
        _recording.Clear(); _events.Clear(); AddEvent("DETERMINISTIC SESSION RESET");
    }

    internal SimulationFrame Step()
    {
        _replayIndex = -1;
        _tick++;
        var now = _tick * 250_000_000L;
        for (var i = 0; i < _channels.Length; i++)
        {
            var c = _channels[i];
            var failed = i == 0 ? _imuFault : i == 1 ? _gpsFault : _rangeFault;
            if (!failed)
            {
                if (c.Queue.Count >= c.Capacity) { c.Overflow++; c.OverflowLatched = true; }
                else
                {
                    c.Queue.Enqueue((_tick, now)); c.Accepted++;
                    c.HighWatermark = Math.Max(c.HighWatermark, c.Queue.Count);
                }
            }
            if (!_holdDrain && c.Queue.Count > 0)
            {
                var sample = c.Queue.Dequeue();
                c.LatestSequence = sample.Sequence;
                c.LatestTimestampNs = sample.TimestampNs;
            }
        }

        var sensorFrames = _channels.Select(c =>
        {
            var age = c.LatestTimestampNs is null ? (double?)null : (now - c.LatestTimestampNs.Value) / 1_000_000d;
            var validity = c.LatestTimestampNs is null ? "missing"
                : now - c.LatestTimestampNs.Value > c.MaxAgeNs ? "stale" : "valid";
            var reason = c.OverflowLatched ? "queue_overflow_latched"
                : validity == "missing" ? "no_accepted_sample"
                : validity == "stale" ? "sample_too_old" : "fresh";
            return new SensorFrame(c.Id, validity, reason, c.LatestSequence, age,
                c.Queue.Count, c.Capacity, c.HighWatermark, c.Accepted, c.Overflow, c.OverflowLatched);
        }).ToArray();

        var allValid = sensorFrames.All(x => x.Validity == "valid" && !x.OverflowLatched);
        var fabric = allValid ? "valid" : "degraded";
        var supervisorHealthy = !_supervisorFault;
        var deadlineMet = !_deadlineFault;
        // The assessment is deliberately injected as a neutral simulation fixture.
        // No flight envelope, vehicle dynamics or actuator values are calculated here.
        var (kind, reason) = !supervisorHealthy ? ("reject", "supervisor_unhealthy")
            : !deadlineMet ? ("degraded_response", "deadline_missed")
            : !allValid ? ("degraded_response", "state_degraded")
            : ("accept", "simulation_fixture_permitted");

        var t = _tick / 4d;
        var events = _events.ToArray();
        var environmentTracks = BuildEnvironmentalTracks(t);
        var frame = new SimulationFrame(_tick, now, fabric, kind, reason, sensorFrames,
            supervisorHealthy, deadlineMet, _holdDrain,
            Math.Sin(t * .42) * 4.5, Math.Sin(t * .31) * 2.2,
            (184 + t * 1.7) % 360, 24.8 + Math.Sin(t * .18) * .35,
            5.4 + Math.Sin(t * .22) * .25, Math.Max(0, 96 - t * .015),
            [4210 + Math.Sin(t) * 35, 4180 + Math.Sin(t + 1) * 30,
             4250 + Math.Sin(t + 2) * 32, 4200 + Math.Sin(t + 3) * 28],
            events, !_environmentFault, environmentTracks, "");
        frame = frame with { Hash = HashFrame(frame) };
        _recording.Add(frame);
        if (_recording.Count > 20_000) _recording.RemoveAt(0);
        return frame;
    }

    internal SimulationFrame? Replay(int index)
    {
        if (index < 0 || index >= _recording.Count) return null;
        _replayIndex = index;
        return _recording[index];
    }
    internal void StopReplay() => _replayIndex = -1;

    internal void AddEvent(string message)
    {
        _events.Add($"T+{_tick * 250}ms  {message}");
        if (_events.Count > 100) _events.RemoveAt(0);
    }


    private EnvironmentalTrackFrame[] BuildEnvironmentalTracks(double elapsedSeconds)
    {
        // Deterministic abstract examples for software and UI contract testing only.
        var source = new[]
        {
            (Id: "track-01", Kind: "aircraft", X: 58d - elapsedSeconds * 2.0, Y: 0d, Vx: -5d, Vy: 0d, Confidence: 0.96d),
            (Id: "track-02", Kind: "obstacle", X: 42d, Y: 24d, Vx: 0d, Vy: 0d, Confidence: 0.91d),
            (Id: "track-03", Kind: "unknown", X: 88d - elapsedSeconds * 1.2, Y: 17d, Vx: -3d, Vy: -0.2d, Confidence: 0.72d)
        };
        return source.Select(item =>
        {
            var range = Math.Sqrt(item.X * item.X + item.Y * item.Y);
            if (_environmentFault)
                return new EnvironmentalTrackFrame(item.Id, item.Kind, "unavailable",
                    "environment_feed_unavailable", item.X, item.Y, range,
                    item.Confidence, null, null);

            var speedSquared = item.Vx * item.Vx + item.Vy * item.Vy;
            var time = speedSquared == 0 ? 0 : Math.Clamp(
                -(item.X * item.Vx + item.Y * item.Vy) / speedSquared, 0, 12);
            var cpaX = item.X + item.Vx * time;
            var cpaY = item.Y + item.Vy * time;
            var cpa = Math.Sqrt(cpaX * cpaX + cpaY * cpaY);
            var uncertainty = (1 - item.Confidence) * 8;
            var adjusted = Math.Max(0, cpa - uncertainty);
            var status = adjusted <= 10 ? "hazard" : adjusted <= 20 ? "caution" : "clear";
            var reason = status switch
            {
                "hazard" => "predicted_separation_within_protected_radius",
                "caution" => "predicted_separation_near_protected_radius",
                _ => "predicted_separation_outside_caution_band"
            };
            return new EnvironmentalTrackFrame(item.Id, item.Kind, status, reason,
                item.X, item.Y, range, item.Confidence, time, adjusted);
        }).ToArray();
    }

    private static string HashFrame(SimulationFrame frame)
    {
        var canonical = $"{frame.Tick}|{frame.TimestampNs}|{frame.FabricValidity}|{frame.DecisionKind}|{frame.DecisionReason}|" +
            string.Join(";", frame.Sensors.Select(s => $"{s.SourceId}:{s.Validity}:{s.Sequence}:{s.QueueDepth}:{s.OverflowCount}")) + "|" + string.Join(";", frame.EnvironmentalTracks.Select(t => $"{t.TrackId}:{t.Status}:{t.RangeMeters:0.0}"));
        return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(canonical)))[..16];
    }
}
