using Fscp.FlightLimits;
using Xunit;

namespace Fscp.FlightLimits.Tests;

public sealed class AltitudeLimitTests : IDisposable
{
    private readonly string _folder = Path.Combine(Path.GetTempPath(), $"fscp-limits-{Guid.NewGuid():N}");
    private DateOnly _today = new(2027, 6, 15);

    private static AltitudeWaiver Waiver() => new("TEST-0001", "Test Holder", "Test Pilot", "", 1200,
        new DateOnly(2027, 6, 1), new DateOnly(2027, 6, 30), "Test field", "Daylight only", true);
    private AltitudeLimitStore Open() => new(_folder, () => _today);
    public void Dispose() { if (Directory.Exists(_folder)) Directory.Delete(_folder, true); }

    [Fact]
    public void DefaultsTo400FeetAndRefusesMore()
    {
        var store = Open();
        Assert.Equal(400, store.MaxFeet);
        Assert.False(store.TrySetMaxFeet(401));
        Assert.False(store.TrySetMaxFeet(0));
        Assert.True(store.TrySetMaxFeet(250));
        Assert.Equal(250, Open().MaxFeet);
        Assert.Equal(121.92, AltitudeLimit.ToMeters(400), 6);
    }

    [Fact]
    public void ValidWaiverAllowsUpToItsAltitudeOnly()
    {
        var store = Open();
        store.SaveWaiver(Waiver());
        Assert.Equal(400, store.MaxFeet);
        Assert.False(store.TrySetMaxFeet(1201));
        Assert.True(store.TrySetMaxFeet(1200));
        Assert.Equal(1200, Open().MaxFeet);
    }

    [Theory]
    [InlineData(5, 31, WaiverStatus.NotYetValid, 400)]
    [InlineData(6, 1, WaiverStatus.Valid, 1000)]
    [InlineData(6, 30, WaiverStatus.Valid, 1000)]
    [InlineData(7, 1, WaiverStatus.Expired, 400)]
    public void LimitFollowsTheWaiverDates(int month, int day, WaiverStatus status, int max)
    {
        var store = Open();
        store.SaveWaiver(Waiver());
        Assert.True(store.TrySetMaxFeet(1000));
        _today = new DateOnly(2027, month, day);
        Assert.Equal(status, store.Status);
        Assert.Equal(max, store.MaxFeet);
    }

    [Fact]
    public void IncompleteWaiversAreRefused()
    {
        var store = Open();
        Assert.Throws<ArgumentException>(() => store.SaveWaiver(Waiver() with { CertificateNumber = " " }));
        Assert.Throws<ArgumentException>(() => store.SaveWaiver(Waiver() with { CoversAltitudeRule = false }));
        Assert.Throws<ArgumentException>(() => store.SaveWaiver(Waiver() with { MaxAltitudeFeet = 400 }));
        Assert.Throws<ArgumentException>(() => store.SaveWaiver(Waiver() with { ValidUntil = new DateOnly(2027, 5, 1) }));
        Assert.Equal(WaiverStatus.None, store.Status);
    }

    [Fact]
    public void RemovingOrReplacingTheWaiverDropsARaisedLimit()
    {
        var store = Open();
        store.SaveWaiver(Waiver());
        store.TrySetMaxFeet(1200);
        store.SaveWaiver(Waiver() with { CertificateNumber = "TEST-0002" });
        Assert.Equal(400, store.MaxFeet);
        store.TrySetMaxFeet(1200);
        store.RemoveWaiver();
        Assert.Equal(400, Open().MaxFeet);
        Assert.Null(store.Waiver);
    }

    [Fact]
    public void DocumentStaysWithItsWaiverNumber()
    {
        var store = Open();
        store.SaveWaiver(Waiver(), new MemoryStream([1, 2, 3]), "scan.PDF");
        var path = Open().DocumentPath;
        Assert.Equal([1, 2, 3], File.ReadAllBytes(path!));
        store.SaveWaiver(Waiver() with { Conditions = "Changed" });
        Assert.Equal(path, store.DocumentPath);
        store.SaveWaiver(Waiver() with { CertificateNumber = "TEST-0002" });
        Assert.Null(store.DocumentPath);
        Assert.False(File.Exists(path));
        Assert.Throws<ArgumentException>(() => store.SaveWaiver(Waiver(), new MemoryStream(), "scan.exe"));
    }

    [Theory]
    [InlineData("not json")]
    [InlineData("null")]
    [InlineData("{\"SelectedMaxFeet\":5000,\"Waiver\":null}")]
    [InlineData("{\"SelectedMaxFeet\":5000,\"Waiver\":{\"MaxAltitudeFeet\":5000}}")]
    public void DamagedOrEditedFilesFallBackTo400(string content)
    {
        Directory.CreateDirectory(_folder);
        File.WriteAllText(Path.Combine(_folder, "altitude-limit.json"), content);
        Assert.Equal(400, Open().MaxFeet);
    }
}
