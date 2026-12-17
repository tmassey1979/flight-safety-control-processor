using Microsoft.Extensions.DependencyInjection;

namespace Fscp.ControlStation;

public partial class App : Application
{
    public App(IServiceProvider services)
    {
        InitializeComponent();
        try
        {
            MainPage = services.GetRequiredService<AppShell>();
        }
        catch (Exception exception)
        {
            MainPage = CrashDiagnostics.CreateErrorPage(exception, "Resolve application shell during startup");
        }
    }
}
