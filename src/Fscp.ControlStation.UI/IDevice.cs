using Fscp.ControlStation.Services;

namespace Fscp.ControlStation;

/// <summary>What the shared screens need from the device they run on. Each app project supplies one.</summary>
public interface IDevice
{
    /// <summary>Private folder for settings, exports and crash reports.</summary>
    string DataFolder { get; }
    /// <summary>One line naming the app version, device and operating system, for crash reports.</summary>
    string Description { get; }
    IDeviceSensors Sensors { get; }
    void KeepScreenOn(bool on);
    /// <summary>Opens a saved file in the device's own viewer.</summary>
    Task OpenFileAsync(string path);
}
