using Microsoft.Maui.ApplicationModel;
using Microsoft.Maui.Devices;
using Microsoft.Maui.Devices.Sensors;

namespace Fscp.ControlStation.Services;

/// <summary>
/// Reads the host phone's own sensors (orientation, GPS, barometer, battery) so the control station
/// can display live measured values instead of synthetic ones. Read-only: nothing is actuated.
/// </summary>
public sealed class PhoneSensorService : IDeviceSensors
{
    private const double SeaLevelHectopascals = 1013.25;
    private readonly object _gate = new();
    private double? _roll, _pitch, _heading, _gpsAltitude, _speed, _pressureAltitude, _latitude, _longitude;
    private DateTimeOffset? _orientationAt, _locationAt;
    private string _status = "Phone sensors not started";
    private bool _started;
    private volatile bool _holdUpright = true;

    /// <summary>
    /// True (default): phone held upright in portrait, screen facing the user. The back of the phone is the
    /// nose, and roll is twisting the phone like a steering wheel. False: phone lying flat, screen up, top edge
    /// as the nose.
    /// </summary>
    public bool HoldUpright { get => _holdUpright; set => _holdUpright = value; }

    public bool Available => true;

    public DeviceReading Current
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
                return new DeviceReading(_roll, _pitch, _heading, _orientationAt, _gpsAltitude, _speed, _locationAt,
                    _pressureAltitude, battery, _status) { Latitude = _latitude, Longitude = _longitude };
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
        var (roll, pitch, heading) = DeviceOrientation.ToAircraftAngles(e.Reading.Orientation, _holdUpright);
        lock (_gate) { _roll = roll; _pitch = pitch; _heading = heading; _orientationAt = DateTimeOffset.UtcNow; }
    }

    private void OnPressure(object? sender, BarometerChangedEventArgs e)
    {
        // International standard atmosphere approximation; absolute value depends on local weather.
        var altitude = 44330 * (1 - Math.Pow(e.Reading.PressureInHectopascals / SeaLevelHectopascals, 1 / 5.255));
        lock (_gate) _pressureAltitude = altitude;
    }

    private void OnLocation(object? sender, GeolocationLocationChangedEventArgs e)
    {
        var location = e.Location;
        lock (_gate)
        {
            if (location.Altitude is { } altitude) _gpsAltitude = altitude;
            _speed = location.Speed is { } speed && speed >= 0 ? speed : 0;
            _latitude = location.Latitude; _longitude = location.Longitude;
            _locationAt = DateTimeOffset.UtcNow;
        }
    }
}
