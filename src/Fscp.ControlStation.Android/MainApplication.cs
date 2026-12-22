using Android.App;
using Android.Runtime;
using Avalonia;
using Avalonia.Android;
using Fscp.ControlStation.Services;
using Microsoft.Maui.ApplicationModel;
using Microsoft.Maui.Devices;
using Microsoft.Maui.Storage;
// Phone sensor telemetry: GPS altitude/speed and battery level.
[assembly: UsesPermission(Android.Manifest.Permission.AccessCoarseLocation)]
[assembly: UsesPermission(Android.Manifest.Permission.AccessFineLocation)]
[assembly: UsesPermission(Android.Manifest.Permission.BatteryStats)]
// Ground elevation download.
[assembly: UsesPermission(Android.Manifest.Permission.Internet)]
[assembly: UsesFeature("android.hardware.location", Required = false)]
[assembly: UsesFeature("android.hardware.location.gps", Required = false)]
[assembly: UsesFeature("android.hardware.sensor.barometer", Required = false)]
namespace Fscp.ControlStation.Droid;

[Android.App.Application]
public class MainApplication(nint handle, JniHandleOwnership transfer) : AvaloniaAndroidApplication<App>(handle, transfer)
{
    public override void OnCreate()
    {
        var device = new PhoneDevice();
        App.Device = device;
        CrashDiagnostics.Start(device.DataFolder, device.Description);
        AndroidEnvironment.UnhandledExceptionRaiser += (_, e) => CrashDiagnostics.Record(e.Exception, "Android");
        base.OnCreate();
    }

    protected override AppBuilder CustomizeAppBuilder(AppBuilder builder) => base.CustomizeAppBuilder(builder).WithInterFont();
}

internal sealed class PhoneDevice : IDevice
{
    public string DataFolder => FileSystem.AppDataDirectory;
    public string Description => $"app {AppInfo.VersionString} ({AppInfo.BuildString}), {DeviceInfo.Manufacturer} {DeviceInfo.Model}, Android {DeviceInfo.VersionString}";
    public IDeviceSensors Sensors { get; } = new PhoneSensorService();
    public void KeepScreenOn(bool on) => DeviceDisplay.Current.KeepScreenOn = on;
    public Task OpenFileAsync(string path) => Launcher.Default.OpenAsync(new OpenFileRequest("FAA waiver", new ReadOnlyFile(path)));
}
