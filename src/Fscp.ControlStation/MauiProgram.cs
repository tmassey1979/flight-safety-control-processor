using Fscp.ControlStation.Services;
using Fscp.FlightLimits;
namespace Fscp.ControlStation;
public static class MauiProgram
{
    public static MauiApp CreateMauiApp()
    {
        var builder = MauiApp.CreateBuilder();
        builder.UseMauiApp<App>();
        builder.Services.AddSingleton<PhoneSensorService>();
        builder.Services.AddSingleton<SimulationTelemetryService>();
        builder.Services.AddSingleton<ChipEmulatorService>();
        builder.Services.AddSingleton(_ => new AltitudeLimitStore(Path.Combine(FileSystem.AppDataDirectory, "flight-limits")));
        builder.Services.AddSingleton<AppShell>();
        return builder.Build();
    }
}