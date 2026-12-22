using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Fscp.FlightLimits;

namespace Fscp.ControlStation.Views;

/// <summary>Full-screen, high-contrast view of the waiver to hand to someone who asks. Works offline.</summary>
public sealed class WaiverCardPage : UserControl
{
    private static readonly IBrush Note = Brush.Parse("#444444");
    private readonly Bitmap? _picture;

    public WaiverCardPage(AltitudeLimitStore limits)
    {
        Background = Brushes.White;
        var stack = new StackPanel { Margin = new Thickness(20, 16), Spacing = 14 };
        var w = limits.Waiver;
        var (banner, color) = limits.Status switch
        {
            WaiverStatus.Valid => ("IN DATE", "#0B6B3A"),
            WaiverStatus.Expired => ("EXPIRED", "#A61B1B"),
            WaiverStatus.NotYetValid => ("NOT VALID YET", "#A61B1B"),
            _ => ("INCOMPLETE", "#A61B1B"),
        };
        var label = Ui.Text(banner, 20, Brushes.White, true); label.TextAlignment = TextAlignment.Center;
        stack.Children.Add(new Border { Background = Brush.Parse(color), Padding = new Thickness(12), Child = label });
        stack.Children.Add(Ui.Text("FAA waiver: altitude, 14 CFR 107.51(b)", 20, Brushes.Black, true));
        if (w is not null)
        {
            Add(stack, "Waiver number", w.CertificateNumber, 26);
            Add(stack, "Highest altitude allowed", AltitudeLimit.Describe(w.MaxAltitudeFeet), 22);
            Add(stack, "Valid", $"{w.ValidFrom:MMM d, yyyy} through {w.ValidUntil:MMM d, yyyy}", 20);
            Add(stack, "Issued to", w.Holder);
            Add(stack, "Remote pilot", w.RemotePilot);
            Add(stack, "Remote pilot certificate number", w.RemotePilotCertificate);
            Add(stack, "Location", w.Location);
            Add(stack, "Conditions", w.Conditions);
        }
        stack.Children.Add(Ui.Text("Details above were entered by the operator.", 13, Note));

        if (limits.DocumentPath is { } path)
        {
            var isPdf = path.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase);
            stack.Children.Add(Ui.Button(isPdf ? "OPEN WAIVER PDF" : "OPEN PICTURE FULL SIZE", () => App.Device.OpenFileAsync(path)));
            if (!isPdf)
            {
                try { stack.Children.Add(new Image { Source = _picture = new Bitmap(path), Stretch = Stretch.Uniform }); }
                catch (Exception) { stack.Children.Add(Ui.Text("The saved picture could not be shown here.", 15, Brushes.Black)); }
            }
        }
        else stack.Children.Add(Ui.Text("No copy of the FAA document is saved in this app.", 15, Brushes.Black));

        var close = Ui.Button("CLOSE", () => MainView.Of(this)?.Close(this));
        close.Margin = new Thickness(20, 8);
        DockPanel.SetDock(close, Dock.Bottom);
        Content = new DockPanel { Children = { close, new ScrollViewer { Content = stack } } };
    }

    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e) { base.OnAttachedToVisualTree(e); App.Device.KeepScreenOn(true); }
    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        App.Device.KeepScreenOn(false);
        base.OnDetachedFromVisualTree(e);
        _picture?.Dispose();
    }

    private static void Add(StackPanel stack, string name, string? value, double size = 17)
    {
        if (!string.IsNullOrWhiteSpace(value))
            stack.Children.Add(Ui.Column(0, Ui.Text(name, 13, Note), Ui.Text(value, size, Brushes.Black, true)));
    }
}
