using Microsoft.Extensions.DependencyInjection;

namespace Fscp.ControlStation;

public partial class App : Application
{
    public App(IServiceProvider services)
    {
        try
        {
            // XAML/resource initialization can throw before the application has a MainPage.
            // Keep it inside the startup guard so a resource failure is recorded rather
            // than terminating immediately after the Android splash screen.
            InitializeComponent();
            MainPage = services.GetRequiredService<AppShell>();
        }
        catch (Exception exception)
        {
            try
            {
                CrashDiagnostics.Record(exception, "Application constructor / XAML initialization");
            }
            catch
            {
                // Diagnostics must never replace the original startup exception.
            }

            MainPage = CrashDiagnostics.CreateErrorPage(exception, "Application constructor / XAML initialization");
        }
    }
}
