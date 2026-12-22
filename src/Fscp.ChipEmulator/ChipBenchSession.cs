namespace Fscp.ChipEmulator;

/// <summary>Bench faults the operator can inject into an emulated chip session.</summary>
[Flags]
public enum BenchFault
{
    None = 0,
    /// <summary>Stop streaming IMU (source 0) samples: the source goes stale (FSCP-F-004).</summary>
    DropImu = 1,
    /// <summary>Stream GNSS (source 1) samples with a failed integrity check: they are rejected (FSCP-S-001).</summary>
    CorruptGnss = 2,
    /// <summary>Set FAULT_INJECT[0] (hold queue drain): queues fill and overflow latches (FSCP-RT, FSCP-F-004).</summary>
    HoldDrain = 4,
    /// <summary>Stop the supervisor heartbeat: the supervisor latches a late-heartbeat fault (FSCP-F-005, FSCP-S-002).</summary>
    StopHeartbeat = 8,
}

/// <summary>The operator intent the bench submits each tick (the policy layer's verdict, not a control law).</summary>
public enum BenchIntent { Permitted, Constrained, NotPermitted }

/// <summary>One decision popped from the mock output boundary's record queue.</summary>
public readonly record struct BenchRecord(ulong Cycle, ushort RequestId, DecisionKind Kind, byte Reason, uint StateSequence);

/// <summary>Immutable view of a bench session after one tick.</summary>
public sealed record BenchFrame(
    long Tick, ulong Cycle, double NsPerCycle, BenchFault Faults, BenchIntent Intent, ChipStatus Status,
    IReadOnlyList<BenchRecord> Records, IReadOnlyList<(byte Address, string Name, uint Value)> Registers,
    IReadOnlyList<string> Events);

/// <summary>
/// A host-side bench that drives the cycle-accurate <see cref="FscpChip"/> the way R5F software would:
/// each tick it streams one sample per source, kicks the heartbeat, takes a snapshot, submits an
/// operator intent through the governor, and drains the boundary's record queue over AXI4-Lite.
///
/// The chip runs time-scaled (default 100 µs per clock instead of 10 ns) so a phone can keep up in
/// real time. Only the time base changes: cycle-for-cycle behavior is the one checked against the
/// RTL by hw/run_sims.sh. Non-actuating: nothing here drives an output (FSCP-S-005, FSCP-S-006).
/// </summary>
public sealed class ChipBenchSession
{
    public const int Sources = 4;
    public static readonly string[] SourceNames = ["IMU", "GNSS", "AIR DATA", "RANGE"];
    private const int RecordHistory = 24, EventHistory = 40, MaxPopsPerTick = 8;

    private readonly int _cyclesPerTick;
    private readonly ulong _nsPerCycle;
    private readonly List<BenchRecord> _records = [];
    private readonly List<string> _events = [];
    private readonly uint[] _seq = new uint[Sources];
    private FscpChipBus _bus = null!;
    private ushort _requestId;
    private long _tick;
    private bool _unknownBurstPending;

    public BenchFault Faults { get; private set; }
    public BenchIntent Intent { get; set; } = BenchIntent.Permitted;
    public FscpChip Chip => _bus.Chip;

    /// <param name="nsPerCycle">Emulated time per clock (the RTL runs at 10 ns).</param>
    /// <param name="cyclesPerTick">Clock cycles advanced per <see cref="Step"/>.</param>
    public ChipBenchSession(ulong nsPerCycle = 100_000, int cyclesPerTick = 2_500)
    {
        _nsPerCycle = nsPerCycle;
        _cyclesPerTick = cyclesPerTick;
        PowerCycle();
    }

    /// <summary>Power-on reset and reconfiguration; clears latched faults (the only way, as on the chip).</summary>
    public void PowerCycle()
    {
        _bus = new FscpChipBus(new FscpChip(numSources: Sources, fifoDepth: 8, recordDepth: 16, nsPerCycle: _nsPerCycle));
        _bus.PowerOnReset();
        Array.Clear(_seq);
        _records.Clear();
        _requestId = 0;
        _tick = 0;
        Faults &= ~BenchFault.HoldDrain; // FAULT_INJECT resets to 0
        Configure();
        Log($"Power-on reset. Chip ID 0x{_bus.Read(Registers.Id):X8}, {_nsPerCycle:N0} ns per cycle.");
    }

    private void Configure()
    {
        uint tickNs = (uint)Math.Min(uint.MaxValue / 4, (ulong)_cyclesPerTick * _nsPerCycle);
        _bus.Write(Registers.MaxStateAgeNs, tickNs);          // snapshot must be newer than one tick
        _bus.Write(Registers.MaxDecisionAgeNs, tickNs);
        _bus.Write(Registers.MaxSkewNs, tickNs / 5);
        _bus.Write(Registers.HbMinCycles, 0);
        _bus.Write(Registers.HbMaxCycles, (uint)(_cyclesPerTick * 3 / 2)); // one missed tick = late
        _bus.Write(Registers.DeadlineCycles, 8);
        for (int k = 0; k < Sources; k++) _bus.Write((byte)(Registers.SrcMaxAgeBase + 4 * k), tickNs * 2);
        _bus.Write(Registers.FaultInject, 0);
        if (!Faults.HasFlag(BenchFault.StopHeartbeat)) _bus.Heartbeat();
    }

    public void SetFault(BenchFault fault, bool on)
    {
        var before = Faults;
        Faults = on ? Faults | fault : Faults & ~fault;
        if (before == Faults) return;
        if (fault == BenchFault.HoldDrain) _bus.Write(Registers.FaultInject, on ? 1u : 0u);
        Log($"{(on ? "Injected" : "Cleared")} {fault}.");
    }

    public void ToggleFault(BenchFault fault) => SetFault(fault, !Faults.HasFlag(fault));

    /// <summary>Push samples for an unconfigured source ID on the next tick (counted, never accepted).</summary>
    public void InjectUnknownSourceBurst() { _unknownBurstPending = true; Log("Queued unknown-source burst (source 7 x4)."); }

    /// <summary>Advance one tick of host activity plus idle clocks, then return a frame.</summary>
    public BenchFrame Step()
    {
        ulong start = Chip.Cycle;
        ulong now = _bus.ReadNowNs();

        for (byte s = 0; s < Sources; s++)
        {
            if (s == 0 && Faults.HasFlag(BenchFault.DropImu)) continue;
            bool integrity = !(s == 1 && Faults.HasFlag(BenchFault.CorruptGnss));
            _bus.StreamSample(new SensorSample(s, ++_seq[s], now, 1, true, integrity));
            _bus.Idle(1);
        }
        if (_unknownBurstPending)
        {
            for (int k = 0; k < 4; k++) { _bus.StreamSample(new SensorSample(7, (uint)k, now, 1, true, true)); _bus.Idle(1); }
            _unknownBurstPending = false;
        }
        _bus.Idle(4); // validator + drain latency

        if (!Faults.HasFlag(BenchFault.StopHeartbeat)) _bus.Heartbeat();
        _bus.TakeSnapshot();
        _bus.Idle(2);

        var (permitted, constrained, reason) = Intent switch
        {
            BenchIntent.Permitted => (true, false, (byte)(ReasonCodes.PolicyBase + 1)),
            BenchIntent.Constrained => (true, true, (byte)(ReasonCodes.PolicyBase + 2)),
            _ => (false, false, (byte)(ReasonCodes.PolicyBase + 3)),
        };
        _bus.SubmitIntent(++_requestId, permitted, constrained, reason);

        for (int k = 0; k < MaxPopsPerTick && (_bus.Read(Registers.Status) & (1u << 12)) == 0; k++)
        {
            uint rec = _bus.Read(Registers.Record);
            uint seq = _bus.Read(Registers.RecordStateSeq);
            _records.Insert(0, new BenchRecord(Chip.Cycle, (ushort)(rec & 0xFFFF), (DecisionKind)((rec >> 16) & 3), (byte)((rec >> 18) & 0xFF), seq));
            _bus.PopRecord();
        }
        if (_records.Count > RecordHistory) _records.RemoveRange(RecordHistory, _records.Count - RecordHistory);

        var status = _bus.ReadStatus();
        long used = (long)(Chip.Cycle - start);
        if (used < _cyclesPerTick) _bus.Idle((int)(_cyclesPerTick - used));
        _tick++;

        return new BenchFrame(_tick, Chip.Cycle, _nsPerCycle, Faults, Intent, status, _records.ToArray(), DumpRegisters(), _events.ToArray());
    }

    private IReadOnlyList<(byte, string, uint)> DumpRegisters()
    {
        var list = new List<(byte, string, uint)>();
        foreach (var f in typeof(Registers).GetFields())
        {
            if (f.FieldType != typeof(byte)) continue;
            byte addr = (byte)f.GetValue(null)!;
            if (addr == Registers.Ctrl) continue; // write-only pulse register
            if (addr == Registers.SrcMaxAgeBase || addr == Registers.SrcStatusBase || addr == Registers.SrcSeqBase)
                for (int k = 0; k < Sources; k++) list.Add(((byte)(addr + 4 * k), $"{f.Name.Replace("Base", "")}[{k}]", Chip.ReadRegister((byte)(addr + 4 * k))));
            else
                list.Add((addr, f.Name, Chip.ReadRegister(addr)));
        }
        list.Sort((a, b) => a.Item1.CompareTo(b.Item1));
        return list;
    }

    private void Log(string message)
    {
        _events.Insert(0, $"[{(_bus?.Chip.Cycle ?? 0):N0}] {message}");
        if (_events.Count > EventHistory) _events.RemoveAt(_events.Count - 1);
    }
}
