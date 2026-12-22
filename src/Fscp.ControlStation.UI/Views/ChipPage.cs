using Avalonia.Controls;
using Avalonia.Media;
using Fscp.ChipEmulator;
using Fscp.ControlStation.Services;
using static Fscp.ControlStation.Views.Ui;

namespace Fscp.ControlStation.Views;

/// <summary>
/// CHIP tab: live view of the emulated FSCP fabric (fscp_core) with bench fault injection.
/// Requirements shown: FSCP-F-002/003 (decisions + reasons), FSCP-F-004 (per-source validity),
/// FSCP-F-005 (supervisor), FSCP-F-006 (boundary records), FSCP-S-001 (fail-closed).
/// </summary>
public sealed class ChipPage(ChipEmulatorService chip) : LivePage<BenchFrame>
{
    private static readonly FontFamily Monospace = new("Cascadia Mono, Roboto Mono, DejaVu Sans Mono, monospace");
    private bool _showRegisters;

    protected override BenchFrame Current => chip.Current;
    protected override void Subscribe(Action<BenchFrame> handler) => chip.FrameChanged += handler;
    protected override void Unsubscribe(Action<BenchFrame> handler) => chip.FrameChanged -= handler;

    protected override void Render(BenchFrame f)
    {
        var st = f.Status;
        Stack.Children.Add(Header("FSCP / CHIP EMULATOR", "fscp_core fabric", $"Cycle-accurate model of hw/rtl/fscp_core.sv • cycle {f.Cycle:N0} • tick {f.Tick:N0} • {(chip.IsRunning ? "RUNNING" : "PAUSED")}"));

        Stack.Children.Add(Card("Governor decision",
            Row($"{st.DecisionKind.ToString().ToUpperInvariant()}  #{st.DecisionRequestId}", st.DecisionKind is DecisionKind.Accept or DecisionKind.Constrain,
                $"reason {ReasonCodes.Describe(st.DecisionReason)} • state seq {st.DecisionStateSeq}"),
            Row($"Boundary: {st.LastBoundaryResult}", st.LastBoundaryResult == BoundaryStatus.Recorded,
                $"recorded {st.BoundaryRecorded} • rejected {st.BoundaryRejected} (record-only, no outputs)")));

        Stack.Children.Add(Card("Fabric and supervisor",
            Row($"Ingress {st.Ingress} / fabric {st.Fabric}", st.Ingress == FabricValidity.Valid,
                $"snapshot #{st.SnapshotSeq} • skew {st.SkewNs / 1000.0:0.0} µs{(st.SkewPresent ? "" : " (n/a)")} • overflow mask 0x{st.OverflowLatchedMask:X2}"),
            Row("Supervisor", st.SupervisorHealthy, SupervisorDetail(st)),
            Row("Deadline", st.DeadlineMet, $"misses {st.DeadlineMisses} • worst job {st.WorstJobCycles} cycles")));

        var sources = new List<Control>();
        foreach (var s in st.Sources)
            sources.Add(Row($"{ChipBenchSession.SourceNames[s.Source]}  {s.Validity}", s.Validity == SourceValidity.Valid,
                $"{s.Reason} • seq {s.Sequence} • queue {s.QueueDepth} (hwm {s.HighWatermark}){(s.OverflowLatched ? " • OVERFLOW" : "")}"));
        sources.Add(Muted($"Last sample: {st.LastSampleStatus} • rejected {st.SamplesRejected} • unknown-source pushes {st.UnknownSourcePushes}"));
        Stack.Children.Add(Card("Sensor sources", [.. sources]));

        Stack.Children.Add(Card("Operator intent (policy verdict)",
            Choice("PERMITTED", f.Intent == BenchIntent.Permitted, () => chip.SetIntent(BenchIntent.Permitted)),
            Choice("CONSTRAINED", f.Intent == BenchIntent.Constrained, () => chip.SetIntent(BenchIntent.Constrained)),
            Choice("NOT PERMITTED", f.Intent == BenchIntent.NotPermitted, () => chip.SetIntent(BenchIntent.NotPermitted))));

        Stack.Children.Add(Card("Fault injection",
            FaultButton(f, BenchFault.DropImu, "DROP IMU SAMPLES"),
            FaultButton(f, BenchFault.CorruptGnss, "CORRUPT GNSS INTEGRITY"),
            FaultButton(f, BenchFault.HoldDrain, "HOLD QUEUE DRAIN"),
            FaultButton(f, BenchFault.StopHeartbeat, "STOP HEARTBEAT"),
            Button("UNKNOWN-SOURCE BURST", chip.UnknownSourceBurst, Red),
            Button(chip.IsRunning ? "PAUSE CLOCK" : "RESUME CLOCK", () => { if (chip.IsRunning) chip.Pause(); else chip.Resume(); }),
            Button("SINGLE TICK (2,500 CYCLES)", chip.SingleStep),
            Button("POWER-CYCLE CHIP (CLEARS LATCHED FAULTS)", chip.PowerCycle, Green)));

        var recs = new List<Control>();
        foreach (var r in f.Records.Take(10))
            recs.Add(Muted($"cycle {r.Cycle:N0} • #{r.RequestId} {r.Kind} • {ReasonCodes.Describe(r.Reason)} • state {r.StateSequence}"));
        if (recs.Count == 0) recs.Add(Muted("No decisions recorded yet."));
        Stack.Children.Add(Card("Boundary record queue (popped over AXI)", [.. recs]));

        var regs = new List<Control> { Button(_showRegisters ? "HIDE REGISTERS" : "SHOW REGISTERS", () => { _showRegisters = !_showRegisters; Redraw(); }) };
        if (_showRegisters)
            foreach (var (addr, name, value) in f.Registers)
                regs.Add(new TextBlock { Text = $"0x{addr:X2}  {name,-22} 0x{value:X8}", FontFamily = Monospace, FontSize = 11, Foreground = Primary, TextWrapping = TextWrapping.NoWrap });
        Stack.Children.Add(Card("AXI4-Lite register map", [.. regs]));

        var events = new List<Control>();
        foreach (var e in f.Events.Take(8)) events.Add(Muted(e));
        Stack.Children.Add(Card("Bench log", [.. events]));

        Stack.Children.Add(Muted($"Time-scaled: {f.NsPerCycle / 1000:0} µs per clock (real chip 10 ns) so the device keeps up. Cycle behavior matches the RTL trace check in hw/run_sims.sh. Emulator only: no aircraft, ESC, motor or physical output is connected."));
    }

    private static string SupervisorDetail(ChipStatus st)
    {
        var flags = new List<string>();
        if ((st.FaultFlags & 1) != 0) flags.Add("heartbeat early");
        if ((st.FaultFlags & 2) != 0) flags.Add("heartbeat late");
        if ((st.FaultFlags & 4) != 0) flags.Add("job deadline");
        if ((st.FaultFlags & 8) != 0) flags.Add("job overlap");
        return flags.Count == 0 ? "no latched faults" : "latched: " + string.Join(", ", flags) + " (power-cycle to clear)";
    }

    private Button FaultButton(BenchFrame f, BenchFault fault, string text)
    {
        var on = f.Faults.HasFlag(fault);
        return Button(on ? $"■ {text} (ON)" : text, () => chip.ToggleFault(fault), on ? "#8A3B45" : Red);
    }

    private static Button Choice(string text, bool selected, Action action) => Button(selected ? $"● {text}" : text, action, selected ? Teal : Blue);
    private static Border Row(string name, bool healthy, string detail) => Status(name, healthy, detail, "● OK");
}
