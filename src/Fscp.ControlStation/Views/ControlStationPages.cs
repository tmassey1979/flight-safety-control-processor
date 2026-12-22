using Fscp.ControlStation.Models;
using Fscp.ControlStation.Services;
using Fscp.FlightLimits;
namespace Fscp.ControlStation.Views;

public abstract class ControlStationPageBase : ContentPage
{
    protected readonly SimulationTelemetryService Telemetry;
    protected readonly VerticalStackLayout Stack;
    protected ControlStationPageBase(SimulationTelemetryService telemetry, string title)
    {
        Telemetry = telemetry; Title = title; BackgroundColor = Color.FromArgb("#0B1220");
        Stack = new VerticalStackLayout { Padding = new Thickness(16, 14), Spacing = 12 };
        Content = new ScrollView { Content = Stack };
    }
    protected override void OnAppearing() { base.OnAppearing(); Telemetry.SnapshotChanged += HandleSnapshot; Render(Telemetry.Current); }
    protected override void OnDisappearing() { Telemetry.SnapshotChanged -= HandleSnapshot; base.OnDisappearing(); }
    private void HandleSnapshot(TelemetrySnapshot s) => MainThread.BeginInvokeOnMainThread(() => Render(s));
    protected abstract void Render(TelemetrySnapshot s);
    protected void Reset(string eyebrow, string heading, string subtitle)
    {
        Stack.Children.Clear();
        Stack.Children.Add(new Label { Text = eyebrow, FontSize = 10, CharacterSpacing = 2.2, TextColor = Color.FromArgb("#4CC9A6"), FontAttributes = FontAttributes.Bold });
        Stack.Children.Add(new Label { Text = heading, FontSize = 25, FontAttributes = FontAttributes.Bold });
        Stack.Children.Add(new Label { Text = subtitle, FontSize = 12, TextColor = Color.FromArgb("#91A5BA") });
    }
    protected Border Card(string title, params View[] content)
    {
        var layout = new VerticalStackLayout { Spacing = 10 };
        layout.Children.Add(new Label { Text = title.ToUpperInvariant(), FontSize = 11, CharacterSpacing = 1.5, FontAttributes = FontAttributes.Bold, TextColor = Color.FromArgb("#91A5BA") });
        foreach (var view in content) layout.Children.Add(view);
        return new Border { Padding = 14, Stroke = Color.FromArgb("#26384D"), StrokeThickness = 1, BackgroundColor = Color.FromArgb("#121E2E"), StrokeShape = new Microsoft.Maui.Controls.Shapes.RoundRectangle { CornerRadius = 12 }, Content = layout };
    }
    protected static Label Value(string text, double size = 21) => new() { Text = text, FontSize = size, FontAttributes = FontAttributes.Bold, TextColor = Color.FromArgb("#E8F0F8") };
    protected static Label Muted(string text) => new() { Text = text, FontSize = 11, TextColor = Color.FromArgb("#91A5BA") };
    protected static Grid Metrics(params (string Name, string Value)[] metrics)
    {
        var grid = new Grid { ColumnDefinitions = { new ColumnDefinition(GridLength.Star), new ColumnDefinition(GridLength.Star) }, RowSpacing = 14, ColumnSpacing = 12 };
        for (var i = 0; i < metrics.Length; i++) { var cell = new VerticalStackLayout { Spacing = 3 }; cell.Children.Add(Muted(metrics[i].Name)); cell.Children.Add(Value(metrics[i].Value, 20)); grid.Add(cell, i % 2, i / 2); }
        return grid;
    }
    protected static Border Status(string name, bool healthy, string detail)
    {
        var row = new Grid { ColumnDefinitions = { new ColumnDefinition(GridLength.Star), new ColumnDefinition(GridLength.Auto) }, ColumnSpacing = 8 };
        var labels = new VerticalStackLayout { Spacing = 2 }; labels.Children.Add(new Label { Text = name, FontSize = 14, FontAttributes = FontAttributes.Bold }); labels.Children.Add(Muted(detail)); row.Add(labels, 0, 0);
        row.Add(new Label { Text = healthy ? "● NORMAL" : "● FAULT", FontSize = 10, FontAttributes = FontAttributes.Bold, TextColor = Color.FromArgb(healthy ? "#4CC9A6" : "#F07178"), VerticalOptions = LayoutOptions.Center }, 1, 0);
        return new Border { Padding = 10, Stroke = Color.FromArgb("#26384D"), BackgroundColor = Color.FromArgb("#0E1927"), StrokeShape = new Microsoft.Maui.Controls.Shapes.RoundRectangle { CornerRadius = 8 }, Content = row };
    }
    protected static Button Action(string text, Action action, string background = "#1C3850")
    { var button = new Button { Text = text, BackgroundColor = Color.FromArgb(background), HorizontalOptions = LayoutOptions.Fill }; button.Clicked += (_, _) => action(); return button; }
}

public sealed class AttitudeIndicatorDrawable(double roll, double pitch) : IDrawable
{
    public void Draw(ICanvas c, RectF r)
    {
        var w = r.Width; var h = r.Height; c.SaveState(); c.ClipRectangle(0, 0, w, h); c.Translate(w / 2, h / 2); c.Rotate((float)-roll);
        var p = (float)(pitch * 2.2); c.FillColor = Color.FromArgb("#28658A"); c.FillRectangle(-w, -h * 2 + p, w * 2, h * 2);
        c.FillColor = Color.FromArgb("#765637"); c.FillRectangle(-w, p, w * 2, h * 2);
        c.StrokeColor = Colors.White; c.StrokeSize = 2; c.DrawLine(-w, p, w, p);
        for (var mark = -2; mark <= 2; mark++) if (mark != 0) c.DrawLine(-24, p + mark * 22, 24, p + mark * 22);
        c.RestoreState(); c.StrokeColor = Color.FromArgb("#E8F0F8"); c.StrokeSize = 2; c.DrawRoundedRectangle(1, 1, w - 2, h - 2, 10);
        c.DrawLine(w / 2 - 30, h / 2, w / 2 - 10, h / 2); c.DrawLine(w / 2 + 10, h / 2, w / 2 + 30, h / 2);
    }
}

public sealed class FlightDeckPage(SimulationTelemetryService t, AltitudeLimitStore limits) : ControlStationPageBase(t, "FLIGHT DECK")
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("FSCP / CONTROL STATION", "Flight operations", s.UsingPhoneSensors
            ? "Live phone sensors (attitude, heading, altitude, speed, battery) • no aircraft connection"
            : "Deterministic local simulation • no aircraft connection");
        var limit = new List<View> { Value(AltitudeLimit.Describe(limits.MaxFeet), 18), Muted(limits.StatusText) };
        if (limits.Waiver is not null)
            limit.Add(Action("SHOW WAIVER", async () => await Navigation.PushModalAsync(new WaiverCardPage(limits)), "#1F6B57"));
        Stack.Children.Add(Card("Maximum altitude", [.. limit]));
        var status = new Grid { ColumnDefinitions = { new ColumnDefinition(GridLength.Star), new ColumnDefinition(GridLength.Auto) } };
        status.Add(new Label { Text = "SIMULATION LINK", FontSize = 10, TextColor = Color.FromArgb("#91A5BA") }, 0, 0);
        status.Add(new Label { Text = s.IsRunning ? "● RUNNING" : "Ⅱ PAUSED", FontSize = 11, TextColor = Color.FromArgb(s.IsRunning ? "#4CC9A6" : "#F3B64B") }, 1, 0);
        Stack.Children.Add(Card("Data source",
            Status(s.UsingPhoneSensors ? "Phone sensors" : "Deterministic simulation", true,
                s.UsingPhoneSensors ? "Roll/pitch/heading from orientation sensor • altitude & speed from GPS (barometer fallback) • battery from phone" : "All values synthetic"),
            Muted(s.PhoneSensorStatus),
            Muted(s.PhoneHeldUpright
                ? "Hold: upright, screen facing you. Twist like a steering wheel to roll; tilt the top toward you to pitch up."
                : "Hold: flat, screen up, top edge forward. Dip an edge to roll; lift the top edge to pitch up."),
            Action(s.PhoneHeldUpright ? "HOLD MODE: UPRIGHT (TAP FOR FLAT)" : "HOLD MODE: FLAT (TAP FOR UPRIGHT)", t.ToggleHoldMode),
            Action(s.UsingPhoneSensors ? "SWITCH TO SIMULATION" : "USE PHONE SENSORS", t.TogglePhoneSensors, "#254A3E")));
        Stack.Children.Add(Card("Session status", status, Muted($"TICK {s.Tick:N0} • {s.Timestamp:HH:mm:ss.fff} UTC • {s.SafetyDecision}")));
        Stack.Children.Add(Card("Attitude indicator", new GraphicsView { HeightRequest = 190, Drawable = new AttitudeIndicatorDrawable(s.RollDegrees, s.PitchDegrees) }, Metrics(("ROLL", $"{s.RollDegrees:+0.0;-0.0;0.0}°"), ("PITCH", $"{s.PitchDegrees:+0.0;-0.0;0.0}°"), ("HEADING", $"{s.HeadingDegrees:000}°"), ("ALTITUDE", $"{s.AltitudeMeters:0.0} m"))));
        Stack.Children.Add(Card("Navigation state", Metrics(("GROUND SPEED", $"{s.GroundSpeedMetersPerSecond:0.0} m/s"), (s.UsingPhoneSensors ? "PHONE BATTERY" : "BATTERY MODEL", $"{s.BatteryPercent:0.0}%"))));
        Stack.Children.Add(Card("System integrity", Status("IMU acquisition", s.ImuHealthy, $"Sample age {s.ImuAgeMilliseconds:0.0} ms"), Status("GNSS source", s.GpsHealthy, $"Message age {s.GpsAgeMilliseconds:0} ms"), Status("Range sensor", s.LidarHealthy, $"Synthetic range {s.LidarRangeMeters:0.00} m")));
        Stack.Children.Add(Card("Safety governor — abstract decision only", Status($"Decision: {s.DecisionKind.ToUpperInvariant()}", s.DecisionKind == "accept", s.DecisionReason), Status("Sensor fabric", s.FabricValidity == "valid", s.FabricValidity), Status("Independent supervisor model", s.SupervisorHealthy, s.SupervisorHealthy ? "HEALTHY" : "FAULT"), Status("Deadline model", s.DeadlineMet, s.DeadlineMet ? "MET" : "MISSED"), Muted($"FRAME HASH {s.DeterministicFrameHash}")));
        Stack.Children.Add(Card("Simulation controls", Action(s.IsRunning ? "PAUSE SIMULATION" : "RESUME SIMULATION", () => { if (s.IsRunning) t.Pause(); else t.Resume(); }), Action("TOGGLE IMU FAULT", t.ToggleImuFault, "#57343A"), Action("TOGGLE GNSS FAULT", t.ToggleGpsFault, "#57343A"), Action("TOGGLE RANGE FAULT", t.ToggleRangeFault, "#57343A"), Action("INJECT QUEUE OVERFLOW", t.ToggleOverflowInjection, "#57343A"), Action("TOGGLE SUPERVISOR FAULT", t.ToggleSupervisorFault, "#57343A"), Action("INJECT DEADLINE MISS", t.ToggleDeadlineFault, "#57343A"), Action("RESET DETERMINISTIC SCENARIO", t.ResetScenario, "#254A3E")));
        Stack.Children.Add(Muted(s.UsingPhoneSensors
            ? "Attitude, navigation and battery values come from this phone's own sensors; range, propulsion and compute values are still synthetic. No radio, aircraft, ESC, motor, or physical output is connected."
            : "All values are generated locally. No radio, aircraft, ESC, motor, or physical output is connected."));
    }
}
public sealed class SensorsPage(SimulationTelemetryService t) : ControlStationPageBase(t, "SENSOR MONITOR")
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("DATA ACQUISITION", "Sensor monitor", "Synthetic source values, freshness and validity");
        Stack.Children.Add(Card("Inertial measurement unit", Status(s.UsingPhoneSensors ? "Phone orientation sensor" : "Gyroscope / accelerometer", s.ImuHealthy, s.ImuHealthy ? (s.UsingPhoneSensors ? "Fresh phone sample" : "Fresh synthetic sample") : (s.UsingPhoneSensors ? "No fresh phone sample (or injected fault)" : "Injected stale-data fault")), Metrics(("SAMPLE AGE", $"{s.ImuAgeMilliseconds:0.0} ms"), ("VALIDITY", s.ImuHealthy ? "VALID" : "STALE"))));
        Stack.Children.Add(Card("Navigation and environment", Status(s.UsingPhoneSensors ? "Phone GPS" : "GNSS receiver", s.GpsHealthy, s.GpsHealthy ? "Position source available" : (s.UsingPhoneSensors ? "No GPS fix yet (go outside, allow location) or injected fault" : "Injected unavailable source")), Status("LiDAR range", s.LidarHealthy, "Synthetic range stream"), Metrics(("GNSS AGE", $"{s.GpsAgeMilliseconds:0} ms"), ("RANGE", $"{s.LidarRangeMeters:0.00} m"))));
        Stack.Children.Add(Card("Per-source bounded ingress queues", s.Sensors.Select(sensor => (View)Status(sensor.SourceId, sensor.Validity == "valid" && !sensor.OverflowLatched, $"validity={sensor.Validity} • {sensor.Reason}")).ToArray()));
        foreach (var sensor in s.Sensors)
            Stack.Children.Add(Card(sensor.SourceId.ToUpperInvariant(), Metrics(("QUEUE", $"{sensor.QueueDepth}/{sensor.QueueCapacity}"), ("HIGH WATER", sensor.HighWatermark.ToString()), ("ACCEPTED", sensor.AcceptedCount.ToString()), ("OVERFLOW", sensor.OverflowCount.ToString()), ("SEQUENCE", sensor.Sequence?.ToString() ?? "—"), ("AGE", sensor.AgeMilliseconds is null ? "—" : $"{sensor.AgeMilliseconds:0.0} ms"))));
        Stack.Children.Add(Card("Sensor handling contract", Muted("The model enforces source identity, monotonic sequence, acquisition timestamps, freshness, bounded FIFO capacity and explicit overflow latching. These are software-model contracts, not hardware-driver or calibration evidence.")));
    }
}
public sealed class PropulsionPage(SimulationTelemetryService t) : ControlStationPageBase(t, "PROPULSION FEEDBACK")
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("PROPULSION MONITORING", "Propulsion feedback", "Synthetic feedback-only values • no motor commands");
        Stack.Children.Add(Card("Reported unit speed", Muted("RPM values are generated telemetry examples. No motor mixer, ESC protocol, actuator output or physical connection is implemented."), Metrics(("UNIT 1", $"{s.PropulsionFeedbackRpm[0]:N0} RPM"), ("UNIT 2", $"{s.PropulsionFeedbackRpm[1]:N0} RPM"), ("UNIT 3", $"{s.PropulsionFeedbackRpm[2]:N0} RPM"), ("UNIT 4", $"{s.PropulsionFeedbackRpm[3]:N0} RPM"))));
        Stack.Children.Add(Card("Output authority boundary", Status("External output sink", true, "MOCK ONLY — records abstract decisions"), Value("NO LIVE ACTUATION", 17), Muted("Current project phase excludes motor allocation, ESC signaling and physical actuator I/O.")));
    }
}
public sealed class ComputePage(SimulationTelemetryService t) : ControlStationPageBase(t, "COMPUTE DIAGNOSTICS")
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("PROCESSOR HEALTH", "Compute diagnostics", "Illustrative utilization indicators • not K26 measurements");
        Stack.Children.Add(Card("Processing resources", Metrics(("CPU LOAD", $"{s.CpuLoadPercent:0.0}%"), ("FPGA UTILIZATION", $"{s.FpgaUtilizationPercent:0.0}%"), ("MEMORY QUEUE", $"{s.MemoryQueuePercent:0.0}%"), ("SIMULATION TICK", s.Tick.ToString("N0")))));
        Stack.Children.Add(Card("Architecture partitions", Status("Sensor ingress fabric", true, "Bounded source queues / timestamps"), Status("State-data services", true, "Abstract validity and confidence"), Status("Safety governor", s.ImuHealthy && s.GpsHealthy, s.SafetyDecision), Status("Mock output boundary", true, "No physical output path")));
        Stack.Children.Add(Card("Measurement note", Muted("Utilization values are placeholders, not synthesized resource counts, timing closure results, processor load measurements or K26 hardware telemetry.")));
    }
}
public sealed class MissionPage(SimulationTelemetryService t, AltitudeLimitStore limits) : ControlStationPageBase(t, "MISSION PREVIEW")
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
    private static View Waypoint(string n, string name, string desc, string altitude)
    {
        var g = new Grid { ColumnDefinitions = { new ColumnDefinition(42), new ColumnDefinition(GridLength.Star), new ColumnDefinition(GridLength.Auto) } };
        g.Add(Value(n, 14), 0, 0); var labels = new VerticalStackLayout { Spacing = 2 };
        labels.Children.Add(new Label { Text = name, FontSize = 12, FontAttributes = FontAttributes.Bold }); labels.Children.Add(Muted(desc)); g.Add(labels, 1, 0);
        g.Add(new Label { Text = altitude, FontSize = 13, TextColor = Color.FromArgb("#4CC9A6") }, 2, 0); return g;
    }
}
public sealed class RecorderPage(SimulationTelemetryService t) : ControlStationPageBase(t, "EVENT RECORDER")
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("EVENT AND TRACE REVIEW", "Flight recorder", "Local demonstration event stream • current session only");
        Stack.Children.Add(Card("Session summary", Metrics(("TICK COUNT", s.Tick.ToString("N0")), ("SESSION STATE", s.IsRunning ? "RUNNING" : "PAUSED"), ("LAST UPDATE", s.Timestamp.ToString("HH:mm:ss.fff")))));
        var events = new VerticalStackLayout { Spacing = 9 };
        foreach (var item in s.RecentEvents) events.Children.Add(new Label { Text = item, FontSize = 11, TextColor = Color.FromArgb("#C4D2DF") });
        Stack.Children.Add(Card("Recent events", events));
        Stack.Children.Add(Card("Deterministic replay", Muted($"Recorded frames: {s.RecordedFrames} • Current replay index: {(s.ReplayIndex < 0 ? "LIVE" : s.ReplayIndex.ToString())}"), Action("REPLAY PREVIOUS FRAME", t.ReplayPrevious), Action("REPLAY NEXT FRAME", t.ReplayNext), Action("RETURN TO LIVE SIMULATION", t.Resume)));
        var export = new Button { Text = "EXPORT SESSION JSON", BackgroundColor = Color.FromArgb("#254A3E"), HorizontalOptions = LayoutOptions.Fill };
        export.Clicked += async (_, _) => { var path = await t.ExportRecordingAsync(); await Application.Current!.Windows[0].Page!.DisplayAlert("Session exported", path, "OK"); };
        Stack.Children.Add(Card("Session export", export, Muted($"SESSION {s.SessionId} • FRAME HASH {s.DeterministicFrameHash}")));
        Stack.Children.Add(Card("Recorder integrity", Muted("Frames are recorded from the deterministic simulation clock and include source validity, queue counters, abstract governor decision, scenario flags and a SHA-256-derived frame fingerprint."), Muted("JSON export is local app data. This is not a certified flight data recorder.")));
    }
}