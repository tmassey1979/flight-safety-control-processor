namespace Fscp.Terrain;

/// <summary>A route point: a place and its height above the takeoff point.</summary>
public readonly record struct RoutePoint(GeoPoint Place, double HeightAboveTakeoff);

/// <summary>Allowed heights above the takeoff point at one place. The floor can be above the ceiling on steep ground.</summary>
public readonly record struct HeightBand(double Floor, double Ceiling) { public bool IsUsable => Floor <= Ceiling; }

public enum RouteProblemKind { TooLow, TooHigh, NoGroundData }

/// <summary>Leg 1 runs from the first point to the second. Meters is the worst amount on that leg.</summary>
public sealed record RouteProblem(int Leg, RouteProblemKind Kind, double Meters);

/// <summary>
/// Height rules that follow the ground. Every height is above the takeoff point, worked out from differences on the
/// map, never from GPS altitude. The map has no trees or buildings, so this does not replace the obstacle sensors.
/// </summary>
public static class TerrainRules
{
    /// <summary>Owner's choice, 2026-12-22. Some trees are taller.</summary>
    public const int DefaultClearanceMeters = 30;
    public const int MinClearanceMeters = 10, MaxClearanceMeters = 100;
    /// <summary>Taken off the ceiling for map error.</summary>
    public const int CeilingMarginMeters = 5;
    /// <summary>How far around the aircraft the ceiling looks for lower ground: 10 s at the 5 m/s cruise speed.</summary>
    public const double CeilingLookMeters = 50;

    public static bool IsClearanceAllowed(int meters) => meters is >= MinClearanceMeters and <= MaxClearanceMeters;

    /// <summary>
    /// The band at a place. The limit is measured from the lowest bare ground nearby, the clearance from the highest.
    /// The takeoff cell is read the cautious way for each: its highest ground for the ceiling, its lowest for the floor.
    /// </summary>
    public static HeightBand? BandAt(TerrainTable table, GeoPoint takeoff, GeoPoint place, double limitMeters)
    {
        if (table.Ground(takeoff) is not { } home || table.Ground(place, table.CellMeters) is not { } under
            || table.Ground(place, Math.Max(table.CellMeters, CeilingLookMeters)) is not { } around) return null;
        return new HeightBand(under.Highest - home.Lowest + table.ClearanceMeters, around.Lowest - home.Highest + limitMeters - CeilingMarginMeters);
    }

    /// <summary>One band that is safe everywhere within a distance of takeoff. Null without ground data for all of it.</summary>
    public static HeightBand? BandAround(TerrainTable table, GeoPoint takeoff, double radiusMeters, double limitMeters) =>
        table.Ground(takeoff) is { } home && table.Ground(takeoff, radiusMeters) is { } all
            ? new HeightBand(all.Highest - home.Lowest + table.ClearanceMeters, all.Lowest - home.Highest + limitMeters - CeilingMarginMeters) : null;

    /// <summary>
    /// Height to fly straight home at: the clearance above the highest ground on the way, but never above the lowest
    /// ceiling on the way. Usable is false when both cannot be met. Null without ground data for the whole line.
    /// </summary>
    public static (double Height, bool Usable)? ReturnHeight(TerrainTable table, GeoPoint takeoff, GeoPoint from, double limitMeters)
    {
        double floor = double.MinValue, ceiling = double.MaxValue;
        foreach (var t in Steps(table, from, takeoff))
        {
            if (BandAt(table, takeoff, Between(from, takeoff, t), limitMeters) is not { } band) return null;
            floor = Math.Max(floor, band.Floor); ceiling = Math.Min(ceiling, band.Ceiling);
        }
        return (Math.Min(floor, ceiling), floor <= ceiling);
    }

    /// <summary>
    /// Checks every leg along its whole length, not only at its ends. Empty means the route fits. The climb after
    /// takeoff and the final descent are straight up and down, so leave them out of the route.
    /// </summary>
    public static IReadOnlyList<RouteProblem> CheckRoute(TerrainTable table, GeoPoint takeoff, IReadOnlyList<RoutePoint> route, double limitMeters)
    {
        var problems = new List<RouteProblem>();
        for (var leg = 1; leg < route.Count; leg++)
        {
            RoutePoint a = route[leg - 1], b = route[leg];
            double low = 0, high = 0;
            var missing = !double.IsFinite(a.HeightAboveTakeoff) || !double.IsFinite(b.HeightAboveTakeoff);
            foreach (var t in missing ? [] : Steps(table, a.Place, b.Place))
            {
                if (BandAt(table, takeoff, Between(a.Place, b.Place, t), limitMeters) is not { } band) { missing = true; break; }
                var height = a.HeightAboveTakeoff + (b.HeightAboveTakeoff - a.HeightAboveTakeoff) * t;
                low = Math.Max(low, band.Floor - height); high = Math.Max(high, height - band.Ceiling);
            }
            if (missing) { problems.Add(new RouteProblem(leg, RouteProblemKind.NoGroundData, 0)); continue; }
            if (low > 0) problems.Add(new RouteProblem(leg, RouteProblemKind.TooLow, low));
            if (high > 0) problems.Add(new RouteProblem(leg, RouteProblemKind.TooHigh, high));
        }
        return problems;
    }

    // Half a cell at a time, so no cell on the line is skipped.
    private static IEnumerable<double> Steps(TerrainTable table, GeoPoint a, GeoPoint b)
    {
        var meters = double.Hypot((b.Latitude - a.Latitude) * table.MillimetersPerDegreeLatitude, (b.Longitude - a.Longitude) * table.MillimetersPerDegreeLongitude) / 1000;
        // A place off the table is reported by the first step that leaves it, so a huge distance needs no more steps.
        var n = (int)Math.Clamp(Math.Ceiling(meters / table.CellMeters * 2), 1, 4 * TerrainTable.MaxCells);
        for (var i = 0; i <= n; i++) yield return (double)i / n;
    }

    private static GeoPoint Between(GeoPoint a, GeoPoint b, double t) =>
        new(a.Latitude + (b.Latitude - a.Latitude) * t, a.Longitude + (b.Longitude - a.Longitude) * t);
}
