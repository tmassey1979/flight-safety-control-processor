using Fscp.ChipEmulator;
using Fscp.ControlStation.Services;
using Microsoft.Maui.Controls.Shapes;

namespace Fscp.ControlStation.Views;

/// <summary>
/// CHIP tab: live view of the emulated FSCP fabric (fscp_core) with bench fault injection.
/// Requirements shown: FSCP-F-002/003 (decisions + reasons), FSCP-F-004 (per-source validity),
/// FSCP-F-005 (supervisor), FSCP-F-006 (boundary records), FSCP-S-001 (fail-closed).
/// </summary>
public sealed class ChipPage : ContentPage
{
    private readonly ChipEmulatorService _chip;
    private readonly VerticalStackLayout _stack = new() { Padding = new Thickness(16, 14), Spacing = 12 };
    private bool _showRegisters;

    public ChipPage(ChipEmulatorService chip)
    {
        _chip = chip; Title = "CHIP"; BackgroundColor = Color.FromArgb("#0B1220");
        Content = new ScrollView { Content = _stack };
    }

    protected override void OnAppearing() { base.OnAppearing(); _chip.FrameChanged += OnFrame; Render(_chip.Current); }
    protected override void OnDisappearing() { _chip.FrameChanged -= OnFrame; base.OnDisappearing(); }
    private void OnFrame(BenchFrame f) => MainThread.BeginInvokeOnMainThread(() => Render(f));

    private void Render(BenchFrame f)
    {
        var st = f.Status;
        _stack.Children.Clear();
        _stack.Children.Add(new Label { Text = "FSCP / CHIP EMULATOR", FontSize = 10, CharacterSpacing = 2.2, TextColor = Color.FromArgb("#4CC9A6"), FontAttributes = FontAttributes.Bold });
        _stack.Children.Add(new Label { Text = "fscp_core fabric", FontSize = 25, FontAttributes = FontAttributes.Bold });
        _stack.Children.Add(Muted($"Cycle-accurate model of hw/rtl/fscp_core.sv • cycle {f.Cycle:N0} • tick {f.Tick:N0} • {(_chip.IsRunning ? "RUNNING" : "PAUSED")}"));

        _stack.Children.Add(Card("Governor decision",
            Row($"{st.DecisionKind.ToString().ToUpperInvariant()}  #{st.DecisionRequestId}", st.DecisionKind is DecisionKind.Accept or DecisionKind.Constrain,
                $"reason {ReasonCodes.Describe(st.DecisionReason)} • state seq {st.DecisionStateSeq}"),
            Row($"Boundary: {st.LastBoundaryResult}", st.LastBoundaryResult == BoundaryStatus.Recorded,
                $"recorded {st.BoundaryRecorded} • rejected {st.BoundaryRejected} (record-only, no outputs)")));

        _stack.Children.Add(Card("Fabric and supervisor",
            Row($"Ingress {st.Ingress} / fabric {st.Fabric}", st.Ingress == FabricValidity.Valid,
                $"snapshot #{st.SnapshotSeq} • skew {st.SkewNs / 1000.0:0.0} µs{(st.SkewPresent ? "" : " (n/a)")} • overflow mask 0x{st.OverflowLatchedMask:X2}"),
            Row("Supervisor", st.SupervisorHealthy, SupervisorDetail(st)),
            Row("Deadline", st.DeadlineMet, $"misses {st.DeadlineMisses} • worst job {st.WorstJobCycles} cycles")));

        var sources = new List<View>();
        foreach (var s in st.Sources)
            sources.Add(Row($"{ChipBenchSession.SourceNames[s.Source]}  {s.Validity}", s.Validity == SourceValidity.Valid,
                $"{s.Reason} • seq {s.Sequence} • queue {s.QueueDepth} (hwm {s.HighWatermark}){(s.OverflowLatched ? " • OVERFLOW" : "")}"));
        sources.Add(Muted($"Last sample: {st.LastSampleStatus} • rejected {st.SamplesRejected} • unknown-source pushes {st.UnknownSourcePushes}"));
        _stack.Children.Add(Card("Sensor sources", [.. sources]));

        _stack.Children.Add(Card("Operator intent (policy verdict)",
            Choice("PERMITTED", f.Intent == BenchIntent.Permitted, () => _chip.SetIntent(BenchIntent.Permitted)),
            Choice("CONSTRAINED", f.Intent == BenchIntent.Constrained, () => _chip.SetIntent(BenchIntent.Constrained)),
            Choice("NOT PERMITTED", f.Intent == BenchIntent.NotPermitted, () => _chip.SetIntent(BenchIntent.NotPermitted))));

        _stack.Children.Add(Card("Fault injection",
            FaultButton(f, BenchFault.DropImu, "DROP IMU SAMPLES"),
            FaultButton(f, BenchFault.CorruptGnss, "CORRUPT GNSS INTEGRITY"),
            FaultButton(f, BenchFault.HoldDrain, "HOLD QUEUE DRAIN"),
            FaultButton(f, BenchFault.StopHeartbeat, "STOP HEARTBEAT"),
            Btn("UNKNOWN-SOURCE BURST", _chip.UnknownSourceBurst, "#57343A"),
            Btn(_chip.IsRunning ? "PAUSE CLOCK" : "RESUME CLOCK", () => { if (_chip.IsRunning) _chip.Pause(); else _chip.Resume(); }),
            Btn("SINGLE TICK (2,500 CYCLES)", _chip.SingleStep),
            Btn("POWER-CYCLE CHIP (CLEARS LATCHED FAULTS)", _chip.PowerCycle, "#254A3E")));

        var recs = new List<View>();
        foreach (var r in f.Records.Take(10))
            recs.Add(Muted($"cycle {r.Cycle:N0} • #{r.RequestId} {r.Kind} • {ReasonCodes.Describe(r.Reason)} • state {r.StateSequence}"));
        if (recs.Count == 0) recs.Add(Muted("No decisions recorded yet."));
        _stack.Children.Add(Card("Boundary record queue (popped over AXI)", [.. recs]));

        var regs = new List<View> { Btn(_showRegisters ? "HIDE REGISTERS" : "SHOW REGISTERS", () => { _showRegisters = !_showRegisters; Render(_chip.Current); }) };
        if (_showRegisters)
            foreach (var (addr, name, value) in f.Registers)
                regs.Add(new Label { Text = $"0x{addr:X2}  {name,-22} 0x{value:X8}", FontFamily = "monospace", FontSize = 11, TextColor = Color.FromArgb("#C9D6E3") });
        _stack.Children.Add(Card("AXI4-Lite register map", [.. regs]));

        var events = new List<View>();
        foreach (var e in f.Events.Take(8)) events.Add(Muted(e));
        _stack.Children.Add(Card("Bench log", [.. events]));

        _stack.Children.Add(Muted($"Time-scaled: {f.NsPerCycle / 1000:0} µs per clock (real chip 10 ns) so the phone keeps up. Cycle behavior matches the RTL trace check in hw/run_sims.sh. Emulator only: no aircraft, ESC, motor or physical output is connected."));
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

    private View FaultButton(BenchFrame f, BenchFault fault, string text)
    {
        bool on = f.Faults.HasFlag(fault);
        return Btn(on ? $"■ {text} (ON)" : text, () => _chip.ToggleFault(fault), on ? "#8A3B45" : "#57343A");
    }

    private static View Choice(string text, bool selected, Action action) => Btn(selected ? $"● {text}" : text, action, selected ? "#1F6B57" : "#1C3850");

    private static Button Btn(string text, Action action, string background = "#1C3850")
    { var b = new Button { Text = text, BackgroundColor = Color.FromArgb(background), HorizontalOptions = LayoutOptions.Fill }; b.Clicked += (_, _) => action(); return b; }

    private static Label Muted(string text) => new() { Text = text, FontSize = 11, TextColor = Color.FromArgb("#91A5BA") };

    private static Border Card(string title, params View[] content)
    {
        var layout = new VerticalStackLayout { Spacing = 10 };
        layout.Children.Add(new Label { Text = title.ToUpperInvariant(), FontSize = 11, CharacterSpacing = 1.5, FontAttributes = FontAttributes.Bold, TextColor = Color.FromArgb("#91A5BA") });
        foreach (var v in content) layout.Children.Add(v);
        return new Border { Padding = 14, Stroke = Color.FromArgb("#26384D"), StrokeThickness = 1, BackgroundColor = Color.FromArgb("#121E2E"), StrokeShape = new RoundRectangle { CornerRadius = 12 }, Content = layout };
    }

    private static Border Row(string name, bool healthy, string detail)
    {
        var row = new Grid { ColumnDefinitions = { new ColumnDefinition(GridLength.Star), new ColumnDefinition(GridLength.Auto) }, ColumnSpacing = 8 };
        var labels = new VerticalStackLayout { Spacing = 2 };
        labels.Children.Add(new Label { Text = name, FontSize = 14, FontAttributes = FontAttributes.Bold });
        labels.Children.Add(Muted(detail));
        row.Add(labels, 0, 0);
        row.Add(new Label { Text = healthy ? "● OK" : "● FAULT", FontSize = 10, FontAttributes = FontAttributes.Bold, TextColor = Color.FromArgb(healthy ? "#4CC9A6" : "#F07178"), VerticalOptions = LayoutOptions.Center }, 1, 0);
        return new Border { Padding = 10, Stroke = Color.FromArgb("#26384D"), BackgroundColor = Color.FromArgb("#0E1927"), StrokeShape = new RoundRectangle { CornerRadius = 8 }, Content = row };
    }
}
