using System.Security.Cryptography;

namespace Fscp.Terrain;

public sealed record TerrainAreaInfo(string Id, string Name, GeoPoint Center, double RadiusMeters,
    DateTimeOffset SourceDate, DateTimeOffset DownloadedAt, long FileBytes);

/// <summary>
/// Bare-ground heights for one flying area, on the USGS 1/3 arc-second grid (about 10 m north to south).
/// There are no trees or buildings in it. Heights are metres on the map's own datum (NAVD 88 in the lower 48 states),
/// which is not GPS altitude: only use differences between two places on this map.
/// </summary>
public sealed class TerrainArea
{
    internal const int PostsPerDegree = 10_800;
    private const uint Magic = 0x41545346; // "FSTA"
    private const int Version = 1, MaxPosts = 16_000_000;

    private readonly int _row0, _col0, _rows, _cols;
    private readonly float[] _heights;

    /// <summary>Rows count south from 90 N and columns east from 180 W; a post sits in the middle of its cell.</summary>
    internal TerrainArea(string name, GeoPoint center, double radiusMeters, DateTimeOffset sourceDate, DateTimeOffset downloadedAt,
        int row0, int col0, int rows, int cols, float[] heights)
    {
        if (rows < 2 || cols < 2 || (long)rows * cols > MaxPosts || heights.Length != rows * cols) throw new ArgumentException("Bad grid size.", nameof(heights));
        Name = name; Center = center; RadiusMeters = radiusMeters; SourceDate = sourceDate; DownloadedAt = downloadedAt;
        _row0 = row0; _col0 = col0; _rows = rows; _cols = cols; _heights = heights;
    }

    public string Name { get; }
    public GeoPoint Center { get; }
    public double RadiusMeters { get; }
    /// <summary>When USGS last changed the oldest map tile used here.</summary>
    public DateTimeOffset SourceDate { get; }
    public DateTimeOffset DownloadedAt { get; }

    internal static double RowOf(double latitude) => (90 - latitude) * PostsPerDegree - 0.5;
    internal static double ColOf(double longitude) => (longitude + 180) * PostsPerDegree - 0.5;

    /// <summary>Ground height at a place, or null when it is outside the area or USGS has no data there.</summary>
    public double? GroundAt(GeoPoint p)
    {
        if (!p.IsValid) return null;
        double r = RowOf(p.Latitude) - _row0, c = ColOf(p.Longitude) - _col0;
        int r0 = (int)Math.Floor(r), c0 = (int)Math.Floor(c);
        if (r0 < 0 || c0 < 0 || r0 + 1 >= _rows || c0 + 1 >= _cols) return null;
        double fr = r - r0, fc = c - c0;
        var value = (Post(r0, c0) * (1 - fc) + Post(r0, c0 + 1) * fc) * (1 - fr) + (Post(r0 + 1, c0) * (1 - fc) + Post(r0 + 1, c0 + 1) * fc) * fr;
        return double.IsNaN(value) ? null : value;
    }

    /// <summary>Lowest and highest ground in a box, including the posts just outside it. Null if any of it is missing.</summary>
    internal (float Lowest, float Highest)? Extremes(double south, double west, double north, double east)
    {
        int r0 = (int)Math.Floor(RowOf(north)) - _row0, r1 = (int)Math.Ceiling(RowOf(south)) - _row0;
        int c0 = (int)Math.Floor(ColOf(west)) - _col0, c1 = (int)Math.Ceiling(ColOf(east)) - _col0;
        if (r0 < 0 || c0 < 0 || r1 >= _rows || c1 >= _cols) return null;
        float low = float.MaxValue, high = float.MinValue;
        for (var r = r0; r <= r1; r++)
            for (var c = c0; c <= c1; c++)
            {
                var h = Post(r, c);
                if (float.IsNaN(h)) return null;
                low = Math.Min(low, h); high = Math.Max(high, h);
            }
        return (low, high);
    }

    private float Post(int row, int col) => _heights[row * _cols + col];

    /// <summary>Share of the area where USGS has no height, from 0 to 1.</summary>
    public double MissingShare => _heights.Count(float.IsNaN) / (double)_heights.Length;

    internal void Save(Stream target)
    {
        using var memory = new MemoryStream();
        using (var w = new BinaryWriter(memory, System.Text.Encoding.UTF8, leaveOpen: true))
        {
            w.Write(Magic); w.Write(Version); w.Write(Name); w.Write(Center.Latitude); w.Write(Center.Longitude); w.Write(RadiusMeters);
            w.Write(SourceDate.ToUnixTimeSeconds()); w.Write(DownloadedAt.ToUnixTimeSeconds());
            w.Write(_row0); w.Write(_col0); w.Write(_rows); w.Write(_cols);
            foreach (var h in _heights) w.Write(h);
        }
        var bytes = memory.GetBuffer().AsSpan(0, (int)memory.Length);
        target.Write(bytes);
        target.Write(SHA256.HashData(bytes));
    }

    internal static TerrainAreaInfo ReadInfo(string id, Stream source)
    {
        using var r = new BinaryReader(source, System.Text.Encoding.UTF8, leaveOpen: true);
        var (name, center, radius, sourceDate, downloaded) = ReadHeader(r);
        return new TerrainAreaInfo(id, name, center, radius, sourceDate, downloaded, source.Length);
    }

    internal static TerrainArea Load(byte[] file)
    {
        if (file.Length < 64 || !SHA256.HashData(file.AsSpan(0, file.Length - 32)).AsSpan().SequenceEqual(file.AsSpan(file.Length - 32))) throw Damaged();
        using var r = new BinaryReader(new MemoryStream(file, 0, file.Length - 32), System.Text.Encoding.UTF8);
        var (name, center, radius, sourceDate, downloaded) = ReadHeader(r);
        int row0 = r.ReadInt32(), col0 = r.ReadInt32(), rows = r.ReadInt32(), cols = r.ReadInt32();
        if (rows < 2 || cols < 2 || (long)rows * cols > MaxPosts || r.BaseStream.Length - r.BaseStream.Position != 4L * rows * cols) throw Damaged();
        var heights = new float[rows * cols];
        for (var i = 0; i < heights.Length; i++) heights[i] = r.ReadSingle();
        return new TerrainArea(name, center, radius, sourceDate, downloaded, row0, col0, rows, cols, heights);
    }

    private static (string, GeoPoint, double, DateTimeOffset, DateTimeOffset) ReadHeader(BinaryReader r)
    {
        if (r.ReadUInt32() != Magic || r.ReadInt32() != Version) throw Damaged();
        return (r.ReadString(), new GeoPoint(r.ReadDouble(), r.ReadDouble()), r.ReadDouble(),
            DateTimeOffset.FromUnixTimeSeconds(r.ReadInt64()), DateTimeOffset.FromUnixTimeSeconds(r.ReadInt64()));
    }

    private static InvalidDataException Damaged() => new("The saved ground data is damaged. Delete it and download it again.");
}
