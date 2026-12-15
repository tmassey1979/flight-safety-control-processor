using Fscp.ControlStation.Services;
using Fscp.ControlStation.Views;
namespace Fscp.ControlStation;
public sealed class AppShell : Shell
{
    public AppShell(SimulationTelemetryService telemetry)
    {
        FlyoutBehavior = FlyoutBehavior.Disabled;
        var tabs = new TabBar();
        AddTab(tabs, "FLIGHT", new FlightDeckPage(telemetry));
        AddTab(tabs, "SENSORS", new SensorsPage(telemetry));
        AddTab(tabs, "PROPULSION", new PropulsionPage(telemetry));
        AddTab(tabs, "COMPUTE", new ComputePage(telemetry));
        AddTab(tabs, "MISSION", new MissionPage(telemetry));
        AddTab(tabs, "RECORDER", new RecorderPage(telemetry));
        Items.Add(tabs);
        Shell.BackgroundColor = Color.FromArgb("#101B2A");
        Shell.ForegroundColor = Color.FromArgb("#E8F0F8");
        Shell.TabBarBackgroundColor = Color.FromArgb("#101B2A");
        Shell.TabBarForegroundColor = Color.FromArgb("#4CC9A6");
        Shell.TabBarUnselectedColor = Color.FromArgb("#91A5BA");
    }
    private static void AddTab(TabBar tabs, string title, Page page)
    {
        var tab = new Tab { Title = title };
        tab.Items.Add(new ShellContent { Title = title, Content = page });
        tabs.Items.Add(tab);
    }
}