using Microsoft.Extensions.DependencyInjection;

namespace Fscp.ControlStation;

public partial class App : Application
{
    public App(IServiceProvider services, StartupDiagnosticsService diagnostics)
    {
        diagnostics.RecordCheckpoint("App constructor entered");
        Exception? xamlException = null;
        try
        {
            InitializeComponent();
            diagnostics.RecordCheckpoint("Application XAML initialization completed");
        }
        catch (Exception exception)
        {
            xamlException = exception;
            diagnostics.RecordException("Application XAML initialization", exception);
            try { CrashDiagnostics.Record(exception, "Application XAML initialization"); } catch { }
        }

        MainPage = CreateStartupProbe(services, diagnostics, xamlException);
        diagnostics.RecordCheckpoint("Startup probe page constructed");
    }

    private static ContentPage CreateStartupProbe(IServiceProvider services,
        StartupDiagnosticsService diagnostics, Exception? xamlException)
    {
        var status = new Label
        {
            Text = xamlException is null
                ? "Android and .NET MAUI started successfully. The full control station has not been loaded yet."
                : $"Application XAML initialization failed: {xamlException}",
            TextColor = Colors.White,
            FontSize = 15
        };

        var launch = new Button
        {
            Text = "OPEN FLIGHT CONTROL STATION",
            BackgroundColor = Color.FromArgb("#4CC9A6"),
            TextColor = Color.FromArgb("#07131D"),
            FontAttributes = FontAttributes.Bold
        };
        launch.Clicked += (_, _) =>
        {
            launch.IsEnabled = false;
            status.Text = "Loading control station…";
            diagnostics.RecordCheckpoint("User requested full control station");
            try
            {
                var shell = services.GetRequiredService<AppShell>();
                diagnostics.RecordCheckpoint("AppShell resolved successfully");
                MainThread.BeginInvokeOnMainThread(() => Current!.MainPage = shell);
            }
            catch (Exception exception)
            {
                diagnostics.RecordException("Create full AppShell from startup probe", exception);
                try { CrashDiagnostics.Record(exception, "Create full AppShell from startup probe"); } catch { }
                status.Text = $"CONTROL STATION STARTUP FAILED\n\n{exception}";
                launch.Text = "CONTROL STATION FAILED";
                launch.IsEnabled = true;
            }
        };

        var page = new ContentPage
        {
            Title = "FSCP Startup Check",
            BackgroundColor = Color.FromArgb("#0B1220"),
            Content = new VerticalStackLayout
            {
                Padding = 24,
                Spacing = 20,
                VerticalOptions = LayoutOptions.Center,
                Children =
                {
                    new Label
                    {
                        Text = "FSCP STARTUP DIAGNOSTIC",
                        FontSize = 22,
                        FontAttributes = FontAttributes.Bold,
                        TextColor = Colors.White
                    },
                    status,
                    launch
                }
            }
        };
        page.Loaded += (_, _) =>
        {
            diagnostics.RecordCheckpoint("Startup probe page Loaded");
            diagnostics.MarkLaunchCompleted();
        };
        return page;
    }
}
