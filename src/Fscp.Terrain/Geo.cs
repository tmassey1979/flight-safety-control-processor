namespace Fscp.Terrain;

public readonly record struct GeoPoint(double Latitude, double Longitude)
{
    public bool IsValid => double.IsFinite(Latitude) && double.IsFinite(Longitude)
        && Math.Abs(Latitude) < 85 && Math.Abs(Longitude) <= 180;
}

internal static class Geo
{
    /// <summary>Metres per degree of latitude and longitude on the WGS 84 ellipsoid, good within a few tens of km.</summary>
    public static (double Lat, double Lon) MetersPerDegree(double latitude)
    {
        const double a = 6378137, e2 = 0.00669437999014;
        var phi = latitude * Math.PI / 180;
        var w = Math.Sqrt(1 - e2 * Math.Sin(phi) * Math.Sin(phi));
        return (Math.PI / 180 * a * (1 - e2) / (w * w * w), Math.PI / 180 * a * Math.Cos(phi) / w);
    }
}
