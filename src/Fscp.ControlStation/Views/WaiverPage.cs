using System.Globalization;
using Fscp.FlightLimits;
using Microsoft.Maui.Controls.Shapes;

namespace Fscp.ControlStation.Views;

/// <summary>
/// WAIVER tab: the maximum altitude setting and the FAA waiver that allows more than 400 ft.
/// The form is built once, not on each telemetry frame, so typing is never interrupted.
/// </summary>
public sealed class WaiverPage : ContentPage
{
    private readonly AltitudeLimitStore _limits;
    private readonly VerticalStackLayout _summary = new() { Spacing = 10 };
    private readonly Entry _max = Input("400", Keyboard.Numeric);
    private readonly Entry _number = Input("As printed on the certificate");
    private readonly Entry _holder = Input("Person or company");
    private readonly Entry _pilot = Input("Optional");
    private readonly Entry _pilotCertificate = Input("Optional");
    private readonly Entry _altitude = Input("Feet above ground", Keyboard.Numeric);
    private readonly DatePicker _from = new() { TextColor = Color.FromArgb("#E8F0F8") };
    private readonly DatePicker _until = new() { TextColor = Color.FromArgb("#E8F0F8") };
    private readonly Entry _location = Input("Where the waiver applies");
    private readonly Editor _conditions = new() { Placeholder = "Special provisions you must follow", AutoSize = EditorAutoSizeOption.TextChanges, MinimumHeightRequest = 90, TextColor = Color.FromArgb("#E8F0F8"), PlaceholderColor = Color.FromArgb("#6B7F94") };
    private readonly CheckBox _covers = new() { Color = Color.FromArgb("#4CC9A6") };
    private readonly Label _documentLabel = Muted("");
    private FileResult? _document;

    public WaiverPage(AltitudeLimitStore limits)
    {
        _limits = limits; Title = "WAIVER"; BackgroundColor = Color.FromArgb("#0B1220");
        var confirm = new Grid { ColumnDefinitions = { new ColumnDefinition(GridLength.Auto), new ColumnDefinition(GridLength.Star) } };
        confirm.Add(_covers, 0, 0);
        confirm.Add(new Label { Text = "This waiver covers the altitude rule, 14 CFR 107.51(b)", FontSize = 13, VerticalOptions = LayoutOptions.Center }, 1, 0);

        Content = new ScrollView
        {
            Content = new VerticalStackLayout
            {
                Padding = new Thickness(16, 14), Spacing = 12,
                Children =
                {
                    new Label { Text = "ALTITUDE LIMIT", FontSize = 10, CharacterSpacing = 2.2, TextColor = Color.FromArgb("#4CC9A6"), FontAttributes = FontAttributes.Bold },
                    new Label { Text = "Altitude and FAA waiver", FontSize = 25, FontAttributes = FontAttributes.Bold },
                    Card("Current limit", _summary),
                    Card("Set maximum altitude", Field("Feet above ground", _max), Button("SET MAXIMUM", SetMaximumAsync)),
                    Card("Waiver details",
                        Field("Waiver number", _number), Field("Issued to", _holder),
                        Field("Remote pilot", _pilot), Field("Remote pilot certificate number", _pilotCertificate),
                        Field("Highest altitude allowed", _altitude),
                        Field("First valid day", _from), Field("Last valid day", _until),
                        Field("Location", _location), Field("Conditions", _conditions),
                        confirm,
                        _documentLabel, Button("ADD PHOTO OR PDF OF THE WAIVER", PickDocumentAsync),
                        Button("SAVE WAIVER", SaveAsync, "#254A3E"),
                        Button("REMOVE WAIVER", RemoveAsync, "#57343A")),
                    Muted("Details stay on this phone and are not checked with the FAA. Flying in controlled airspace needs its own FAA authorization, even with an altitude waiver. This app is not connected to an aircraft yet, so it cannot stop one from climbing."),
                }
            }
        };
        LoadForm();
    }

    protected override void OnAppearing() { base.OnAppearing(); ShowSummary(); }

    private void ShowSummary()
    {
        _summary.Children.Clear();
        _summary.Children.Add(new Label { Text = AltitudeLimit.Describe(_limits.MaxFeet), FontSize = 24, FontAttributes = FontAttributes.Bold, TextColor = Color.FromArgb("#E8F0F8") });
        _summary.Children.Add(Muted(_limits.StatusText));
        if (_limits.Waiver is not null)
            _summary.Children.Add(Button("SHOW WAIVER", () => Navigation.PushModalAsync(new WaiverCardPage(_limits)), "#1F6B57"));
    }

    private void LoadForm()
    {
        var w = _limits.Waiver;
        _max.Text = _limits.MaxFeet.ToString(CultureInfo.CurrentCulture);
        _number.Text = w?.CertificateNumber ?? ""; _holder.Text = w?.Holder ?? "";
        _pilot.Text = w?.RemotePilot ?? ""; _pilotCertificate.Text = w?.RemotePilotCertificate ?? "";
        _altitude.Text = w?.MaxAltitudeFeet.ToString(CultureInfo.CurrentCulture) ?? "";
        _from.Date = w?.ValidFrom.ToDateTime(TimeOnly.MinValue) ?? DateTime.Today;
        _until.Date = w?.ValidUntil.ToDateTime(TimeOnly.MinValue) ?? DateTime.Today;
        _location.Text = w?.Location ?? ""; _conditions.Text = w?.Conditions ?? "";
        _covers.IsChecked = w?.CoversAltitudeRule ?? false;
        _document = null;
        _documentLabel.Text = _limits.DocumentPath is null ? "No copy of the waiver added." : "A copy of the waiver is saved.";
    }

    private async Task SetMaximumAsync()
    {
        if (ParseFeet(_max.Text) is { } feet && _limits.TrySetMaxFeet(feet)) { LoadMaximum(); return; }
        await DisplayAlertAsync("Not changed", $"Enter a whole number from 1 to {_limits.AllowedMaxFeet:N0} ft. {_limits.StatusText}", "OK");
        LoadMaximum();
    }

    private void LoadMaximum() { _max.Text = _limits.MaxFeet.ToString(CultureInfo.CurrentCulture); ShowSummary(); }

    private async Task PickDocumentAsync()
    {
        var types = new FilePickerFileType(new Dictionary<DevicePlatform, IEnumerable<string>>
        {
            [DevicePlatform.Android] = ["application/pdf", "image/jpeg", "image/png", "image/webp"],
            [DevicePlatform.WinUI] = [".pdf", ".jpg", ".jpeg", ".png", ".webp"],
        });
        var picked = await FilePicker.Default.PickAsync(new PickOptions { PickerTitle = "Choose the waiver", FileTypes = types });
        if (picked is null) return;
        if (!AltitudeLimitStore.IsSupportedDocument(picked.FileName))
        {
            await DisplayAlertAsync("File not supported", "Choose a PDF or a JPG, PNG or WEBP picture.", "OK");
            return;
        }
        _document = picked;
        _documentLabel.Text = $"{picked.FileName} will be added when you save.";
    }

    private async Task SaveAsync()
    {
        var waiver = new AltitudeWaiver(Text(_number), Text(_holder), Text(_pilot), Text(_pilotCertificate),
            ParseFeet(_altitude.Text) ?? 0, Day(_from), Day(_until), Text(_location), _conditions.Text?.Trim() ?? "", _covers.IsChecked);
        if (waiver.Problems() is { Count: > 0 } problems)
        {
            await DisplayAlertAsync("Waiver not saved", string.Join("\n", problems), "OK");
            return;
        }
        if (_document is null) _limits.SaveWaiver(waiver);
        else
        {
            await using var stream = await _document.OpenReadAsync();
            _limits.SaveWaiver(waiver, stream, _document.FileName);
        }
        LoadForm(); ShowSummary();
        await DisplayAlertAsync("Waiver saved", $"{_limits.StatusText} The maximum is now {_limits.MaxFeet:N0} ft; change it under Set maximum altitude.", "OK");
    }

    private async Task RemoveAsync()
    {
        if (_limits.Waiver is null) return;
        if (!await DisplayAlertAsync("Remove waiver?", "This deletes the details and the saved copy from this phone.", "Remove", "Keep")) return;
        _limits.RemoveWaiver();
        LoadForm(); ShowSummary();
    }

    private static int? ParseFeet(string? text) =>
        int.TryParse(text, NumberStyles.Integer | NumberStyles.AllowThousands, CultureInfo.CurrentCulture, out var feet) ? feet : null;
    private static string Text(Entry entry) => entry.Text?.Trim() ?? "";
    private static DateOnly Day(DatePicker picker) => DateOnly.FromDateTime(picker.Date ?? DateTime.Today);

    private static Entry Input(string placeholder, Keyboard? keyboard = null) => new()
    { Placeholder = placeholder, Keyboard = keyboard ?? Keyboard.Text, TextColor = Color.FromArgb("#E8F0F8"), PlaceholderColor = Color.FromArgb("#6B7F94") };
    private static Label Muted(string text) => new() { Text = text, FontSize = 12, TextColor = Color.FromArgb("#91A5BA") };
    private static View Field(string name, View input) => new VerticalStackLayout { Spacing = 2, Children = { Muted(name), input } };

    private Button Button(string text, Func<Task> action, string background = "#1C3850")
    {
        var button = new Button { Text = text, BackgroundColor = Color.FromArgb(background), TextColor = Colors.White, HorizontalOptions = LayoutOptions.Fill };
        button.Clicked += async (_, _) =>
        {
            button.IsEnabled = false;
            try { await action(); }
            catch (Exception ex) { await DisplayAlertAsync("That did not work", ex.Message, "OK"); }
            finally { button.IsEnabled = true; }
        };
        return button;
    }

    private static Border Card(string title, params View[] content)
    {
        var layout = new VerticalStackLayout { Spacing = 10 };
        layout.Children.Add(new Label { Text = title.ToUpperInvariant(), FontSize = 11, CharacterSpacing = 1.5, FontAttributes = FontAttributes.Bold, TextColor = Color.FromArgb("#91A5BA") });
        foreach (var view in content) layout.Children.Add(view);
        return new Border { Padding = 14, Stroke = Color.FromArgb("#26384D"), StrokeThickness = 1, BackgroundColor = Color.FromArgb("#121E2E"), StrokeShape = new RoundRectangle { CornerRadius = 12 }, Content = layout };
    }
}
