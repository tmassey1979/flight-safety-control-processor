using System.Buffers.Binary;
using System.Net;
using System.Net.Http.Headers;
using System.Text;
using Fscp.Terrain;
using Xunit;

namespace Fscp.Terrain.Tests;

public sealed class TerrainTests : IDisposable
{
    private const int PerDegree = 10_800;
    private const double Limit = 121.92;
    // On the edge between the two test tiles, inside the blocks they hold.
    private static readonly GeoPoint Seam = new(39 - 1786 / (double)PerDegree, -97);
    private readonly string _folder = Directory.CreateTempSubdirectory("fscp-terrain").FullName;
    public void Dispose() => Directory.Delete(_folder, true);

    /// <summary>Must match height() in make_fixture.py.</summary>
    private static double MapHeight(long row, long col) => 300 + (row * 7 + col * 3) % 1024 / 8.0 + row * col % 32 / 64.0;
    private static GeoPoint Post(int row, int col) => new(90 - (row + 0.5) / PerDegree, (col + 0.5) / PerDegree - 180);

    /// <summary>Serves the test tiles the way the USGS server does: parts of files, with a tag for the version.</summary>
    private sealed class FakeUsgs : HttpMessageHandler
    {
        public List<HttpRequestMessage> Requests { get; } = [];
        public Func<HttpRequestMessage, HttpResponseMessage?> Override { get; set; } = _ => null;
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken stop)
        {
            lock (Requests) Requests.Add(request);
            if (Override(request) is { } special) return Task.FromResult(special);
            var path = Path.Combine(AppContext.BaseDirectory, "Fixtures", Path.GetFileName(request.RequestUri!.LocalPath));
            if (!File.Exists(path)) return Task.FromResult(new HttpResponseMessage(HttpStatusCode.NotFound));
            var file = File.ReadAllBytes(path);
            var range = request.Headers.Range!.Ranges.Single();
            var part = file[(int)range.From!.Value..(int)Math.Min(range.To!.Value + 1, file.Length)];
            var response = new HttpResponseMessage(HttpStatusCode.PartialContent) { Content = new ByteArrayContent(part) };
            response.Headers.ETag = new EntityTagHeaderValue("\"v1\"");
            response.Content.Headers.ContentRange = new ContentRangeHeaderValue(range.From.Value, range.From.Value + part.Length - 1, file.Length);
            response.Content.Headers.LastModified = new DateTimeOffset(2023, 6, 14, 0, 0, 0, TimeSpan.Zero);
            return Task.FromResult(response);
        }
    }

    private static Task<TerrainArea> Download(FakeUsgs server, GeoPoint? center = null, double radius = 1000) =>
        new UsgsElevation(new HttpClient(server)).DownloadAsync("Test field", center ?? Seam, radius);

    [Fact]
    public async Task Download_unpacks_the_right_heights_on_both_sides_of_a_tile_edge()
    {
        var area = await Download(new FakeUsgs());
        const int edge = 83 * PerDegree;
        for (var row = 51 * PerDegree + 1770; row < 51 * PerDegree + 1800; row++)
            for (var col = edge - 20; col < edge + 20; col++)
                Assert.Equal(MapHeight(row, col), area.GroundAt(Post(row, col))!.Value, tolerance: 0.001);
        Assert.Equal(new DateTimeOffset(2023, 6, 14, 0, 0, 0, TimeSpan.Zero), area.SourceDate);
    }

    [Fact]
    public async Task Missing_ground_is_null_and_not_a_number()
    {
        // Rows 100 to 103 of each block hold the USGS "no data" value at their east end.
        var hole = Post(51 * PerDegree - 6 + 3 * 512 + 101, 83 * PerDegree - 6 + 500);
        var area = await Download(new FakeUsgs(), hole);
        Assert.Null(area.GroundAt(hole));
        Assert.True(area.MissingShare > 0);
        Assert.Null(TerrainTable.Build(area, hole, 100, 30));
        Assert.Null(area.GroundAt(new GeoPoint(hole.Latitude + 1, hole.Longitude)));
    }

    [Fact]
    public async Task Requests_carry_nothing_about_the_user_and_only_parts_of_files()
    {
        var server = new FakeUsgs();
        await Download(server);
        Assert.All(server.Requests, r =>
        {
            Assert.NotNull(r.Headers.Range);
            Assert.Empty(r.RequestUri!.Query);
            Assert.All(r.Headers, h => Assert.Contains(h.Key, new[] { "Range", "If-Match" }));
        });
    }

    [Fact]
    public async Task Places_without_data_and_bad_answers_give_a_clear_error()
    {
        await Assert.ThrowsAsync<InvalidOperationException>(() => Download(new FakeUsgs(), new GeoPoint(48.85, 2.35)));
        await Assert.ThrowsAsync<ArgumentException>(() => Download(new FakeUsgs(), new GeoPoint(double.NaN, 0)));
        await Assert.ThrowsAsync<ArgumentException>(() => Download(new FakeUsgs(), radius: 50_000));

        // The whole file instead of a part, a changed file, and a file that is not a map.
        await Assert.ThrowsAsync<InvalidDataException>(() => Download(new FakeUsgs { Override = _ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("x") } }));
        await Assert.ThrowsAsync<InvalidOperationException>(() => Download(new FakeUsgs { Override = r => r.Headers.IfMatch.Count > 0 ? new HttpResponseMessage(HttpStatusCode.PreconditionFailed) : null }));
        await Assert.ThrowsAsync<InvalidDataException>(() => Download(new FakeUsgs
        {
            Override = r =>
            {
                var m = new HttpResponseMessage(HttpStatusCode.PartialContent) { Content = new ByteArrayContent(Encoding.ASCII.GetBytes("<html>sign in to this network</html>")) };
                m.Headers.ETag = new EntityTagHeaderValue("\"v1\""); m.Content.Headers.ContentRange = new ContentRangeHeaderValue(0, 35);
                return m;
            }
        }));
    }

    [Fact]
    public async Task Cut_off_or_scrambled_blocks_are_refused()
    {
        var file = File.ReadAllBytes(Path.Combine(AppContext.BaseDirectory, "Fixtures", "USGS_13_n39w097.tif"));
        var tiff = new CloudTiff(file);
        var (offset, length) = tiff.Block(3, 0);
        var block = file.AsSpan((int)offset, length).ToArray();
        Assert.Equal(MapHeight(51 * PerDegree - 6 + 3 * 512, 83 * PerDegree - 6), tiff.Decode(block)[0], 3);
        Assert.Throws<InvalidDataException>(() => tiff.Decode(block.AsSpan(0, length / 2)));
        var random = new Random(7);
        for (var i = 0; i < 50; i++)
        {
            var bad = block.ToArray();
            random.NextBytes(bad.AsSpan(random.Next(length - 64), 64));
            try { tiff.Decode(bad); } catch (InvalidDataException) { } // any other exception fails the test
        }
        await Task.CompletedTask;
    }

    [Theory, InlineData(51, 82, "n39w098"), InlineData(90, 180, "n00e000"), InlineData(104, 10, "s14w170"), InlineData(76, 324, "n14e144")]
    public void Tiles_are_named_by_their_north_west_corner(int y, int x, string name) => Assert.Equal(name, UsgsElevation.TileName(y, x));

    [Fact]
    public async Task Saved_areas_come_back_the_same_and_damage_is_noticed()
    {
        var store = new TerrainStore(_folder);
        Assert.Empty(store.List());
        var area = await Download(new FakeUsgs());
        var id = store.Save(area);
        var info = Assert.Single(store.List());
        Assert.Equal("Test field", info.Name);
        Assert.Equal(area.GroundAt(Seam), store.Load(id).GroundAt(Seam));
        Assert.NotNull(store.Covering(Seam));
        Assert.Null(store.Covering(new GeoPoint(Seam.Latitude + 0.05, Seam.Longitude)));

        var path = Directory.GetFiles(_folder, "*.terrain").Single();
        var bytes = File.ReadAllBytes(path);
        bytes[^100] ^= 1;
        File.WriteAllBytes(path, bytes);
        Assert.Throws<InvalidDataException>(() => store.Load(id));
        Assert.Null(store.Covering(Seam));
        store.Delete(id);
        Assert.Empty(store.List());
    }

    [Fact]
    public void Clearance_starts_at_30_m_is_kept_and_has_limits()
    {
        var store = new TerrainStore(_folder);
        Assert.Equal(30, store.ClearanceMeters);
        Assert.True(store.TrySetClearance(45));
        Assert.Equal(45, new TerrainStore(_folder).ClearanceMeters);
        Assert.False(store.TrySetClearance(5));
        Assert.False(store.TrySetClearance(500));
        Assert.Equal(45, store.ClearanceMeters);
        File.WriteAllText(Path.Combine(_folder, "clearance-m.txt"), "-3");
        Assert.Equal(30, new TerrainStore(_folder).ClearanceMeters);
    }

    // ---- rules, on made-up ground: metres of height by metres north and east of the middle ----

    private static readonly GeoPoint Home = new(39, -98);
    private static readonly (double Lat, double Lon) PerDeg = Geo.MetersPerDegree(39);
    private static GeoPoint At(double north, double east) => new(Home.Latitude + north / PerDeg.Lat, Home.Longitude + east / PerDeg.Lon);

    private static TerrainArea Ground(Func<double, double, double> height)
    {
        const int n = 700;
        int row0 = (int)TerrainArea.RowOf(Home.Latitude) - n / 2, col0 = (int)TerrainArea.ColOf(Home.Longitude) - n / 2;
        var h = new float[n * n];
        for (var r = 0; r < n; r++)
            for (var c = 0; c < n; c++)
            {
                var p = Post(row0 + r, col0 + c);
                h[r * n + c] = (float)height((p.Latitude - Home.Latitude) * PerDeg.Lat, (p.Longitude - Home.Longitude) * PerDeg.Lon);
            }
        return new TerrainArea("made up", Home, 2500, DateTimeOffset.UnixEpoch, DateTimeOffset.UnixEpoch, row0, col0, n, n, h);
    }
    private static TerrainTable Table(Func<double, double, double> height, double radius = 600, int clearance = 30) => TerrainTable.Build(Ground(height), Home, radius, clearance)!;

    [Fact]
    public void Flat_ground_gives_30_m_to_the_limit_less_the_margin()
    {
        var band = TerrainRules.BandAt(Table((_, _) => 400), Home, At(200, 100), Limit)!.Value;
        Assert.Equal(30, band.Floor, 1);
        Assert.Equal(Limit - 5, band.Ceiling, 1);
    }

    [Fact]
    public void Band_is_never_looser_than_the_true_ground()
    {
        double Hills(double n, double e) => 400 + 40 * Math.Sin(n / 90) + 25 * Math.Cos(e / 60) + n / 20;
        foreach (var radius in new[] { 150.0, 600, 2000 }) // 2000 m needs cells of about 32 m
        {
            var table = Table(Hills, radius);
            var random = new Random(3);
            for (var i = 0; i < 2000; i++)
            {
                // Takeoff anywhere, not only in the middle of a cell.
                double hn = random.NextDouble() * 40 - 20, he = random.NextDouble() * 40 - 20, reach = radius - 100;
                double n = (random.NextDouble() * 2 - 1) * reach, e = (random.NextDouble() * 2 - 1) * reach;
                if (TerrainRules.BandAt(table, At(hn, he), At(n, e), Limit) is not { } band) continue;
                var rise = Hills(n, e) - Hills(hn, he);
                Assert.True(band.Floor >= rise + 30 - 0.01, $"floor {band.Floor} at {n},{e}");
                Assert.True(band.Ceiling <= rise + Limit - 5 + 0.01, $"ceiling {band.Ceiling} at {n},{e}");
            }
        }
    }

    [Fact]
    public void A_hill_between_two_good_points_is_found()
    {
        var table = Table((n, _) => n is > 180 and < 220 ? 440 : 400);
        RoutePoint[] over = [new(Home, 60), new(At(400, 0), 60)];
        var problem = Assert.Single(TerrainRules.CheckRoute(table, Home, over, Limit));
        Assert.Equal((1, RouteProblemKind.TooLow), (problem.Leg, problem.Kind));
        Assert.Equal(10, problem.Meters, 0);
        Assert.Empty(TerrainRules.CheckRoute(table, Home, [new(Home, 75), new(At(400, 0), 75)], Limit));
        var (height, usable) = TerrainRules.ReturnHeight(table, Home, At(400, 0), Limit)!.Value;
        Assert.Equal(70, height, 0);
        Assert.True(usable);
    }

    [Fact]
    public void Flying_level_off_a_drop_breaks_the_400_ft_limit()
    {
        var table = Table((n, _) => n > 200 ? 340 : 400);
        var problem = Assert.Single(TerrainRules.CheckRoute(table, Home, [new(Home, 100), new(At(400, 0), 100)], Limit));
        Assert.Equal(RouteProblemKind.TooHigh, problem.Kind);
        Assert.Empty(TerrainRules.CheckRoute(table, Home, [new(Home, 50), new(At(400, 0), 50)], Limit));
    }

    [Fact]
    public void Ground_too_steep_for_both_rules_is_marked_unusable()
    {
        var table = Table((n, _) => n > 200 ? 300 : 400);
        Assert.False(TerrainRules.ReturnHeight(table, Home, At(400, 0), Limit)!.Value.Usable);
    }

    [Fact]
    public void A_route_off_the_map_is_reported_and_not_passed()
    {
        var table = Table((_, _) => 400);
        Assert.Equal(RouteProblemKind.NoGroundData, Assert.Single(TerrainRules.CheckRoute(table, Home, [new(Home, 50), new(At(5000, 0), 50)], Limit)).Kind);
        Assert.Equal(RouteProblemKind.NoGroundData, Assert.Single(TerrainRules.CheckRoute(table, Home, [new(Home, double.NaN), new(At(10, 0), 50)], Limit)).Kind);
        Assert.Null(TerrainRules.BandAt(table, Home, At(5000, 0), Limit));
        Assert.Null(TerrainTable.Build(Ground((_, _) => 400), At(4000, 0), 600, 30));
    }

    [Fact]
    public void Table_bytes_follow_the_layout_agreed_with_the_controller()
    {
        var table = Table((n, e) => 400 + n / 10, 150, 35);
        var b = table.ToBytes();
        Assert.Equal("FSTR", Encoding.ASCII.GetString(b, 0, 4));
        int U16(int at) => BinaryPrimitives.ReadUInt16LittleEndian(b.AsSpan(at));
        uint U32(int at) => BinaryPrimitives.ReadUInt32LittleEndian(b.AsSpan(at));
        Assert.Equal((1, 64, 32, 32, 1000u), (U16(4), U16(6), U16(8), U16(10), U32(12)));
        Assert.Equal((350, 50), (U16(36), U16(38)));
        Assert.Equal((uint)(b.Length - 64), U32(48));
        Assert.Equal(TerrainTable.Crc32(b.AsSpan(64)), U32(52));
        Assert.Equal(TerrainTable.Crc32(b.AsSpan(0, 60)), U32(60));
        Assert.Equal(0xCBF43926u, TerrainTable.Crc32("123456789"u8)); // published check value
        // South row first: ground rises to the north, so the last row is higher than the first.
        short First(int cell) => BinaryPrimitives.ReadInt16LittleEndian(b.AsSpan(64 + 4 * cell));
        Assert.True(First(31 * 32) > First(0));
        Assert.True(TerrainTable.MaxCells >= Table((_, _) => 400, 2000).Size);
    }

    /// <summary>Uses the real server, so it only runs when asked: set FSCP_USGS_LIVE=1.</summary>
    [Fact]
    public async Task Real_download_when_asked()
    {
        if (Environment.GetEnvironmentVariable("FSCP_USGS_LIVE") != "1") return;
        using var http = new HttpClient();
        var area = await new UsgsElevation(http).DownloadAsync("Pikes Peak", new GeoPoint(38.8405, -105.0442), 2000);
        Assert.InRange(area.GroundAt(new GeoPoint(38.8405, -105.0442))!.Value, 4270, 4310);
    }
}
