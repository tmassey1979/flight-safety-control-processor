using Fscp.ControlStation.Models;
using Fscp.ControlStation.Services;

namespace Fscp.ControlStation.Views;

/// <summary>Read-only synthetic object-separation display. No sensor driver or flight-control output.</summary>
public sealed class EnvironmentalAwarenessDrawable(EnvironmentalTrackSnapshot[] tracks) : IDrawable
{
    public void Draw(ICanvas canvas, RectF bounds)
    {
        canvas.FillColor = Color.FromArgb("#0B1624");
        canvas.FillRectangle(bounds);
        canvas.StrokeColor = Color.FromArgb("#26384D");
        canvas.StrokeSize = 1;
        for (var ring = 1; ring <= 4; ring++)
            canvas.DrawCircle(bounds.Center.X, bounds.Center.Y, Math.Min(bounds.Width, bounds.Height) * ring / 10f);
        canvas.DrawLine(bounds.Center.X, 8, bounds.Center.X, bounds.Height - 8);
        canvas.DrawLine(8, bounds.Center.Y, bounds.Width - 8, bounds.Center.Y);
        foreach (var track in tracks)
        {
            if (track.Status == "unavailable") continue;
            var scale = Math.Min(bounds.Width, bounds.Height) / 220f;
            var x = bounds.Center.X + (float)track.RelativeY * scale;
            var y = bounds.Center.Y - (float)track.RelativeX * scale;
            canvas.FillColor = track.Status switch
            {
                "hazard" => Color.FromArgb("#F07178"),
                "caution" => Color.FromArgb("#F3B64B"),
                _ => Color.FromArgb("#4CC9A6")
            };
            canvas.FillCircle(x, y, 7);
            canvas.StrokeColor = Colors.White;
            canvas.DrawCircle(x, y, 9);
        }
        canvas.StrokeColor = Color.FromArgb("#91A5BA");
        canvas.DrawRoundedRectangle(1, 1, bounds.Width - 2, bounds.Height - 2, 10);
    }
}

public sealed class EnvironmentalAwarenessPage(SimulationTelemetryService telemetry)
    : ControlStationPageBase(telemetry, "ENVIRONMENT")
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("ENVIRONMENTAL AWARENESS", "Object separation monitor",
            "Synthetic tracks • risk labels only • no flight commands");
        Stack.Children.Add(Card("Sensor status",
            Status("Environmental sensor feed", s.EnvironmentalSensorHealthy,
                s.EnvironmentalSensorHealthy ? "Synthetic observation stream available" : "Injected feed-loss fault"),
            Muted("Abstract display fixture only; no real radar, camera, LiDAR or aircraft data.")));
        Stack.Children.Add(Card("Relative scene",
            new GraphicsView { HeightRequest = 260, Drawable = new EnvironmentalAwarenessDrawable(s.EnvironmentalTracks) },
            Muted("Top-down relative-position sketch. Not a navigation or maneuver display.")));
        foreach (var track in s.EnvironmentalTracks)
        {
            var label = track.Status.ToUpperInvariant();
            Stack.Children.Add(Card($"{track.TrackId} • {track.Kind.ToUpperInvariant()}",
                Status($"Assessment: {label}", track.Status == "clear", track.Reason),
                Metrics(("RANGE", track.Status == "unavailable" ? "—" : $"{track.RangeMeters:0.0} m"),
                    ("CLOSEST APPROACH", track.ClosestApproachMeters is null ? "—" : $"{track.ClosestApproachMeters:0.0} m"),
                    ("TIME TO CPA", track.TimeToClosestApproachSeconds is null ? "—" : $"{track.TimeToClosestApproachSeconds:0.0} s"),
                    ("CONFIDENCE", $"{track.Confidence:P0}"))));
        }
        Stack.Children.Add(Card("Scenario controls",
            Action("TOGGLE ENVIRONMENT FEED FAULT", telemetry.ToggleEnvironmentalSensorFault, "#57343A"),
            Action("RESET DETERMINISTIC SCENARIO", telemetry.ResetScenario, "#254A3E")));
        Stack.Children.Add(Muted("Labels are abstract software outputs, not validated separation standards or operating instructions."));
    }
}
