using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input.TextInput;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using Fscp.FlightLimits;
using static Fscp.ControlStation.Views.Ui;

namespace Fscp.ControlStation.Views;

/// <summary>
/// WAIVER tab: the maximum altitude setting and the FAA waiver that allows more than 400 ft.
/// The form is built once, not on each telemetry frame, so typing is never interrupted.
/// </summary>
public sealed class WaiverPage : UserControl
{
    private readonly AltitudeLimitStore _limits;
    private readonly StackPanel _summary = new() { Spacing = 10 };
    private readonly TextBox _max = Input("400", TextInputContentType.Number);
    private readonly TextBox _number = Input("As printed on the certificate");
    private readonly TextBox _holder = Input("Person or company");
    private readonly TextBox _pilot = Input("Optional");
    private readonly TextBox _pilotCertificate = Input("Optional");
    private readonly TextBox _altitude = Input("Feet above ground", TextInputContentType.Number);
    private readonly DatePicker _from = new() { HorizontalAlignment = Avalonia.Layout.HorizontalAlignment.Stretch };
    private readonly DatePicker _until = new() { HorizontalAlignment = Avalonia.Layout.HorizontalAlignment.Stretch };
    private readonly TextBox _location = Input("Where the waiver applies");
    private readonly TextBox _conditions = new() { PlaceholderText = "Special provisions you must follow", AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, MinHeight = 90 };
    private readonly CheckBox _covers = new() { Content = Text("This waiver covers the altitude rule, 14 CFR 107.51(b)", 13) };
    private readonly TextBlock _documentLabel = Muted("");
    private IStorageFile? _document;

    public WaiverPage(AltitudeLimitStore limits)
    {
        _limits = limits; Background = PageFill;
        var form = Column(12,
                    Header("ALTITUDE LIMIT", "Altitude and FAA waiver"),
                    Card("Current limit", _summary),
                    Card("Set maximum altitude", Field("Feet above ground", _max), Button("SET MAXIMUM", SetMaximumAsync)),
                    Card("Waiver details",
                        Field("Waiver number", _number), Field("Issued to", _holder),
                        Field("Remote pilot", _pilot), Field("Remote pilot certificate number", _pilotCertificate),
                        Field("Highest altitude allowed", _altitude),
                        Field("First valid day", _from), Field("Last valid day", _until),
                        Field("Location", _location), Field("Conditions", _conditions),
                        _covers,
                        _documentLabel, Button("ADD PHOTO OR PDF OF THE WAIVER", PickDocumentAsync),
                        Button("SAVE WAIVER", SaveAsync, Green),
                        Button("REMOVE WAIVER", RemoveAsync, Red)),
                    Muted("Details stay on this device and are not checked with the FAA. Flying in controlled airspace needs its own FAA authorization, even with an altitude waiver. This app is not connected to an aircraft yet, so it cannot stop one from climbing."));
        form.Margin = new Thickness(16, 14);
        Content = new ScrollViewer { Content = form };
        LoadForm();
    }

    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e) { base.OnAttachedToVisualTree(e); ShowSummary(); }

    private void ShowSummary()
    {
        _summary.Children.Clear();
        _summary.Children.Add(Value(AltitudeLimit.Describe(_limits.MaxFeet), 24));
        _summary.Children.Add(Muted(_limits.StatusText));
        if (_limits.Waiver is not null)
            _summary.Children.Add(Button("SHOW WAIVER", () => MainView.Of(this)?.Open(new WaiverCardPage(_limits)), Teal));
    }

    private void LoadForm()
    {
        var w = _limits.Waiver;
        _max.Text = _limits.MaxFeet.ToString(CultureInfo.CurrentCulture);
        _number.Text = w?.CertificateNumber ?? ""; _holder.Text = w?.Holder ?? "";
        _pilot.Text = w?.RemotePilot ?? ""; _pilotCertificate.Text = w?.RemotePilotCertificate ?? "";
        _altitude.Text = w?.MaxAltitudeFeet.ToString(CultureInfo.CurrentCulture) ?? "";
        _from.SelectedDate = Midnight(w?.ValidFrom);
        _until.SelectedDate = Midnight(w?.ValidUntil);
        _location.Text = w?.Location ?? ""; _conditions.Text = w?.Conditions ?? "";
        _covers.IsChecked = w?.CoversAltitudeRule ?? false;
        _document = null;
        _documentLabel.Text = _limits.DocumentPath is null ? "No copy of the waiver added." : "A copy of the waiver is saved.";
    }

    private async Task SetMaximumAsync()
    {
        if (ParseFeet(_max.Text) is { } feet && _limits.TrySetMaxFeet(feet)) { LoadMaximum(); return; }
        await AlertAsync("Not changed", $"Enter a whole number from 1 to {_limits.AllowedMaxFeet:N0} ft. {_limits.StatusText}");
        LoadMaximum();
    }

    private void LoadMaximum() { _max.Text = _limits.MaxFeet.ToString(CultureInfo.CurrentCulture); ShowSummary(); }

    private async Task PickDocumentAsync()
    {
        if (TopLevel.GetTopLevel(this)?.StorageProvider is not { CanOpen: true } storage)
        {
            await AlertAsync("Files are not available", "This device has no file chooser.");
            return;
        }
        var files = await storage.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = "Choose the waiver",
            FileTypeFilter = [new FilePickerFileType("PDF or picture")
            {
                Patterns = ["*.pdf", "*.jpg", "*.jpeg", "*.png", "*.webp"],
                MimeTypes = ["application/pdf", "image/jpeg", "image/png", "image/webp"],
            }],
        });
        if (files is not [var picked, ..]) return;
        if (!AltitudeLimitStore.IsSupportedDocument(picked.Name))
        {
            await AlertAsync("File not supported", "Choose a PDF or a JPG, PNG or WEBP picture.");
            return;
        }
        _document = picked;
        _documentLabel.Text = $"{picked.Name} will be added when you save.";
    }

    private async Task SaveAsync()
    {
        var waiver = new AltitudeWaiver(Trimmed(_number), Trimmed(_holder), Trimmed(_pilot), Trimmed(_pilotCertificate),
            ParseFeet(_altitude.Text) ?? 0, Day(_from), Day(_until), Trimmed(_location), _conditions.Text?.Trim() ?? "", _covers.IsChecked == true);
        if (waiver.Problems() is { Count: > 0 } problems)
        {
            await AlertAsync("Waiver not saved", string.Join("\n", problems));
            return;
        }
        if (_document is null) _limits.SaveWaiver(waiver);
        else
        {
            await using var stream = await _document.OpenReadAsync();
            _limits.SaveWaiver(waiver, stream, _document.Name);
        }
        LoadForm(); ShowSummary();
        await AlertAsync("Waiver saved", $"{_limits.StatusText} The maximum is now {_limits.MaxFeet:N0} ft; change it under Set maximum altitude.");
    }

    private async Task RemoveAsync()
    {
        if (_limits.Waiver is null) return;
        if (MainView.Of(this) is not { } host || !await host.AskAsync("Remove waiver?", "This deletes the details and the saved copy from this device.", "Remove", "Keep")) return;
        _limits.RemoveWaiver();
        LoadForm(); ShowSummary();
    }

    private static int? ParseFeet(string? text) =>
        int.TryParse(text, NumberStyles.Integer | NumberStyles.AllowThousands, CultureInfo.CurrentCulture, out var feet) ? feet : null;
    private static string Trimmed(TextBox box) => box.Text?.Trim() ?? "";
    private static DateOnly Day(DatePicker picker) => DateOnly.FromDateTime(picker.SelectedDate?.DateTime ?? DateTime.Today);
    private static DateTimeOffset Midnight(DateOnly? day) => new(day?.ToDateTime(TimeOnly.MinValue) ?? DateTime.Today);
    private Task AlertAsync(string title, string message) => MainView.Of(this)?.AlertAsync(title, message) ?? Task.CompletedTask;

    private static TextBox Input(string placeholder, TextInputContentType type = TextInputContentType.Normal)
    {
        var box = new TextBox { PlaceholderText = placeholder };
        TextInputOptions.SetContentType(box, type);
        return box;
    }
    private static StackPanel Field(string name, Control input) => Column(2, Muted(name), input);
}
