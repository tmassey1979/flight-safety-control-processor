using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Fscp.ControlStation.Services;
using Fscp.FlightLimits;
using Fscp.Terrain;
using static Fscp.ControlStation.Views.Ui;

namespace Fscp.ControlStation.Views;

/// <summary>
/// GROUND tab: downloads bare-ground heights for a flying area, keeps them for use with no signal, and shows what the
/// 400 ft limit and the tree clearance come to at a place. Built once, so typing is never interrupted.
/// </summary>
public sealed class GroundPage : UserControl
{
    private const double MetersPerMile = 1609.344;
    /// <summary>The flight controller's standard geofence.</summary>
    private const double CheckRadiusMeters = 100;

    private readonly TerrainStore _store;
    private readonly AltitudeLimitStore _limits;
    private readonly IDeviceSensors _sensors;
    private readonly UsgsElevation _usgs;
    private readonly StackPanel _saved = new() { Spacing = 10 };
    private readonly StackPanel _result = new() { Spacing = 10 };
    private readonly TextBox _latitude = Input("Such as 39.0000");
    private readonly TextBox _longitude = Input("Such as -98.0000 (west is minus)");
    private readonly TextBox _name = Input("Such as North field");
    private readonly TextBox _radius = Input("Miles", "1");
    private readonly TextBox _clearance = Input("Metres");
    private readonly TextBlock _progress = Muted("");

    public GroundPage(TerrainStore store, AltitudeLimitStore limits, IDeviceSensors sensors, UsgsElevation usgs)
    {
        _store = store; _limits = limits; _sensors = sensors; _usgs = usgs; Background = PageFill;
        _clearance.Text = store.ClearanceMeters.ToString(CultureInfo.CurrentCulture);

        var place = Card("Place", Field("Latitude", _latitude), Field("Longitude", _longitude));
        if (sensors.Available) ((StackPanel)place.Child!).Children.Add(Button("USE MY LOCATION", UseLocationAsync));
        var form = Column(12,
            Header("GROUND HEIGHT", "Ground data"),
            place,
            Card("Download for flying with no signal", Field("Name", _name), Field("Distance around the place, in miles", _radius),
                Button("DOWNLOAD", DownloadAsync, Green), _progress),
            Card("Check this place as a takeoff point", Button("CHECK", CheckAsync, Teal), _result),
            Card("Clearance above the ground", Field("Metres (30 m is about 98 ft)", _clearance), Button("SET CLEARANCE", SetClearanceAsync),
                Muted("For missions, \"fly here\" and the trip home, not for takeoff, landing or flying by stick. It leaves room for trees, but some trees are taller than 30 m. It does not raise the altitude limit.")),
            Card("Saved areas", _saved),
            Muted("The map shows bare ground only: no trees, buildings, towers or wires. It does not replace the obstacle sensors or looking around. This app is not connected to an aircraft yet and has no planned route to check."),
            Muted(UsgsElevation.Credit + ". Downloading tells the USGS server which map blocks you asked for."));
        form.Margin = new Thickness(16, 14);
        Content = new ScrollViewer { Content = form };
        ShowSaved();
    }

    private void ShowSaved()
    {
        _saved.Children.Clear();
        var areas = _store.List();
        if (areas.Count == 0) _saved.Children.Add(Muted("None yet. Download an area before you go where there is no signal."));
        foreach (var a in areas)
            _saved.Children.Add(Row("*,Auto",
                Column(2, Text(a.Name, 14, bold: true), Muted($"{a.RadiusMeters / MetersPerMile:0.#} mi around {a.Center.Latitude:0.0000}, {a.Center.Longitude:0.0000}"),
                    Muted($"{a.FileBytes / 1e6:0.0} MB, map updated {a.SourceDate:MMM d, yyyy}")),
                Button("DELETE", () => DeleteAsync(a), Red)));
    }

    private async Task UseLocationAsync()
    {
        var now = _sensors.Current;
        if (now is not { Latitude: { } lat, Longitude: { } lon, LocationAt: { } at } || DateTimeOffset.UtcNow - at > TimeSpan.FromMinutes(1))
        {
            await AlertAsync("No location yet", "Wait for GPS, or type the latitude and longitude.");
            return;
        }
        _latitude.Text = lat.ToString("0.00000", CultureInfo.CurrentCulture); _longitude.Text = lon.ToString("0.00000", CultureInfo.CurrentCulture);
    }

    private async Task DownloadAsync()
    {
        if (await PlaceAsync() is not { } place) return;
        if (Number(_radius) is not { } miles || miles * MetersPerMile is not (>= UsgsElevation.MinRadiusMeters and <= UsgsElevation.MaxRadiusMeters))
        {
            await AlertAsync("Not downloaded", "Enter a distance from 0.2 to 6 miles.");
            return;
        }
        var name = _name.Text?.Trim() is { Length: > 0 } typed ? typed : $"Area of {DateTime.Now:MMM d, h:mm tt}";
        try
        {
            _progress.Text = "Finding the map...";
            var area = await _usgs.DownloadAsync(name, place, miles * MetersPerMile, new Progress<double>(p => { if (p < 1) _progress.Text = $"Downloading, {p:P0}"; }));
            _store.Save(area);
            await Task.Yield();
            _progress.Text = area.MissingShare > 0 ? $"Saved, but {area.MissingShare:P0} of the area has no ground data." : "Saved on this device.";
            ShowSaved();
        }
        catch (HttpRequestException) { _progress.Text = ""; await AlertAsync("Not downloaded", "Could not reach the USGS map server. Check the connection and try again."); }
        catch { _progress.Text = "Not downloaded."; throw; }
    }

    private async Task CheckAsync()
    {
        _result.Children.Clear();
        if (await PlaceAsync() is not { } place) return;
        if (_store.Covering(place) is not { } area || area.GroundAt(place) is not { } ground
            || TerrainTable.Build(area, place, CheckRadiusMeters + TerrainRules.CeilingLookMeters + 10, _store.ClearanceMeters) is not { } table
            || TerrainRules.BandAround(table, place, CheckRadiusMeters, AltitudeLimit.ToMeters(_limits.MaxFeet)) is not { } band)
        {
            _result.Children.Add(Text("No ground data here", 16, Warning, true));
            _result.Children.Add(Muted("Download an area that covers this place and at least 160 m around it. Without it, heights can only be measured from the takeoff point."));
            return;
        }
        _result.Children.Add(Metrics(("Ground height", Feet(ground)), ("Your limit", $"{_limits.MaxFeet:N0} ft"),
            ("Fly no lower than", Feet(band.Floor, Math.Ceiling)), ("Fly no higher than", Feet(band.Ceiling, Math.Floor))));
        if (!band.IsUsable) _result.Children.Add(Text("The ground is too uneven here for one safe height.", 14, Warning, true));
        _result.Children.Add(Muted($"Heights to fly are above the takeoff point, and hold anywhere within {CheckRadiusMeters / AltitudeLimit.MetersPerFoot:0} ft of it. The highest one includes a {TerrainRules.CeilingMarginMeters} m margin for map error."));
    }

    private async Task SetClearanceAsync()
    {
        if (!int.TryParse(_clearance.Text, NumberStyles.None, CultureInfo.CurrentCulture, out var m) || !_store.TrySetClearance(m))
            await AlertAsync("Not changed", $"Enter a whole number from {TerrainRules.MinClearanceMeters} to {TerrainRules.MaxClearanceMeters} metres.");
        _clearance.Text = _store.ClearanceMeters.ToString(CultureInfo.CurrentCulture);
        _result.Children.Clear(); // it was worked out with the old value
    }

    private async Task DeleteAsync(TerrainAreaInfo area)
    {
        if (MainView.Of(this) is not { } host || !await host.AskAsync("Delete ground data?", $"{area.Name} will have to be downloaded again.", "Delete", "Keep")) return;
        _store.Delete(area.Id);
        _result.Children.Clear();
        ShowSaved();
    }

    private async Task<GeoPoint?> PlaceAsync()
    {
        if (Number(_latitude) is { } lat && Number(_longitude) is { } lon && new GeoPoint(lat, lon) is { IsValid: true } place) return place;
        await AlertAsync("Where?", "Enter the latitude and longitude in degrees, such as 39.0000 and -98.0000.");
        return null;
    }

    private static double? Number(TextBox box) => double.TryParse(box.Text, NumberStyles.Float, CultureInfo.CurrentCulture, out var v) && double.IsFinite(v) ? v : null;
    private static string Feet(double meters, Func<double, double>? round = null) => $"{(round ?? Math.Round)(meters / AltitudeLimit.MetersPerFoot):N0} ft";
    private Task AlertAsync(string title, string message) => MainView.Of(this)?.AlertAsync(title, message) ?? Task.CompletedTask;
    private static StackPanel Field(string name, Control input) => Column(2, Muted(name), input);
    // A plain keyboard: number pads on some phones have no minus sign.
    private static TextBox Input(string placeholder, string text = "") => new() { PlaceholderText = placeholder, Text = text };
}
