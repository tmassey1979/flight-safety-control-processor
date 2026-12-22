using Fscp.FlightLimits;

namespace Fscp.ControlStation.Views;

/// <summary>Full-screen, high-contrast view of the waiver to hand to someone who asks. Works offline.</summary>
public sealed class WaiverCardPage : ContentPage
{
    public WaiverCardPage(AltitudeLimitStore limits)
    {
        BackgroundColor = Colors.White;
        var stack = new VerticalStackLayout { Padding = new Thickness(20, 16), Spacing = 14 };
        var w = limits.Waiver;
        var (banner, color) = limits.Status switch
        {
            WaiverStatus.Valid => ("IN DATE", "#0B6B3A"),
            WaiverStatus.Expired => ("EXPIRED", "#A61B1B"),
            WaiverStatus.NotYetValid => ("NOT VALID YET", "#A61B1B"),
            _ => ("INCOMPLETE", "#A61B1B"),
        };
        stack.Children.Add(new Label { Text = banner, FontSize = 20, FontAttributes = FontAttributes.Bold, TextColor = Colors.White, BackgroundColor = Color.FromArgb(color), Padding = 12, HorizontalTextAlignment = TextAlignment.Center });
        stack.Children.Add(new Label { Text = "FAA waiver: altitude, 14 CFR 107.51(b)", FontSize = 20, FontAttributes = FontAttributes.Bold, TextColor = Colors.Black });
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
        stack.Children.Add(new Label { Text = "Details above were entered by the operator.", FontSize = 13, TextColor = Color.FromArgb("#444444") });

        if (limits.DocumentPath is { } path)
        {
            var open = Button(path.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase) ? "OPEN WAIVER PDF" : "OPEN PICTURE FULL SIZE");
            open.Clicked += async (_, _) =>
            {
                try { await Launcher.Default.OpenAsync(new OpenFileRequest("FAA waiver", new ReadOnlyFile(path))); }
                catch (Exception ex) { await DisplayAlertAsync("Could not open the waiver", ex.Message, "OK"); }
            };
            stack.Children.Add(open);
            if (!path.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase))
                stack.Children.Add(new Image { Source = ImageSource.FromFile(path), Aspect = Aspect.AspectFit });
        }
        else stack.Children.Add(new Label { Text = "No copy of the FAA document is saved in this app.", FontSize = 15, TextColor = Colors.Black });

        var close = Button("CLOSE");
        close.Clicked += async (_, _) => await Navigation.PopModalAsync();
        var layout = new Grid { RowDefinitions = { new RowDefinition(GridLength.Star), new RowDefinition(GridLength.Auto) } };
        layout.Add(new ScrollView { Content = stack }, 0, 0);
        layout.Add(new ContentView { Padding = new Thickness(20, 8), Content = close }, 0, 1);
        Content = layout;
    }

    protected override void OnAppearing() { base.OnAppearing(); DeviceDisplay.Current.KeepScreenOn = true; }
    protected override void OnDisappearing() { DeviceDisplay.Current.KeepScreenOn = false; base.OnDisappearing(); }

    private static void Add(VerticalStackLayout stack, string name, string? value, double size = 17)
    {
        if (string.IsNullOrWhiteSpace(value)) return;
        stack.Children.Add(new VerticalStackLayout
        {
            Children =
            {
                new Label { Text = name, FontSize = 13, TextColor = Color.FromArgb("#444444") },
                new Label { Text = value, FontSize = size, FontAttributes = FontAttributes.Bold, TextColor = Colors.Black },
            }
        });
    }

    private static Button Button(string text) => new() { Text = text, BackgroundColor = Color.FromArgb("#1C3850"), TextColor = Colors.White };
}
