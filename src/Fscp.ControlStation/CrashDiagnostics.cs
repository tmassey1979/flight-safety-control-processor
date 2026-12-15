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

    public static bool HasSavedReport
    {
        get
        {
            lock (Gate)
            {
                try { return File.Exists(ReportPath); }
                catch { return !string.IsNullOrWhiteSpace(_latestReport); }
            }
        }
    }

    public static void Record(Exception exception, string source)
    {
        var report = new StringBuilder()
            .AppendLine("FSCP CONTROL STATION - DIAGNOSTIC REPORT")
            .AppendLine($"Time (UTC): {DateTimeOffset.UtcNow:O}")
            .AppendLine($"Source: {source}")
            .AppendLine($"App version: {AppInfo.VersionString} ({AppInfo.BuildString})")
            .AppendLine($"Device: {DeviceInfo.Manufacturer} {DeviceInfo.Model}")
            .AppendLine($"OS: {DeviceInfo.Platform} {DeviceInfo.VersionString}")
            .AppendLine()
            .AppendLine("EXCEPTION")
            .AppendLine(exception)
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
                // Keep the in-memory report available if storage is unavailable.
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
            catch { }
        }

        return "No crash report has been saved yet. Reproduce the problem and reopen the app.";
    }

    public static ContentPage CreateErrorPage(Exception exception, string source)
    {
        Record(exception, source);
        return CreateReportPage("FSCP COULD NOT START", GetLatestReport());
    }

    public static ContentPage CreateSavedReportPage() =>
        CreateReportPage("THE PREVIOUS APP SESSION CRASHED", GetLatestReport());

    private static ContentPage CreateReportPage(string heading, string report)
    {
        var copyButton = new Button
        {
            Text = "COPY ERROR DETAILS",
            BackgroundColor = Color.FromArgb("#4CC9A6"),
            TextColor = Color.FromArgb("#07131D"),
            FontAttributes = FontAttributes.Bold,
            Margin = new Thickness(0, 12)
        };
        var status = new Label
        {
            Text = "Tap the button, then return to ChatGPT and paste the report.",
            TextColor = Colors.LightGray
        };
        copyButton.Clicked += async (_, _) =>
        {
            try
            {
                await Clipboard.Default.SetTextAsync(report);
                ClearSavedReport();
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
            Title = "App diagnostics",
            BackgroundColor = Color.FromArgb("#0B1220"),
            Content = new ScrollView
            {
                Content = new VerticalStackLayout
                {
                    Padding = new Thickness(20),
                    Spacing = 12,
                    Children =
                    {
                        new Label { Text = heading, FontSize = 22, FontAttributes = FontAttributes.Bold, TextColor = Colors.White },
                        new Label { Text = "The app saved diagnostic details from the failed session.", TextColor = Colors.LightGray },
                        copyButton,
                        status,
                        new Label { Text = report, FontSize = 11, TextColor = Colors.LightGray }
                    }
                }
            }
        };
    }

    private static void ClearSavedReport()
    {
        lock (Gate)
        {
            _latestReport = null;
            try { if (File.Exists(ReportPath)) File.Delete(ReportPath); }
            catch { }
        }
    }
}
