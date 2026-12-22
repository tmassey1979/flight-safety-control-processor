using System.Net;
using System.Net.Http.Headers;

namespace Fscp.Terrain;

/// <summary>
/// Downloads bare-ground heights from the US Geological Survey 3D Elevation Program: the 1/3 arc-second seamless
/// map, which is public domain. Only the blocks that cover the area are fetched, each about 0.7 MB.
/// USGS can see the device's network address and which blocks were asked for; nothing else is sent.
/// </summary>
public sealed class UsgsElevation(HttpClient http)
{
    public const string Credit = "Map data: U.S. Geological Survey, 3D Elevation Program";
    public const double MinRadiusMeters = 200, MaxRadiusMeters = 10_000;
    private const string Root = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/";
    private const int PerDegree = TerrainArea.PostsPerDegree;

    /// <summary>Progress runs from 0 to 1. Throws <see cref="InvalidOperationException"/> with a readable message when there is no data.</summary>
    public async Task<TerrainArea> DownloadAsync(string name, GeoPoint center, double radiusMeters, IProgress<double>? progress = null, CancellationToken stop = default)
    {
        if (!center.IsValid) throw new ArgumentException("Enter a latitude and longitude.", nameof(center));
        if (radiusMeters is not (>= MinRadiusMeters and <= MaxRadiusMeters))
            throw new ArgumentException($"The radius must be from {MinRadiusMeters:N0} m to {MaxRadiusMeters / 1000:N0} km.", nameof(radiusMeters));

        var (perLat, perLon) = Geo.MetersPerDegree(center.Latitude);
        double dLat = radiusMeters / perLat, dLon = radiusMeters / perLon;
        if (Math.Abs(center.Longitude) + dLon > 179.99) throw new ArgumentException("Areas across the 180 degree line are not supported.", nameof(center));
        int row0 = (int)Math.Floor(TerrainArea.RowOf(center.Latitude + dLat)) - 1, row1 = (int)Math.Ceiling(TerrainArea.RowOf(center.Latitude - dLat)) + 1;
        int col0 = (int)Math.Floor(TerrainArea.ColOf(center.Longitude - dLon)) - 1, col1 = (int)Math.Ceiling(TerrainArea.ColOf(center.Longitude + dLon)) + 1;
        int rows = row1 - row0 + 1, cols = col1 - col0 + 1;
        var heights = new float[rows * cols];
        Array.Fill(heights, float.NaN);

        // Find the blocks first, so progress is honest and a missing map is reported before anything big is fetched.
        var jobs = new List<(Tile Tile, int BlockRow, int BlockCol)>();
        var dates = new List<DateTimeOffset>();
        for (var y = row0 / PerDegree; y <= row1 / PerDegree; y++)
            for (var x = col0 / PerDegree; x <= col1 / PerDegree; x++)
            {
                if (await OpenAsync(y, x, stop) is not { } tile) continue;
                dates.Add(tile.Changed);
                // Neighbouring tiles overlap by a few posts; take each post only from the tile that owns it.
                int top = Math.Max(row0, y * PerDegree) - tile.Row0, bottom = Math.Min(row1, (y + 1) * PerDegree - 1) - tile.Row0;
                int left = Math.Max(col0, x * PerDegree) - tile.Col0, right = Math.Min(col1, (x + 1) * PerDegree - 1) - tile.Col0;
                var size = tile.Tiff.BlockSize;
                for (var br = top / size; br <= bottom / size; br++)
                    for (var bc = left / size; bc <= right / size; bc++)
                        jobs.Add((tile, br, bc));
            }
        if (dates.Count == 0) throw new InvalidOperationException("USGS has no 10 m ground data here. It covers the lower 48 states, Hawaii, Puerto Rico and parts of Alaska.");

        var done = 0;
        await Parallel.ForEachAsync(jobs, new ParallelOptions { MaxDegreeOfParallelism = 4, CancellationToken = stop }, async (job, token) =>
        {
            var (tile, br, bc) = job;
            var tiff = tile.Tiff;
            var (offset, length) = tiff.Block(br, bc);
            if (length > 0)
            {
                var (packed, _, _) = await FetchAsync(tile.Url, offset, length, tile.Tag, token) ?? throw new InvalidOperationException("USGS removed this map during the download. Try again.");
                if (packed.Length != length) throw new IOException("The elevation download was cut short. Try again.");
                var block = tiff.Decode(packed);
                for (var r = 0; r < tiff.BlockSize; r++)
                    for (var c = 0; c < tiff.BlockSize; c++)
                    {
                        int row = tile.Row0 + br * tiff.BlockSize + r, col = tile.Col0 + bc * tiff.BlockSize + c;
                        if (row / PerDegree != tile.Y || col / PerDegree != tile.X || row < row0 || row > row1 || col < col0 || col > col1) continue;
                        heights[(row - row0) * cols + col - col0] = block[r * tiff.BlockSize + c];
                    }
            }
            progress?.Report(Interlocked.Increment(ref done) / (double)jobs.Count);
        });

        var area = new TerrainArea(name, center, radiusMeters, dates.Min(), DateTimeOffset.UtcNow, row0, col0, rows, cols, heights);
        return area.MissingShare < 1 ? area : throw new InvalidOperationException("USGS has no ground data here. The area may be all water.");
    }

    private sealed record Tile(string Url, CloudTiff Tiff, EntityTagHeaderValue Tag, DateTimeOffset Changed, int Y, int X, int Row0, int Col0);

    /// <summary>Tiles are one degree square and named by their north-west corner.</summary>
    internal static string TileName(int y, int x)
    {
        int north = 90 - y, west = x - 180;
        return $"{(north >= 0 ? 'n' : 's')}{Math.Abs(north):00}{(west >= 0 ? 'e' : 'w')}{Math.Abs(west):000}";
    }

    private async Task<Tile?> OpenAsync(int y, int x, CancellationToken stop)
    {
        var name = TileName(y, x);
        var url = $"{Root}{name}/USGS_13_{name}.tif";
        for (long size = 64 * 1024; ;)
        {
            if (await FetchAsync(url, 0, size, null, stop) is not var (head, tag, changed)) return null;
            try
            {
                var tiff = new CloudTiff(head);
                double row = (90 - tiff.North) * PerDegree, col = (tiff.West + 180) * PerDegree;
                int row0 = (int)Math.Round(row), col0 = (int)Math.Round(col);
                // Posts must land on the national grid and the tile must cover its whole square, or places would shift.
                if (Math.Abs(tiff.DegreesPerPixel * PerDegree - 1) > 1e-6 || Math.Abs(row - row0) > 0.02 || Math.Abs(col - col0) > 0.02
                    || row0 > y * PerDegree || col0 > x * PerDegree || row0 + tiff.Height < (y + 1) * PerDegree || col0 + tiff.Width < (x + 1) * PerDegree)
                    throw new InvalidDataException("The USGS elevation file does not line up with its map square.");
                return new Tile(url, tiff, tag, changed, y, x, row0, col0);
            }
            catch (CloudTiff.NeedMoreException more) when (more.Bytes > size) { size = more.Bytes; }
        }
    }

    /// <summary>Fetches part of a file. Null when it does not exist. <paramref name="sameAs"/> guards against the file changing part-way.</summary>
    private async Task<(byte[] Bytes, EntityTagHeaderValue Tag, DateTimeOffset Changed)?> FetchAsync(string url, long offset, long length, EntityTagHeaderValue? sameAs, CancellationToken stop)
    {
        for (var attempt = 1; ; attempt++)
        {
            try
            {
                using var request = new HttpRequestMessage(HttpMethod.Get, url);
                request.Headers.Range = new RangeHeaderValue(offset, offset + length - 1);
                if (sameAs is not null) request.Headers.IfMatch.Add(sameAs);
                using var response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, stop);
                if (response.StatusCode == HttpStatusCode.NotFound) return null;
                if (response.StatusCode == HttpStatusCode.PreconditionFailed) throw new InvalidOperationException("USGS updated this map during the download. Try again.");
                response.EnsureSuccessStatusCode();
                // A plain 200 would be the whole 400 MB file.
                if (response.StatusCode != HttpStatusCode.PartialContent || response.Content.Headers.ContentRange?.From != offset || response.Headers.ETag is not { } tag)
                    throw new InvalidDataException("The USGS server did not send the part of the map that was asked for.");
                return (await response.Content.ReadAsByteArrayAsync(stop), tag, response.Content.Headers.LastModified ?? DateTimeOffset.UnixEpoch);
            }
            catch (Exception ex) when (attempt < 3 && !stop.IsCancellationRequested
                && (ex is IOException or TaskCanceledException || ex is HttpRequestException { StatusCode: null or >= HttpStatusCode.InternalServerError }))
            {
                await Task.Delay(TimeSpan.FromSeconds(attempt), stop);
            }
        }
    }
}
