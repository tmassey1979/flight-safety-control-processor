using System.Text.Json;
using Fscp.ControlStation.Models;

namespace Fscp.ControlStation.Services;

/// <summary>Owns the deterministic local simulator and exposes immutable read-only frames to the screens.</summary>
public sealed class SimulationTelemetryService : IDisposable
{
    private readonly object _gate = new();
    private readonly FscpSimulationEngine _engine = new();
    private readonly IDeviceSensors _phone;
    private readonly string _exportFolder;
    private bool _usePhoneSensors;
    private readonly System.Threading.Timer _timer;
    private bool _running = true;
    private TelemetrySnapshot _snapshot;
    public event Action<TelemetrySnapshot>? SnapshotChanged;

    public SimulationTelemetryService(IDeviceSensors phone, string exportFolder)
    {
        _phone = phone; _exportFolder = exportFolder; _usePhoneSensors = phone.Available;
        _engine.AddEvent("FSCP DETERMINISTIC SIMULATION SESSION CREATED");
        _snapshot = BuildSnapshot(StepLocked());
        _timer = new System.Threading.Timer(OnTimer, null, 250, 250);
    }
    public TelemetrySnapshot Current { get { lock (_gate) return _snapshot; } }

    public void Pause() { lock (_gate) { _running = false; _engine.AddEvent("SIMULATION PAUSED"); PublishLocked(); } }
    public void Resume() { lock (_gate) { _engine.StopReplay(); _running = true; _engine.AddEvent("SIMULATION RESUMED"); PublishLocked(); } }
    public bool PhoneSensorsAvailable => _phone.Available;
    public bool UsingPhoneSensors { get { lock (_gate) return _usePhoneSensors; } }
    public void TogglePhoneSensors() => Mutate(() =>
    {
        _usePhoneSensors = !_usePhoneSensors && _phone.Available;
        _engine.AddEvent(_usePhoneSensors ? "DATA SOURCE: PHONE SENSORS" : "DATA SOURCE: DETERMINISTIC SIMULATION");
    });
    public void ToggleHoldMode() => Mutate(() =>
    {
        _phone.HoldUpright = !_phone.HoldUpright;
        _engine.AddEvent(_phone.HoldUpright ? "PHONE HOLD: UPRIGHT" : "PHONE HOLD: FLAT");
    });
    public void ToggleImuFault() => Mutate(_engine.ToggleImuFault);
    public void ToggleGpsFault() => Mutate(_engine.ToggleGpsFault);
    public void ToggleRangeFault() => Mutate(_engine.ToggleRangeFault);
    public void ToggleOverflowInjection() => Mutate(_engine.ToggleOverflowInjection);
    public void ToggleSupervisorFault() => Mutate(_engine.ToggleSupervisorFault);
    public void ToggleDeadlineFault() => Mutate(_engine.ToggleDeadlineFault);

    public void ResetScenario()
    {
        lock (_gate) { _engine.Reset(); _running = true; PublishLocked(); }
    }
    public void ReplayFrame(int index)
    {
        lock (_gate)
        {
            _running = false;
            var frame = _engine.Replay(index);
            if (frame is not null) { _snapshot = BuildSnapshot(frame); SnapshotChanged?.Invoke(_snapshot); }
        }
    }
    public void ReplayPrevious() => ReplayFrame(Math.Max(0, Current.ReplayIndex < 0 ? _engine.RecordedFrames - 2 : Current.ReplayIndex - 1));
    public void ReplayNext() => ReplayFrame(Math.Min(_engine.RecordedFrames - 1, Current.ReplayIndex < 0 ? _engine.RecordedFrames - 1 : Current.ReplayIndex + 1));

    public async Task<string> ExportRecordingAsync()
    {
        object payload;
        lock (_gate) payload = new { format = "fscp-sim-recording-v1", simulator = "deterministic-csharp-model-parity", frames = _engine.Recording.ToArray() };
        Directory.CreateDirectory(_exportFolder);
        var path = Path.Combine(_exportFolder, $"fscp-session-{DateTime.UtcNow:yyyyMMdd-HHmmss}.json");
        await File.WriteAllTextAsync(path, JsonSerializer.Serialize(payload, new JsonSerializerOptions { WriteIndented = true }));
        return path;
    }

    private void Mutate(Action action) { lock (_gate) { action(); PublishLocked(); } }
    private void OnTimer(object? state)
    {
        lock (_gate)
        {
            if (!_running) return;
            PublishLocked(StepLocked());
        }
    }
    private void PublishLocked() => PublishLocked(StepLocked());
    private FscpSimulationEngine.SimulationFrame StepLocked()
    {
        _engine.External = _usePhoneSensors ? ReadPhone() : null;
        return _engine.Step();
    }
    private FscpSimulationEngine.ExternalSample ReadPhone()
    {
        var r = _phone.Current;
        var now = DateTimeOffset.UtcNow;
        var imuFresh = r.OrientationAt is { } o && now - o < TimeSpan.FromMilliseconds(500);
        var gnssFresh = r.LocationAt is { } l && now - l < TimeSpan.FromSeconds(2);
        return new FscpSimulationEngine.ExternalSample(r.RollDegrees, r.PitchDegrees, r.HeadingDegrees,
            r.GpsAltitudeMeters ?? r.PressureAltitudeMeters, r.GroundSpeedMetersPerSecond, r.BatteryPercent,
            imuFresh, gnssFresh);
    }
    private void PublishLocked(FscpSimulationEngine.SimulationFrame frame)
    {
        _snapshot = BuildSnapshot(frame);
        SnapshotChanged?.Invoke(_snapshot);
    }
    private TelemetrySnapshot BuildSnapshot(FscpSimulationEngine.SimulationFrame f)
    {
        var sensors = f.Sensors.Select(s => new SensorChannelSnapshot(s.SourceId, s.Validity, s.Reason,
            s.Sequence, s.AgeMilliseconds, s.QueueDepth, s.QueueCapacity, s.HighWatermark,
            s.AcceptedCount, s.OverflowCount, s.OverflowLatched)).ToArray();
        var imuAge = sensors[0].AgeMilliseconds ?? double.PositiveInfinity;
        var gpsAge = sensors[1].AgeMilliseconds ?? double.PositiveInfinity;
        var rangeAge = sensors[2].AgeMilliseconds ?? double.PositiveInfinity;
        return new TelemetrySnapshot(f.Tick, DateTimeOffset.UnixEpoch.AddTicks(f.TimestampNs / 100),
            _running, sensors[0].Validity == "valid", sensors[1].Validity == "valid",
            sensors[2].Validity == "valid", f.Roll, f.Pitch, f.Heading, f.Altitude,
            f.Speed, f.Battery, imuAge, gpsAge, rangeAge, f.FeedbackRpm,
            0, 0, sensors.Sum(s => s.QueueDepth) / (double)sensors.Sum(s => s.QueueCapacity) * 100,
            f.DecisionKind.ToUpperInvariant(), f.Events.LastOrDefault() ?? "NO EVENTS",
            f.Events.TakeLast(12).Reverse().ToArray(), f.FabricValidity, f.DecisionReason,
            f.DecisionKind, sensors, f.SupervisorHealthy, f.DeadlineMet,
            f.OverflowInjectionEnabled, _engine.IsReplaying, _engine.ReplayIndex,
            _engine.RecordedFrames, _usePhoneSensors ? "phone-sensor-session" : "local-deterministic-session", f.Hash,
            _usePhoneSensors, _phone.Current.Status, _phone.HoldUpright);
    }
    public void Dispose() => _timer.Dispose();
}
