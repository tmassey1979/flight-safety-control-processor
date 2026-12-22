using System.Numerics;

namespace Fscp.ControlStation.Services;

/// <summary>Latest readings from the host device. A null field means that source has not produced a value yet.</summary>
public sealed record DeviceReading(
    double? RollDegrees, double? PitchDegrees, double? HeadingDegrees, DateTimeOffset? OrientationAt,
    double? GpsAltitudeMeters, double? GroundSpeedMetersPerSecond, DateTimeOffset? LocationAt,
    double? PressureAltitudeMeters, double? BatteryPercent, string Status)
{
    /// <summary>Where the device is, in degrees. Used to choose the ground data to download; not recorded or exported.</summary>
    public double? Latitude { get; init; }
    public double? Longitude { get; init; }
}

/// <summary>The host device's own sensors. Only the phone has them; other devices use <see cref="NoDeviceSensors"/>.</summary>
public interface IDeviceSensors
{
    bool Available { get; }
    /// <summary>True: held upright, screen facing the user. False: lying flat, screen up, top edge as the nose.</summary>
    bool HoldUpright { get; set; }
    DeviceReading Current { get; }
    Task StartAsync();
}

public sealed class NoDeviceSensors : IDeviceSensors
{
    public bool Available => false;
    public bool HoldUpright { get; set; } = true;
    public DeviceReading Current { get; } = new(null, null, null, null, null, null, null, null, null, "This device has no phone sensors");
    public Task StartAsync() => Task.CompletedTask;
}

public static class DeviceOrientation
{
    /// <summary>
    /// Converts the device-to-world quaternion (world: x east, y north, z up) into aircraft-style angles.
    /// Roll is positive right-wing-down, pitch positive nose-up, heading is degrees from magnetic north.
    /// Flat: nose = device +Y (top edge), right wing = +X, up = +Z (screen).
    /// Upright: nose = device -Z (out of the back), right wing = +X, up = +Y (top edge).
    /// Each angle is taken from the elevation of the body axes, so neither hold has a singularity in normal use.
    /// </summary>
    public static (double Roll, double Pitch, double Heading) ToAircraftAngles(Quaternion q, bool upright)
    {
        double w = q.W, x = q.X, y = q.Y, z = q.Z;
        // Rotation matrix columns are the device axes expressed in world coordinates.
        var r00 = 1 - 2 * (y * y + z * z); var r01 = 2 * (x * y - z * w); var r02 = 2 * (x * z + y * w);
        var r10 = 2 * (x * y + z * w); var r11 = 1 - 2 * (x * x + z * z); var r12 = 2 * (y * z - x * w);
        var r20 = 2 * (x * z - y * w); var r21 = 2 * (y * z + x * w); var r22 = 1 - 2 * (x * x + y * y);

        // Body axes in world coordinates (east, north, up).
        var right = (E: r00, N: r10, U: r20);
        var (nose, up) = upright
            ? ((E: -r02, N: -r12, U: -r22), (E: r01, N: r11, U: r21))
            : ((E: r01, N: r11, U: r21), (E: r02, N: r12, U: r22));

        const double deg = 180 / Math.PI;
        var pitch = Math.Asin(Math.Clamp(nose.U, -1, 1)) * deg;
        var roll = Math.Atan2(-right.U, up.U) * deg;
        var heading = (Math.Atan2(nose.E, nose.N) * deg + 360) % 360;
        return (roll, pitch, heading);
    }
}
