using Fscp.ControlStation.Services;

namespace Fscp.ControlStation;

public static class MauiProgram
{
    public static MauiApp CreateMauiApp()
    {
        AppDomain.CurrentDomain.UnhandledException += (_, args) =>
        {
            if (args.ExceptionObject is Exception exception)
                CrashDiagnostics.Record(exception, "AppDomain unhandled exception");
        };

        TaskScheduler.UnobservedTaskException += (_, args) =>
        {
            CrashDiagnostics.Record(args.Exception, "Unobserved background task exception");
            args.SetObserved();
        };

#if ANDROID
        Android.Runtime.AndroidEnvironment.UnhandledExceptionRaiser += (_, args) =>
        {
            CrashDiagnostics.Record(args.Exception, "Android unhandled exception");
        };
#endif

        try
        {
            var builder = MauiApp.CreateBuilder();
            builder.UseMauiApp<App>();
            builder.Services.AddSingleton<SimulationTelemetryService>();
            builder.Services.AddSingleton<AppShell>();
            return builder.Build();
        }
        catch (Exception exception)
        {
            CrashDiagnostics.Record(exception, "CreateMauiApp");
            throw;
        }
    }
}
