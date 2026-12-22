using Avalonia;
using Avalonia.Controls;
using Avalonia.Input.Platform;

namespace Fscp.ControlStation.Views;

/// <summary>Shown instead of the app when it cannot start, with the report ready to copy.</summary>
public sealed class StartupErrorView : UserControl
{
    public StartupErrorView()
    {
        Background = Ui.PageFill;
        var report = CrashDiagnostics.LatestReport() ?? "No report was saved.";
        var status = Ui.Muted("Tap the button, then paste the report into a message.");
        var copy = Ui.Button("COPY ERROR DETAILS", async () =>
        {
            try
            {
                if (TopLevel.GetTopLevel(this)?.Clipboard is not { } clipboard) { status.Text = "This device has no clipboard."; return; }
                await clipboard.SetTextAsync(report);
                status.Text = "Copied.";
            }
            catch (Exception ex) { status.Text = $"Could not copy: {ex.Message}"; }
        }, Ui.Teal);
        var panel = Ui.Column(12, Ui.Text("FSCP could not start", 22, bold: true), Ui.Muted("The app caught an error while starting."), copy, status, new SelectableTextBlock { Text = report, FontSize = 11, Foreground = Ui.Secondary });
        panel.Margin = new Thickness(20);
        Content = new ScrollViewer { Content = panel };
    }
}
