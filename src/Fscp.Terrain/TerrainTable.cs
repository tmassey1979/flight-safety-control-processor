using System.Buffers.Binary;

namespace Fscp.Terrain;

/// <summary>
/// The small ground table for the flight controller: up to 128 x 128 square cells, each with its lowest and highest
/// ground. Keeping both means bigger cells stay safe: the ceiling uses the lowest, the clearance the highest.
/// The byte layout is described in docs/architecture/ground-elevation.md and shared with the FPGA controller.
/// </summary>
public sealed class TerrainTable
{
    public const int MaxCells = 128, HeaderBytes = 64;
    private const uint Magic = 0x52545346; // "FSTR"
    private const int Version = 1;

    private readonly short[] _lowest, _highest; // decimetres above ReferenceDecimeters; south row first, west cell first

    private TerrainTable(int size, int cellCentimeters, int southE7, int westE7, int referenceDecimeters, uint mmPerLat, uint mmPerLon,
        int clearanceMeters, DateTimeOffset sourceDate, DateTimeOffset created, short[] lowest, short[] highest)
    {
        Size = size; CellCentimeters = cellCentimeters; SouthE7 = southE7; WestE7 = westE7; ReferenceDecimeters = referenceDecimeters;
        MillimetersPerDegreeLatitude = mmPerLat; MillimetersPerDegreeLongitude = mmPerLon; ClearanceMeters = clearanceMeters;
        SourceDate = sourceDate; Created = created; _lowest = lowest; _highest = highest;
    }

    public int Size { get; }
    public int CellCentimeters { get; }
    public int SouthE7 { get; }
    public int WestE7 { get; }
    public int ReferenceDecimeters { get; }
    public uint MillimetersPerDegreeLatitude { get; }
    public uint MillimetersPerDegreeLongitude { get; }
    public int ClearanceMeters { get; }
    public DateTimeOffset SourceDate { get; }
    public DateTimeOffset Created { get; }
    public double CellMeters => CellCentimeters / 100.0;

    /// <summary>
    /// Builds a table reaching at least <paramref name="radiusMeters"/> from the takeoff point. Returns null when any
    /// cell has no ground data: a table with holes is never made.
    /// </summary>
    public static TerrainTable? Build(TerrainArea area, GeoPoint takeoff, double radiusMeters, int clearanceMeters)
    {
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(radiusMeters);
        if (!TerrainRules.IsClearanceAllowed(clearanceMeters)) throw new ArgumentOutOfRangeException(nameof(clearanceMeters));
        if (!takeoff.IsValid) return null;
        // Two spare cells leave room for the takeoff point sitting anywhere inside its own cell.
        var cellCm = Math.Max(1000, (int)Math.Ceiling(2 * radiusMeters / (MaxCells - 2) * 100));
        var size = Math.Min(MaxCells, (int)Math.Ceiling(2 * radiusMeters * 100 / cellCm) + 2);
        var (perLat, perLon) = Geo.MetersPerDegree(takeoff.Latitude);
        uint mmLat = (uint)Math.Round(perLat * 1000), mmLon = (uint)Math.Round(perLon * 1000);
        double cellLat = cellCm * 10.0 / mmLat, cellLon = cellCm * 10.0 / mmLon;
        int south = (int)Math.Round((takeoff.Latitude - size / 2.0 * cellLat) * 1e7), west = (int)Math.Round((takeoff.Longitude - size / 2.0 * cellLon) * 1e7);

        var cells = new (float Lowest, float Highest)[size * size];
        for (var row = 0; row < size; row++)
            for (var col = 0; col < size; col++)
            {
                if (area.Extremes(south / 1e7 + row * cellLat, west / 1e7 + col * cellLon, south / 1e7 + (row + 1) * cellLat, west / 1e7 + (col + 1) * cellLon) is not { } cell) return null;
                cells[row * size + col] = cell;
            }
        var reference = (int)Math.Floor(cells.Min(c => c.Lowest) * 10.0);
        if (cells.Max(c => c.Highest) * 10.0 - reference > short.MaxValue - 1) return null;
        return new TerrainTable(size, cellCm, south, west, reference, mmLat, mmLon, clearanceMeters, area.SourceDate, DateTimeOffset.UtcNow,
            [.. cells.Select(c => (short)(Math.Floor(c.Lowest * 10.0) - reference))], [.. cells.Select(c => (short)(Math.Ceiling(c.Highest * 10.0) - reference))]);
    }

    /// <summary>
    /// Lowest and highest ground, in metres above the reference, in the place's own cell and every
    /// cell up to <paramref name="reachMeters"/> away, rounded up to whole cells as the flight controller does.
    /// Null if any of it is off the table.
    /// </summary>
    public (double Lowest, double Highest)? Ground(GeoPoint place, double reachMeters = 0)
    {
        if (!place.IsValid) return null;
        double north = (place.Latitude - SouthE7 / 1e7) * MillimetersPerDegreeLatitude / 1000, east = (place.Longitude - WestE7 / 1e7) * MillimetersPerDegreeLongitude / 1000;
        var k = (int)Math.Ceiling(reachMeters / CellMeters);
        int r0 = Cell(north) - k, r1 = Cell(north) + k, c0 = Cell(east) - k, c1 = Cell(east) + k;
        if (r0 < 0 || c0 < 0 || r1 >= Size || c1 >= Size) return null;
        short low = short.MaxValue, high = short.MinValue;
        for (var r = r0; r <= r1; r++)
            for (var c = c0; c <= c1; c++) { low = Math.Min(low, _lowest[r * Size + c]); high = Math.Max(high, _highest[r * Size + c]); }
        return (low / 10.0, high / 10.0);
    }

    private int Cell(double meters) => (int)Math.Floor(meters / CellMeters);

    public byte[] ToBytes()
    {
        var bytes = new byte[HeaderBytes + 4 * Size * Size];
        var b = bytes.AsSpan();
        for (var i = 0; i < _lowest.Length; i++)
        {
            BinaryPrimitives.WriteInt16LittleEndian(b[(HeaderBytes + 4 * i)..], _lowest[i]);
            BinaryPrimitives.WriteInt16LittleEndian(b[(HeaderBytes + 4 * i + 2)..], _highest[i]);
        }
        void U16(int at, int v) => BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(at), checked((ushort)v));
        void U32(int at, uint v) => BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(at), v);
        void I32(int at, int v) => BinaryPrimitives.WriteInt32LittleEndian(bytes.AsSpan(at), v);
        U32(0, Magic); U16(4, Version); U16(6, HeaderBytes); U16(8, Size); U16(10, Size); U32(12, (uint)CellCentimeters);
        I32(16, SouthE7); I32(20, WestE7); I32(24, ReferenceDecimeters); U32(28, MillimetersPerDegreeLatitude); U32(32, MillimetersPerDegreeLongitude);
        U16(36, ClearanceMeters * 10); U16(38, TerrainRules.CeilingMarginMeters * 10);
        U32(40, (uint)SourceDate.ToUnixTimeSeconds()); U32(44, (uint)Created.ToUnixTimeSeconds());
        U32(48, (uint)(bytes.Length - HeaderBytes)); U32(52, Crc32(b[HeaderBytes..])); U32(56, 0); U32(60, Crc32(b[..60]));
        return bytes;
    }

    /// <summary>The CRC-32 used by zlib and Ethernet.</summary>
    internal static uint Crc32(ReadOnlySpan<byte> data)
    {
        var crc = 0xFFFFFFFFu;
        foreach (var value in data)
        {
            crc ^= value;
            for (var i = 0; i < 8; i++) crc = (crc & 1) != 0 ? crc >> 1 ^ 0xEDB88320u : crc >> 1;
        }
        return ~crc;
    }
}
