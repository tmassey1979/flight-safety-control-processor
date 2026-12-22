using Fscp.ChipEmulator;

namespace Fscp.ControlStation.Services;

/// <summary>
/// Runs the cycle-accurate FSCP chip emulator (src/Fscp.ChipEmulator) in real time for the CHIP tab.
/// 1 emulated clock = 100 µs, 2,500 clocks per 250 ms tick. Non-actuating: the emulated boundary
/// only records decisions (FSCP-S-005, FSCP-S-006).
/// </summary>
public sealed class ChipEmulatorService : IDisposable
{
    private readonly object _gate = new();
    private readonly ChipBenchSession _session = new();
    private readonly System.Threading.Timer _timer;
    private bool _running = true;
    private BenchFrame _frame;
    public event Action<BenchFrame>? FrameChanged;

    public ChipEmulatorService()
    {
        _frame = _session.Step();
        _timer = new System.Threading.Timer(OnTimer, null, 250, 250);
    }

    public BenchFrame Current { get { lock (_gate) return _frame; } }
    public bool IsRunning { get { lock (_gate) return _running; } }

    public void Pause() { lock (_gate) _running = false; FrameChanged?.Invoke(Current); }
    public void Resume() { lock (_gate) _running = true; FrameChanged?.Invoke(Current); }
    public void SingleStep() => Mutate(() => { });
    public void ToggleFault(BenchFault fault) => Mutate(() => _session.ToggleFault(fault));
    public void UnknownSourceBurst() => Mutate(_session.InjectUnknownSourceBurst);
    public void PowerCycle() => Mutate(_session.PowerCycle);
    public void SetIntent(BenchIntent intent) => Mutate(() => _session.Intent = intent);

    private void Mutate(Action action)
    {
        BenchFrame frame;
        lock (_gate) { action(); frame = _frame = _session.Step(); }
        FrameChanged?.Invoke(frame);
    }

    private void OnTimer(object? state)
    {
        BenchFrame frame;
        lock (_gate)
        {
            if (!_running) return;
            frame = _frame = _session.Step();
        }
        FrameChanged?.Invoke(frame);
    }

    public void Dispose() => _timer.Dispose();
}
