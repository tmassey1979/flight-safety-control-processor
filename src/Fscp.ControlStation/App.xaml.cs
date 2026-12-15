using Microsoft.Extensions.DependencyInjection;

namespace Fscp.ControlStation;

public partial class App : Application
{
    public App(IServiceProvider services)
    {
        try
        {
            InitializeComponent();
            var telemetry = services.GetRequiredService<Services.SimulationTelemetryService>();
            MainPage = new AppShell(telemetry);
        }
        catch (Exception exception)
        {
            MainPage = CrashDiagnostics.CreateErrorPage(exception, "Application startup");
        }
    }
}
