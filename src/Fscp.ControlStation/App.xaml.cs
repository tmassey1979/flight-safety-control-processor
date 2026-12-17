using Microsoft.Extensions.DependencyInjection;

namespace Fscp.ControlStation;

public partial class App : Application
{
    public App(IServiceProvider services)
    {
        Exception? xamlException = null;
        try
        {
            InitializeComponent();
        }
        catch (Exception exception)
        {
            xamlException = exception;
            try { CrashDiagnostics.Record(exception, "Application XAML initialization"); } catch { }
        }

        // Start with a deliberately tiny page. This separates Android/MAUI startup from
        // construction of the full Shell and its eight feature pages.
        MainPage = CreateStartupProbe(services, xamlException);
    }

    private static ContentPage CreateStartupProbe(IServiceProvider services, Exception? xamlException)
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
            try
            {
                var shell = services.GetRequiredService<AppShell>();
                MainThread.BeginInvokeOnMainThread(() => Current!.MainPage = shell);
            }
            catch (Exception exception)
            {
                try { CrashDiagnostics.Record(exception, "Create full AppShell from startup probe"); } catch { }
                status.Text = $"CONTROL STATION STARTUP FAILED\n\n{exception}";
                launch.Text = "CONTROL STATION FAILED";
            }
        };

        return new ContentPage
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
    }
}
