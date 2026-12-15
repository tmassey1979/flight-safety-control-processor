using Fscp.ControlStation.Services;

namespace Fscp.ControlStation;

public static class MauiProgram
{
    public static MauiApp CreateMauiApp()
    {
        AppDomain.CurrentDomain.UnhandledException += (_, args) =>
        {
            if (args.ExceptionObject is Exception exception)
                CrashDiagnostics.Record(exception, "Unhandled AppDomain exception");
        };

        TaskScheduler.UnobservedTaskException += (_, args) =>
        {
            CrashDiagnostics.Record(args.Exception, "Unobserved task exception");
        };

        var builder = MauiApp.CreateBuilder();
        builder.UseMauiApp<App>();
        builder.Services.AddSingleton<SimulationTelemetryService>();
        return builder.Build();
    }
}
