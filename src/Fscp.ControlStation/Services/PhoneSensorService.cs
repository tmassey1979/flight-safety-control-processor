using System.Numerics;
using Microsoft.Maui.ApplicationModel;
using Microsoft.Maui.Devices;
using Microsoft.Maui.Devices.Sensors;

namespace Fscp.ControlStation.Services;

/// <summary>
/// Reads the host phone's own sensors (orientation, GPS, barometer, battery) so the control station
/// can display live measured values instead of synthetic ones. Read-only: nothing is actuated.
/// </summary>
public sealed class PhoneSensorService
{
    /// <summary>Latest phone readings. A null field means that source has not produced a value yet.</summary>
    public sealed record Reading(
        double? RollDegrees, double? PitchDegrees, double? HeadingDegrees, DateTimeOffset? OrientationAt,
        double? GpsAltitudeMeters, double? GroundSpeedMetersPerSecond, DateTimeOffset? LocationAt,
        double? PressureAltitudeMeters, DateTimeOffset? PressureAt,
        double? BatteryPercent, string Status);

    private const double SeaLevelHectopascals = 1013.25;
    private readonly object _gate = new();
    private double? _roll, _pitch, _heading, _gpsAltitude, _speed, _pressureAltitude;
    private DateTimeOffset? _orientationAt, _locationAt, _pressureAt;
    private string _status = "Phone sensors not started";
    private bool _started;
    private volatile bool _holdUpright = true;

    /// <summary>
    /// True (default): phone held upright in portrait, screen facing the user. The back of the phone is the
    /// nose, and roll is twisting the phone like a steering wheel. False: phone lying flat, screen up, top edge
    /// as the nose.
    /// </summary>
    public bool HoldUpright { get => _holdUpright; set => _holdUpright = value; }

    public Reading Current
    {
        get
        {
            lock (_gate)
            {
                double? battery = null;
                try
                {
                    var level = Battery.Default.ChargeLevel;
                    if (level >= 0) battery = level * 100;
                }
                catch
                {
                    // Battery info unavailable on this platform.
                }
                return new Reading(_roll, _pitch, _heading, _orientationAt, _gpsAltitude, _speed, _locationAt,
                    _pressureAltitude, _pressureAt, battery, _status);
            }
        }
    }

    /// <summary>Starts every supported sensor. Must run on the UI thread so the location prompt can show.</summary>
    public async Task StartAsync()
    {
        if (_started) return;
        _started = true;
        var notes = new List<string>();

        try
        {
            if (OrientationSensor.Default.IsSupported)
            {
                OrientationSensor.Default.ReadingChanged += OnOrientation;
                OrientationSensor.Default.Start(SensorSpeed.UI);
                notes.Add("orientation on");
            }
            else notes.Add("no orientation sensor");
        }
        catch (Exception ex) { notes.Add($"orientation failed: {ex.Message}"); }

        try
        {
            if (Barometer.Default.IsSupported)
            {
                Barometer.Default.ReadingChanged += OnPressure;
                Barometer.Default.Start(SensorSpeed.UI);
                notes.Add("barometer on");
            }
            else notes.Add("no barometer");
        }
        catch (Exception ex) { notes.Add($"barometer failed: {ex.Message}"); }

        try
        {
            var permission = await Permissions.RequestAsync<Permissions.LocationWhenInUse>();
            if (permission == PermissionStatus.Granted)
            {
                Geolocation.Default.LocationChanged += OnLocation;
                await Geolocation.Default.StartListeningForegroundAsync(
                    new GeolocationListeningRequest(GeolocationAccuracy.Best, TimeSpan.FromSeconds(1)));
                notes.Add("GPS on");
            }
            else notes.Add("location permission denied");
        }
        catch (Exception ex) { notes.Add($"GPS failed: {ex.Message}"); }

        lock (_gate) _status = string.Join(" • ", notes);
    }

    private void OnOrientation(object? sender, OrientationSensorChangedEventArgs e)
    {
        var (roll, pitch, heading) = ToAircraftAngles(e.Reading.Orientation, _holdUpright);
        lock (_gate) { _roll = roll; _pitch = pitch; _heading = heading; _orientationAt = DateTimeOffset.UtcNow; }
    }

    private void OnPressure(object? sender, BarometerChangedEventArgs e)
    {
        // International standard atmosphere approximation; absolute value depends on local weather.
        var altitude = 44330 * (1 - Math.Pow(e.Reading.PressureInHectopascals / SeaLevelHectopascals, 1 / 5.255));
        lock (_gate) { _pressureAltitude = altitude; _pressureAt = DateTimeOffset.UtcNow; }
    }

    private void OnLocation(object? sender, GeolocationLocationChangedEventArgs e)
    {
        var location = e.Location;
        lock (_gate)
        {
            if (location.Altitude is { } altitude) _gpsAltitude = altitude;
            _speed = location.Speed is { } speed && speed >= 0 ? speed : 0;
            _locationAt = DateTimeOffset.UtcNow;
        }
    }

    /// <summary>
    /// Converts the device-to-world quaternion (world: x east, y north, z up) into aircraft-style angles.
    /// Roll is positive right-wing-down, pitch positive nose-up, heading is degrees from magnetic north.
    /// Flat: nose = device +Y (top edge), right wing = +X, up = +Z (screen).
    /// Upright: nose = device -Z (out of the back), right wing = +X, up = +Y (top edge).
    /// Each angle is taken from the elevation of the body axes, so neither hold has a singularity in normal use.
    /// </summary>
    internal static (double Roll, double Pitch, double Heading) ToAircraftAngles(Quaternion q, bool upright)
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
