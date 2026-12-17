using Fscp.ControlStation.Services;

namespace Fscp.ControlStation;

public static class MauiProgram
{
    public static MauiApp CreateMauiApp()
    {
        var diagnostics = new StartupDiagnosticsService();
        diagnostics.BeginLaunch();
        diagnostics.RecordCheckpoint("MauiProgram.CreateMauiApp entered");

        AppDomain.CurrentDomain.UnhandledException += (_, args) =>
            diagnostics.RecordException("AppDomain unhandled exception", args.ExceptionObject as Exception);
        TaskScheduler.UnobservedTaskException += (_, args) =>
        {
            diagnostics.RecordException("Unobserved background task exception", args.Exception);
            args.SetObserved();
        };
#if ANDROID
        Android.Runtime.AndroidEnvironment.UnhandledExceptionRaiser += (_, args) =>
            diagnostics.RecordException("Android unhandled exception", args.Exception);
#endif

        try
        {
            diagnostics.RecordCheckpoint("MauiApp.CreateBuilder starting");
            var builder = MauiApp.CreateBuilder();
            builder.UseMauiApp<App>();
            builder.Services.AddSingleton(diagnostics);
            builder.Services.AddSingleton<SimulationTelemetryService>();
            builder.Services.AddSingleton<AppShell>();
            diagnostics.RecordCheckpoint("MauiApp builder configured; Build starting");
            var app = builder.Build();
            diagnostics.RecordCheckpoint("MauiProgram.Build completed");
            return app;
        }
        catch (Exception exception)
        {
            diagnostics.RecordException("MauiProgram.CreateMauiApp failed", exception);
            CrashDiagnostics.Record(exception, "CreateMauiApp");
            throw;
        }
    }
}
