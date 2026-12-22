using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Fscp.ControlStation.Models;
using Fscp.ControlStation.Services;
using Fscp.FlightLimits;
using static Fscp.ControlStation.Views.Ui;

namespace Fscp.ControlStation.Views;

/// <summary>A page fed by the simulator or the phone's sensors.</summary>
public abstract class TelemetryPage(SimulationTelemetryService telemetry) : LivePage<TelemetrySnapshot>
{
    protected readonly SimulationTelemetryService Telemetry = telemetry;
    protected override TelemetrySnapshot Current => Telemetry.Current;
    protected override void Subscribe(Action<TelemetrySnapshot> handler) => Telemetry.SnapshotChanged += handler;
    protected override void Unsubscribe(Action<TelemetrySnapshot> handler) => Telemetry.SnapshotChanged -= handler;
    protected void Reset(string eyebrow, string heading, string subtitle) => Stack.Children.Add(Header(eyebrow, heading, subtitle));
}

public sealed class AttitudeIndicator(double roll, double pitch) : Control
{
    private static readonly IBrush Sky = Brush.Parse("#28658A"), Ground = Brush.Parse("#765637");
    private static readonly IPen Horizon = new Pen(Brushes.White, 2), Frame = new Pen(Primary, 2);
    public override void Render(DrawingContext c)
    {
        double w = Bounds.Width, h = Bounds.Height, p = pitch * 2.2;
        // Large enough to fill the view at any roll angle.
        var far = w + h + Math.Abs(p);
        using (c.PushClip(new RoundedRect(new Rect(0, 0, w, h), 10)))
        using (c.PushTransform(Matrix.CreateRotation(-roll * Math.PI / 180) * Matrix.CreateTranslation(w / 2, h / 2)))
        {
            c.FillRectangle(Sky, new Rect(-far, p - 2 * far, 2 * far, 2 * far));
            c.FillRectangle(Ground, new Rect(-far, p, 2 * far, 2 * far));
            c.DrawLine(Horizon, new Point(-far, p), new Point(far, p));
            for (var mark = -2; mark <= 2; mark++)
                if (mark != 0) c.DrawLine(Horizon, new Point(-24, p + mark * 22), new Point(24, p + mark * 22));
        }
        c.DrawRectangle(null, Frame, new Rect(1, 1, w - 2, h - 2), 10, 10);
        c.DrawLine(Frame, new Point(w / 2 - 30, h / 2), new Point(w / 2 - 10, h / 2));
        c.DrawLine(Frame, new Point(w / 2 + 10, h / 2), new Point(w / 2 + 30, h / 2));
    }
}

public sealed class FlightDeckPage(SimulationTelemetryService t, AltitudeLimitStore limits) : TelemetryPage(t)
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("FSCP / CONTROL STATION", "Flight operations", s.UsingPhoneSensors
            ? "Live phone sensors (attitude, heading, altitude, speed, battery) • no aircraft connection"
            : "Deterministic local simulation • no aircraft connection");
        var limit = new List<Control> { Value(AltitudeLimit.Describe(limits.MaxFeet), 18), Muted(limits.StatusText) };
        if (limits.Waiver is not null)
            limit.Add(Button("SHOW WAIVER", () => MainView.Of(this)?.Open(new WaiverCardPage(limits)), Teal));
        Stack.Children.Add(Card("Maximum altitude", [.. limit]));
        var status = Row("*,Auto", Text("SIMULATION LINK", 11, Secondary), Text(s.IsRunning ? "● RUNNING" : "Ⅱ PAUSED", 11, s.IsRunning ? Accent : Warning));
        var source = new List<Control>
        {
            Status(s.UsingPhoneSensors ? "Phone sensors" : "Deterministic simulation", true,
                s.UsingPhoneSensors ? "Roll/pitch/heading from orientation sensor • altitude & speed from GPS (barometer fallback) • battery from phone" : "All values synthetic"),
            Muted(s.PhoneSensorStatus),
        };
        if (Telemetry.PhoneSensorsAvailable)
            source.AddRange([
                Muted(s.PhoneHeldUpright
                    ? "Hold: upright, screen facing you. Twist like a steering wheel to roll; tilt the top toward you to pitch up."
                    : "Hold: flat, screen up, top edge forward. Dip an edge to roll; lift the top edge to pitch up."),
                Button(s.PhoneHeldUpright ? "HOLD MODE: UPRIGHT (TAP FOR FLAT)" : "HOLD MODE: FLAT (TAP FOR UPRIGHT)", Telemetry.ToggleHoldMode),
                Button(s.UsingPhoneSensors ? "SWITCH TO SIMULATION" : "USE PHONE SENSORS", Telemetry.TogglePhoneSensors, Green)]);
        Stack.Children.Add(Card("Data source", source));
        Stack.Children.Add(Card("Session status", status, Muted($"TICK {s.Tick:N0} • {s.Timestamp:HH:mm:ss.fff} UTC • {s.SafetyDecision}")));
        Stack.Children.Add(Card("Attitude indicator", new AttitudeIndicator(s.RollDegrees, s.PitchDegrees) { Height = 190 }, Metrics(("ROLL", $"{s.RollDegrees:+0.0;-0.0;0.0}°"), ("PITCH", $"{s.PitchDegrees:+0.0;-0.0;0.0}°"), ("HEADING", $"{s.HeadingDegrees:000}°"), ("ALTITUDE", $"{s.AltitudeMeters:0.0} m"))));
        Stack.Children.Add(Card("Navigation state", Metrics(("GROUND SPEED", $"{s.GroundSpeedMetersPerSecond:0.0} m/s"), (s.UsingPhoneSensors ? "PHONE BATTERY" : "BATTERY MODEL", $"{s.BatteryPercent:0.0}%"))));
        Stack.Children.Add(Card("System integrity", Status("IMU acquisition", s.ImuHealthy, $"Sample age {s.ImuAgeMilliseconds:0.0} ms"), Status("GNSS source", s.GpsHealthy, $"Message age {s.GpsAgeMilliseconds:0} ms"), Status("Range sensor", s.LidarHealthy, $"Synthetic range {s.LidarRangeMeters:0.00} m")));
        Stack.Children.Add(Card("Safety governor — abstract decision only", Status($"Decision: {s.DecisionKind.ToUpperInvariant()}", s.DecisionKind == "accept", s.DecisionReason), Status("Sensor fabric", s.FabricValidity == "valid", s.FabricValidity), Status("Independent supervisor model", s.SupervisorHealthy, s.SupervisorHealthy ? "HEALTHY" : "FAULT"), Status("Deadline model", s.DeadlineMet, s.DeadlineMet ? "MET" : "MISSED"), Muted($"FRAME HASH {s.DeterministicFrameHash}")));
        Stack.Children.Add(Card("Simulation controls", Button(s.IsRunning ? "PAUSE SIMULATION" : "RESUME SIMULATION", () => { if (s.IsRunning) Telemetry.Pause(); else Telemetry.Resume(); }), Button("TOGGLE IMU FAULT", Telemetry.ToggleImuFault, Red), Button("TOGGLE GNSS FAULT", Telemetry.ToggleGpsFault, Red), Button("TOGGLE RANGE FAULT", Telemetry.ToggleRangeFault, Red), Button("INJECT QUEUE OVERFLOW", Telemetry.ToggleOverflowInjection, Red), Button("TOGGLE SUPERVISOR FAULT", Telemetry.ToggleSupervisorFault, Red), Button("INJECT DEADLINE MISS", Telemetry.ToggleDeadlineFault, Red), Button("RESET DETERMINISTIC SCENARIO", Telemetry.ResetScenario, Green)));
        Stack.Children.Add(Muted(s.UsingPhoneSensors
            ? "Attitude, navigation and battery values come from this phone's own sensors; range, propulsion and compute values are still synthetic. No radio, aircraft, ESC, motor, or physical output is connected."
            : "All values are generated locally. No radio, aircraft, ESC, motor, or physical output is connected."));
    }
}
public sealed class SensorsPage(SimulationTelemetryService t) : TelemetryPage(t)
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("DATA ACQUISITION", "Sensor monitor", "Synthetic source values, freshness and validity");
        Stack.Children.Add(Card("Inertial measurement unit", Status(s.UsingPhoneSensors ? "Phone orientation sensor" : "Gyroscope / accelerometer", s.ImuHealthy, s.ImuHealthy ? (s.UsingPhoneSensors ? "Fresh phone sample" : "Fresh synthetic sample") : (s.UsingPhoneSensors ? "No fresh phone sample (or injected fault)" : "Injected stale-data fault")), Metrics(("SAMPLE AGE", $"{s.ImuAgeMilliseconds:0.0} ms"), ("VALIDITY", s.ImuHealthy ? "VALID" : "STALE"))));
        Stack.Children.Add(Card("Navigation and environment", Status(s.UsingPhoneSensors ? "Phone GPS" : "GNSS receiver", s.GpsHealthy, s.GpsHealthy ? "Position source available" : (s.UsingPhoneSensors ? "No GPS fix yet (go outside, allow location) or injected fault" : "Injected unavailable source")), Status("LiDAR range", s.LidarHealthy, "Synthetic range stream"), Metrics(("GNSS AGE", $"{s.GpsAgeMilliseconds:0} ms"), ("RANGE", $"{s.LidarRangeMeters:0.00} m"))));
        Stack.Children.Add(Card("Per-source bounded ingress queues", s.Sensors.Select(sensor => Status(sensor.SourceId, sensor.Validity == "valid" && !sensor.OverflowLatched, $"validity={sensor.Validity} • {sensor.Reason}"))));
        foreach (var sensor in s.Sensors)
            Stack.Children.Add(Card(sensor.SourceId.ToUpperInvariant(), Metrics(("QUEUE", $"{sensor.QueueDepth}/{sensor.QueueCapacity}"), ("HIGH WATER", sensor.HighWatermark.ToString()), ("ACCEPTED", sensor.AcceptedCount.ToString()), ("OVERFLOW", sensor.OverflowCount.ToString()), ("SEQUENCE", sensor.Sequence?.ToString() ?? "—"), ("AGE", sensor.AgeMilliseconds is null ? "—" : $"{sensor.AgeMilliseconds:0.0} ms"))));
        Stack.Children.Add(Card("Sensor handling contract", Muted("The model enforces source identity, monotonic sequence, acquisition timestamps, freshness, bounded FIFO capacity and explicit overflow latching. These are software-model contracts, not hardware-driver or calibration evidence.")));
    }
}
public sealed class PropulsionPage(SimulationTelemetryService t) : TelemetryPage(t)
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("PROPULSION MONITORING", "Propulsion feedback", "Synthetic feedback-only values • no motor commands");
        Stack.Children.Add(Card("Reported unit speed", Muted("RPM values are generated telemetry examples. No motor mixer, ESC protocol, actuator output or physical connection is implemented."), Metrics(("UNIT 1", $"{s.PropulsionFeedbackRpm[0]:N0} RPM"), ("UNIT 2", $"{s.PropulsionFeedbackRpm[1]:N0} RPM"), ("UNIT 3", $"{s.PropulsionFeedbackRpm[2]:N0} RPM"), ("UNIT 4", $"{s.PropulsionFeedbackRpm[3]:N0} RPM"))));
        Stack.Children.Add(Card("Output authority boundary", Status("External output sink", true, "MOCK ONLY — records abstract decisions"), Value("NO LIVE ACTUATION", 17), Muted("Current project phase excludes motor allocation, ESC signaling and physical actuator I/O.")));
    }
}
public sealed class ComputePage(SimulationTelemetryService t) : TelemetryPage(t)
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("PROCESSOR HEALTH", "Compute diagnostics", "Illustrative utilization indicators • not K26 measurements");
        Stack.Children.Add(Card("Processing resources", Metrics(("CPU LOAD", $"{s.CpuLoadPercent:0.0}%"), ("FPGA UTILIZATION", $"{s.FpgaUtilizationPercent:0.0}%"), ("MEMORY QUEUE", $"{s.MemoryQueuePercent:0.0}%"), ("SIMULATION TICK", s.Tick.ToString("N0")))));
        Stack.Children.Add(Card("Architecture partitions", Status("Sensor ingress fabric", true, "Bounded source queues / timestamps"), Status("State-data services", true, "Abstract validity and confidence"), Status("Safety governor", s.ImuHealthy && s.GpsHealthy, s.SafetyDecision), Status("Mock output boundary", true, "No physical output path")));
        Stack.Children.Add(Card("Measurement note", Muted("Utilization values are placeholders, not synthesized resource counts, timing closure results, processor load measurements or K26 hardware telemetry.")));
    }
}
public sealed class MissionPage(SimulationTelemetryService t, AltitudeLimitStore limits) : TelemetryPage(t)
{
    private static readonly (string Name, string Description, double AltitudeMeters)[] Route =
    [
        ("LAUNCH AREA", "Reference point only", 0), ("CLIMB SEGMENT", "Preview waypoint", 25),
        ("TRANSIT SEGMENT", "Preview waypoint", 30), ("RETURN AREA", "Preview waypoint", 0),
    ];
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("MISSION WORKSPACE", "Mission preview", "Read-only example route • no dispatch or vehicle guidance");
        Stack.Children.Add(Card("Example mission", [.. Route.Select((w, i) => Waypoint($"{i + 1:00}", w.Name, w.Description, $"{w.AltitudeMeters:0} m"))]));
        var withinLimit = Route.All(w => w.AltitudeMeters <= AltitudeLimit.ToMeters(limits.MaxFeet));
        Stack.Children.Add(Card("Plan validation", Status("Mission schema", true, "Illustrative route structure"), Status("Maximum altitude", withinLimit, $"Limit {AltitudeLimit.Describe(limits.MaxFeet)}"), Status("Geofence data", false, "No real geofence loaded"), Status("Vehicle connection", false, "Simulation-only station"), Value("PREVIEW ONLY", 17)));
        Stack.Children.Add(Muted("This page does not upload a mission, calculate a flight trajectory, issue operator commands or control an aircraft."));
    }
    private static Grid Waypoint(string n, string name, string desc, string altitude) =>
        Row("42,*,Auto", Value(n, 14), Column(2, Text(name, 12, bold: true), Muted(desc)), Text(altitude, 13, Accent));
}
public sealed class RecorderPage(SimulationTelemetryService t) : TelemetryPage(t)
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("EVENT AND TRACE REVIEW", "Flight recorder", "Local demonstration event stream • current session only");
        Stack.Children.Add(Card("Session summary", Metrics(("TICK COUNT", s.Tick.ToString("N0")), ("SESSION STATE", s.IsRunning ? "RUNNING" : "PAUSED"), ("LAST UPDATE", s.Timestamp.ToString("HH:mm:ss.fff")))));
        Stack.Children.Add(Card("Recent events", s.RecentEvents.Select(item => Muted(item))));
        Stack.Children.Add(Card("Deterministic replay", Muted($"Recorded frames: {s.RecordedFrames} • Current replay index: {(s.ReplayIndex < 0 ? "LIVE" : s.ReplayIndex.ToString())}"), Button("REPLAY PREVIOUS FRAME", Telemetry.ReplayPrevious), Button("REPLAY NEXT FRAME", Telemetry.ReplayNext), Button("RETURN TO LIVE SIMULATION", Telemetry.Resume)));
        var export = Button("EXPORT SESSION JSON", async () =>
        {
            var host = MainView.Of(this);
            var path = await Telemetry.ExportRecordingAsync();
            if (host is not null) await host.AlertAsync("Session exported", path);
        }, Green);
        Stack.Children.Add(Card("Session export", export, Muted($"SESSION {s.SessionId} • FRAME HASH {s.DeterministicFrameHash}")));
        Stack.Children.Add(Card("Recorder integrity", Muted("Frames are recorded from the deterministic simulation clock and include source validity, queue counters, abstract governor decision, scenario flags and a SHA-256-derived frame fingerprint."), Muted("JSON export is local app data. This is not a certified flight data recorder.")));
    }
}
