using System.Text;
using Microsoft.Maui.ApplicationModel;
using Microsoft.Maui.ApplicationModel.DataTransfer;
using Microsoft.Maui.Controls;
using Microsoft.Maui.Devices;
using Microsoft.Maui.Storage;

namespace Fscp.ControlStation;

public static class CrashDiagnostics
{
    private static readonly object Gate = new();
    private static string? _latestReport;
    private static string ReportPath => Path.Combine(FileSystem.AppDataDirectory, "last-crash.txt");

    public static void Record(Exception exception, string source)
    {
        var report = new StringBuilder()
            .AppendLine("FSCP CONTROL STATION - DIAGNOSTIC REPORT")
            .AppendLine($"Time (UTC): {DateTimeOffset.UtcNow:O}")
            .AppendLine($"Source: {source}")
            .AppendLine($"App version: {AppInfo.VersionString} ({AppInfo.BuildString})")
            .AppendLine($"Device: {DeviceInfo.Manufacturer} {DeviceInfo.Model}")
            .AppendLine($"Android / OS: {DeviceInfo.Platform} {DeviceInfo.VersionString}")
            .AppendLine()
            .AppendLine("EXCEPTION")
            .AppendLine(exception.ToString())
            .ToString();

        lock (Gate)
        {
            _latestReport = report;
            try
            {
                Directory.CreateDirectory(FileSystem.AppDataDirectory);
                File.WriteAllText(ReportPath, report);
            }
            catch
            {
                // Keep the in-memory report available even if storage is unavailable.
            }
        }
    }

    public static string GetLatestReport()
    {
        lock (Gate)
        {
            if (!string.IsNullOrWhiteSpace(_latestReport))
                return _latestReport;

            try
            {
                if (File.Exists(ReportPath))
                    return File.ReadAllText(ReportPath);
            }
            catch
            {
                // Fall through to the helpful no-report message.
            }
        }

        return "No crash report has been saved yet. Reproduce the problem and reopen the app.";
    }

    public static ContentPage CreateErrorPage(Exception exception, string source)
    {
        Record(exception, source);
        var report = GetLatestReport();
        var copyButton = new Button
        {
            Text = "COPY ERROR DETAILS",
            BackgroundColor = Color.FromArgb("#4CC9A6"),
            TextColor = Color.FromArgb("#07131D"),
            FontAttributes = FontAttributes.Bold,
            Margin = new Thickness(0, 12)
        };
        var status = new Label { Text = "Tap the button, then paste the report into your ChatGPT conversation.", TextColor = Colors.LightGray };
        copyButton.Clicked += async (_, _) =>
        {
            try
            {
                await Clipboard.Default.SetTextAsync(report);
                status.Text = "Copied. Return to ChatGPT and paste the report.";
                copyButton.Text = "COPIED";
            }
            catch (Exception copyException)
            {
                status.Text = $"Clipboard copy failed: {copyException.Message}";
            }
        };

        return new ContentPage
        {
            Title = "Startup error",
            BackgroundColor = Color.FromArgb("#0B1220"),
            Content = new ScrollView
            {
                Content = new VerticalStackLayout
                {
                    Padding = new Thickness(20),
                    Spacing = 12,
                    Children =
                    {
                        new Label { Text = "FSCP COULD NOT START", FontSize = 22, FontAttributes = FontAttributes.Bold, TextColor = Colors.White },
                        new Label { Text = "The app caught an error during startup. Copy the report below and send it to us.", TextColor = Colors.LightGray },
                        copyButton,
                        status,
                        new Label { Text = report, FontSize = 11, TextColor = Colors.LightGray }
                    }
                }
            }
        };
    }
}
