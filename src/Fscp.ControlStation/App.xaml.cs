namespace Fscp.ControlStation;

public partial class App : Application
{
    public App()
    {
        try
        {
            InitializeComponent();
            var telemetry = new Services.SimulationTelemetryService();
            MainPage = new AppShell(telemetry);
        }
        catch (Exception exception)
        {
            MainPage = CrashDiagnostics.CreateErrorPage(exception, "Application startup");
        }
    }
}
