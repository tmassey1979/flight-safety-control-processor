using Fscp.ControlStation.Services;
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
        builder.Services.AddSingleton<AppShell>();
        return builder.Build();
    }
}