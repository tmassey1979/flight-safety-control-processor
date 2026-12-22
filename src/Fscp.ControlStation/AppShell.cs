using Fscp.ControlStation.Services;
using Fscp.ControlStation.Views;
using Fscp.FlightLimits;
namespace Fscp.ControlStation;
public sealed class AppShell : Shell
{
    public AppShell(SimulationTelemetryService telemetry, ChipEmulatorService chip, AltitudeLimitStore limits)
    {
        FlyoutBehavior = FlyoutBehavior.Disabled;
        var tabs = new TabBar();
        AddTab(tabs, "FLIGHT", new FlightDeckPage(telemetry, limits));
        AddTab(tabs, "WAIVER", new WaiverPage(limits));
        AddTab(tabs, "3D VIEW", new Aircraft3DPage(telemetry));
        AddTab(tabs, "SENSORS", new SensorsPage(telemetry));
        AddTab(tabs, "PROPULSION", new PropulsionPage(telemetry));
        AddTab(tabs, "COMPUTE", new ComputePage(telemetry));
        AddTab(tabs, "CHIP", new ChipPage(chip));
        AddTab(tabs, "MISSION", new MissionPage(telemetry, limits));
        AddTab(tabs, "RECORDER", new RecorderPage(telemetry));
        Items.Add(tabs);
        BackgroundColor = Color.FromArgb("#101B2A");
        Shell.SetForegroundColor(this, Color.FromArgb("#E8F0F8"));
        Shell.SetTabBarBackgroundColor(this, Color.FromArgb("#101B2A"));
        Shell.SetTabBarForegroundColor(this, Color.FromArgb("#4CC9A6"));
        Shell.SetTabBarUnselectedColor(this, Color.FromArgb("#91A5BA"));
    }
    private static void AddTab(TabBar tabs, string title, Page page)
    {
        var tab = new Tab { Title = title };
        tab.Items.Add(new ShellContent { Title = title, Content = page });
        tabs.Items.Add(tab);
    }
}