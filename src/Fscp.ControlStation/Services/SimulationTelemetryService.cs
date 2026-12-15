using Fscp.ControlStation.Models;
namespace Fscp.ControlStation.Services;
/// <summary>Local synthetic demonstration source. No hardware, network, ESC or actuator connection.</summary>
public sealed class SimulationTelemetryService
{
    private readonly object _gate = new();
    private readonly Queue<string> _events = new();
    private readonly System.Threading.Timer _timer;
    private long _tick;
    private bool _running = true, _imuFault, _gpsFault;
    private TelemetrySnapshot _snapshot;
    public event Action<TelemetrySnapshot>? SnapshotChanged;
    public SimulationTelemetryService()
    {
        _events.Enqueue("SIMULATION SESSION CREATED");
        _snapshot = CreateSnapshot();
        _timer = new System.Threading.Timer(OnTimer, null, 250, 250);
    }
    public TelemetrySnapshot Current { get { lock (_gate) return _snapshot; } }
    public void Pause() { lock (_gate) { _running = false; AddEvent("SIMULATION PAUSED"); PublishLocked(); } }
    public void Resume() { lock (_gate) { _running = true; AddEvent("SIMULATION RESUMED"); PublishLocked(); } }
    public void ToggleImuFault() { lock (_gate) { _imuFault = !_imuFault; AddEvent(_imuFault ? "INJECTED FAULT: IMU DATA STALE" : "FAULT CLEARED: IMU DATA RESTORED"); PublishLocked(); } }
    public void ToggleGpsFault() { lock (_gate) { _gpsFault = !_gpsFault; AddEvent(_gpsFault ? "INJECTED FAULT: GNSS UNAVAILABLE" : "FAULT CLEARED: GNSS RESTORED"); PublishLocked(); } }
    private void OnTimer(object? state)
    {
        lock (_gate) { if (!_running) return; _tick++; _snapshot = CreateSnapshot(); }
        SnapshotChanged?.Invoke(Current);
    }
    private TelemetrySnapshot CreateSnapshot()
    {
        var t = _tick / 4d; var healthy = !_imuFault && !_gpsFault;
        return new TelemetrySnapshot(_tick, DateTimeOffset.UtcNow, _running, !_imuFault, !_gpsFault, true,
            _imuFault ? 0 : Math.Sin(t * .42) * 4.5, _imuFault ? 0 : Math.Sin(t * .31) * 2.2,
            (184 + t * 1.7) % 360, 24.8 + Math.Sin(t * .18) * .35, 5.4 + Math.Sin(t * .22) * .25,
            Math.Max(0, 96 - t * .015), _imuFault ? 125 : 2.4 + Math.Abs(Math.Sin(t)) * .6,
            _gpsFault ? 2500 : 180 + Math.Abs(Math.Sin(t * .2)) * 20, 3.2 + Math.Sin(t * .16) * .08,
            new[] { 4210d + Math.Sin(t) * 35, 4180d + Math.Sin(t + 1) * 30, 4250d + Math.Sin(t + 2) * 32, 4200d + Math.Sin(t + 3) * 28 },
            18 + Math.Abs(Math.Sin(t * .4)) * 7, 31 + Math.Abs(Math.Sin(t * .3)) * 5, 12 + Math.Abs(Math.Sin(t * .25)) * 4,
            healthy ? "MOCK ACCEPT" : "MOCK DEGRADED", _events.Count == 0 ? "NO EVENTS" : _events.Last(), _events.Reverse().Take(12).ToArray());
    }
    private void AddEvent(string message) { _events.Enqueue($"{DateTimeOffset.UtcNow:HH:mm:ss}  {message}"); while (_events.Count > 40) _events.Dequeue(); }
    private void PublishLocked() { _snapshot = CreateSnapshot(); SnapshotChanged?.Invoke(_snapshot); }
}