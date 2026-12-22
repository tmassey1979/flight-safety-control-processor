using System.Diagnostics;
using System.Runtime.InteropServices;
using Avalonia;
using Fscp.ControlStation;
using Fscp.ControlStation.Services;

namespace Fscp.ControlStation.Desktop;

/// <summary>Windows and Linux app. On a Raspberry Pi without a desktop, "--drm" draws straight to the screen.</summary>
internal static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        var device = new DesktopDevice();
        App.Device = device;
        CrashDiagnostics.Start(device.DataFolder, device.Description);
        var app = BuildAvaloniaApp();
        return args.Contains("--drm") ? app.StartLinuxDrm(args, card: null, scaling: 1.0) : app.StartWithClassicDesktopLifetime(args);
    }

    public static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<App>().UsePlatformDetect().WithInterFont().LogToTrace();
}

internal sealed class DesktopDevice : IDevice
{
    public string DataFolder { get; } = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData, Environment.SpecialFolderOption.Create), "FscpControlStation");
    public string Description { get; } = $"app {typeof(Program).Assembly.GetName().Version}, {RuntimeInformation.OSDescription} {RuntimeInformation.OSArchitecture}";
    public IDeviceSensors Sensors { get; } = new NoDeviceSensors();
    public void KeepScreenOn(bool on) { } // Left to the system's own power settings.
    public Task OpenFileAsync(string path)
    {
        using var viewer = Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
        return Task.CompletedTask;
    }
}
