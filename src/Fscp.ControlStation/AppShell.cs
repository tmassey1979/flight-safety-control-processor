using Fscp.ControlStation.Services;
using Fscp.ControlStation.Views;

namespace Fscp.ControlStation;

public sealed class AppShell : Shell
{
    public AppShell(SimulationTelemetryService telemetry, StartupDiagnosticsService diagnostics)
    {
        diagnostics.RecordCheckpoint("AppShell constructor entered");
        FlyoutBehavior = FlyoutBehavior.Disabled;
        var tabs = new TabBar();
        AddTab(tabs, "FLIGHT", () => new FlightDeckPage(telemetry));
        AddTab(tabs, "3D VIEW", () => new Aircraft3DPage(telemetry));
        AddTab(tabs, "SENSORS", () => new SensorsPage(telemetry));
        AddTab(tabs, "ENVIRONMENT", () => new EnvironmentalAwarenessPage(telemetry));
        AddTab(tabs, "PROPULSION", () => new PropulsionPage(telemetry));
        AddTab(tabs, "COMPUTE", () => new ComputePage(telemetry));
        AddTab(tabs, "MISSION", () => new MissionPage(telemetry));
        AddTab(tabs, "RECORDER", () => new RecorderPage(telemetry));
        Items.Add(tabs);
        diagnostics.RecordCheckpoint("AppShell tabs constructed");
#if ANDROID
        Loaded += (_, _) =>
        {
            diagnostics.RecordCheckpoint("AppShell Loaded");
            MainActivity.MarkStartupComplete();
        };
#endif
        BackgroundColor = Color.FromArgb("#101B2A");
        Shell.SetForegroundColor(this, Color.FromArgb("#E8F0F8"));
        Shell.SetTabBarBackgroundColor(this, Color.FromArgb("#101B2A"));
        Shell.SetTabBarForegroundColor(this, Color.FromArgb("#4CC9A6"));
        Shell.SetTabBarUnselectedColor(this, Color.FromArgb("#91A5BA"));
    }

    private static void AddTab(TabBar tabs, string title, Func<Page> createPage)
    {
        Page page;
        try
        {
            page = createPage();
        }
        catch (Exception exception)
        {
            page = CrashDiagnostics.CreateErrorPage(exception, $"Construct {title} tab");
        }

        var tab = new Tab { Title = title };
        tab.Items.Add(new ShellContent { Title = title, Content = page });
        tabs.Items.Add(tab);
    }
}
