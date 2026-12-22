using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Markup.Xaml;
using Avalonia.Threading;
using Fscp.ControlStation.Services;
using Fscp.ControlStation.Views;
using Fscp.FlightLimits;
using Fscp.Terrain;

namespace Fscp.ControlStation;

public sealed partial class App : Application
{
    /// <summary>Set by the app project before Avalonia starts.</summary>
    public static IDevice Device { get; set; } = null!;

    private SimulationTelemetryService? _telemetry;
    private ChipEmulatorService? _chip;
    private AltitudeLimitStore? _limits;
    private TerrainStore? _terrain;

    public override void Initialize() => AvaloniaXamlLoader.Load(this);

    public override void OnFrameworkInitializationCompleted()
    {
        switch (ApplicationLifetime)
        {
            case IClassicDesktopStyleApplicationLifetime desktop:
                desktop.MainWindow = new Window { Title = "FSCP Control Station", Width = 1024, Height = 600, Content = CreateMainView() };
                break;
            // Android can recreate its activity while the services keep running, so it asks for a new view each time.
            case IActivityApplicationLifetime activity:
                activity.MainViewFactory = CreateMainView;
                break;
            case ISingleViewApplicationLifetime single:
                single.MainView = CreateMainView();
                break;
        }
        base.OnFrameworkInitializationCompleted();
    }

    public Control CreateMainView()
    {
        try
        {
            _telemetry ??= new SimulationTelemetryService(Device.Sensors, Device.DataFolder);
            _chip ??= new ChipEmulatorService();
            _limits ??= new AltitudeLimitStore(Path.Combine(Device.DataFolder, "flight-limits"));
            _terrain ??= new TerrainStore(Path.Combine(Device.DataFolder, "terrain"));
            var view = new MainView(_telemetry, _chip, _limits, _terrain);
            // Start sensors once the screen exists so the location permission prompt can be shown.
            view.Loaded += (_, _) => Dispatcher.UIThread.Post(async () => await Device.Sensors.StartAsync());
            return view;
        }
        catch (Exception ex)
        {
            CrashDiagnostics.Record(ex, "Startup");
            return new StartupErrorView();
        }
    }
}
