using Microsoft.Extensions.DependencyInjection;

namespace Fscp.ControlStation;

public partial class App : Application
{
    public App(IServiceProvider services)
    {
        try
        {
            InitializeComponent();

            // Surface a report from a crash in the previous run before starting the app again.
            if (CrashDiagnostics.HasSavedReport)
            {
                MainPage = CrashDiagnostics.CreateSavedReportPage();
                return;
            }

            var telemetry = services.GetRequiredService<Services.SimulationTelemetryService>();
            MainPage = new AppShell(telemetry);
        }
        catch (Exception exception)
        {
            MainPage = CrashDiagnostics.CreateErrorPage(exception, "Application startup");
        }
    }
}
