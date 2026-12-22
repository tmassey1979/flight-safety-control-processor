using System.Numerics;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Threading;
using Avalonia.VisualTree;
using Fscp.ControlStation.Services;
using Fscp.ControlStation.Views;
using Fscp.Terrain;
using Xunit;

[assembly: CollectionBehavior(DisableTestParallelization = true)]

namespace Fscp.ControlStation.Tests;

public static class TestApp
{
    public static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<App>().UseSkia().WithInterFont()
        .UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false });
}

/// <summary>Stands in for a phone or a desktop, with its own empty data folder.</summary>
internal sealed class FakeDevice(bool phone) : IDevice, IDeviceSensors
{
    public string DataFolder { get; } = Directory.CreateTempSubdirectory("fscp-ui-test").FullName;
    public string Description => "test device";
    public IDeviceSensors Sensors => phone ? this : new NoDeviceSensors();
    public bool ScreenKeptOn { get; private set; }
    public void KeepScreenOn(bool on) => ScreenKeptOn = on;
    public Task OpenFileAsync(string path) => Task.CompletedTask;
    public bool Available => true;
    public bool HoldUpright { get; set; } = true;
    public DeviceReading Current => new(20, 5, 90, DateTimeOffset.UtcNow, 100, 0, DateTimeOffset.UtcNow, null, 80, "test sensors on") { Latitude = 39, Longitude = -98 };
    public Task StartAsync() => Task.CompletedTask;
}

public sealed class ScreenTests : IDisposable
{
    private static readonly string[] Tabs = ["FLIGHT", "WAIVER", "GROUND", "3D VIEW", "SENSORS", "PROPULSION", "COMPUTE", "CHIP", "MISSION", "RECORDER"];
    private readonly HeadlessUnitTestSession _session = HeadlessUnitTestSession.StartNew(typeof(TestApp));
    public void Dispose() => _session.Dispose();

    private Task Run(bool phone, Func<Window, FakeDevice, Task> test) => _session.Dispatch(async () =>
    {
        var device = new FakeDevice(phone);
        App.Device = device;
        var window = new Window { Width = phone ? 400 : 1024, Height = phone ? 850 : 600, Content = ((App)Application.Current!).CreateMainView() };
        window.Show();
        Dispatcher.UIThread.RunJobs();
        try { await test(window, device); }
        finally { window.Close(); Directory.Delete(device.DataFolder, true); }
        return true;
    }, CancellationToken.None);

    private static IEnumerable<T> All<T>(Window w) where T : Visual { Dispatcher.UIThread.RunJobs(); return w.GetVisualDescendants().OfType<T>(); }
    private static bool Shows(Window w, string text) => All<TextBlock>(w).Any(t => t.Text?.Contains(text, StringComparison.Ordinal) == true);
    private static Button Find(Window w, string text) => All<Button>(w).Last(b => (b.Content as TextBlock)?.Text == text);
    private static void Click(Window w, string text) => Find(w, text).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
    private static void Go(Window w, string tab) { All<RadioButton>(w).First(t => t.Content as string == tab).IsChecked = true; Dispatcher.UIThread.RunJobs(); }

    [Theory, InlineData(true), InlineData(false)]
    public Task Every_tab_draws(bool phone) => Run(phone, (window, _) =>
    {
        foreach (var tab in Tabs)
        {
            Go(window, tab);
            Assert.True(All<TextBlock>(window).Count() > Tabs.Length + 3, tab);
            using var picture = window.CaptureRenderedFrame();
            Assert.NotNull(picture);
            if (Environment.GetEnvironmentVariable("FSCP_SCREENSHOTS") is { Length: > 0 } folder)
                picture.Save(Path.Combine(folder, $"{(phone ? "phone" : "desktop")}-{tab.Replace(" ", "-").ToLowerInvariant()}.png"));
        }
        return Task.CompletedTask;
    });

    [Fact]
    public Task Phone_sensor_choices_appear_only_on_a_phone() => Run(false, async (window, _) =>
    {
        Assert.True(Shows(window, "Deterministic local simulation"));
        Assert.DoesNotContain(All<TextBlock>(window), t => t.Text == "USE PHONE SENSORS");
        await Task.CompletedTask;
    });

    [Fact]
    public Task A_tap_that_spans_a_new_frame_still_counts() => Run(true, async (window, _) =>
    {
        var button = Find(window, "SWITCH TO SIMULATION");
        button.BringIntoView();
        Dispatcher.UIThread.RunJobs();
        var at = button.TranslatePoint(new Point(button.Bounds.Width / 2, button.Bounds.Height / 2), window)!.Value;
        window.MouseDown(at, MouseButton.Left);
        await Task.Delay(700); // more than two 250 ms frames
        window.MouseUp(at, MouseButton.Left);
        await Task.Delay(50);
        Assert.True(Shows(window, "USE PHONE SENSORS"));
    });

    [Fact]
    public Task Screens_keep_updating_after_a_tap_and_a_tab_change() => Run(true, async (window, _) =>
    {
        window.MouseDown(new Point(200, 300), MouseButton.Left);
        Go(window, "SENSORS"); // the page leaves while still pressed
        window.MouseUp(new Point(200, 300), MouseButton.Left);
        Go(window, "FLIGHT");
        string Tick() => All<TextBlock>(window).First(t => t.Text?.StartsWith("TICK", StringComparison.Ordinal) == true).Text!;
        var before = Tick();
        await Task.Delay(700);
        Assert.NotEqual(before, Tick());
    });

    [Fact]
    public Task Altitude_above_400_ft_is_refused_and_a_waiver_opens_and_closes() => Run(true, async (window, device) =>
    {
        Go(window, "WAIVER");
        var boxes = All<TextBox>(window).ToList();
        boxes[0].Text = "500";
        Click(window, "SET MAXIMUM");
        Assert.True(Shows(window, "Not changed"));
        Click(window, "OK");
        Assert.False(Shows(window, "Not changed"));

        boxes[1].Text = "107W-TEST"; boxes[2].Text = "Test holder"; boxes[5].Text = "800";
        All<CheckBox>(window).Single().IsChecked = true;
        Click(window, "SAVE WAIVER");
        await Task.Delay(50);
        Assert.True(Shows(window, "Waiver saved"));
        Click(window, "OK");

        Click(window, "SHOW WAIVER");
        Assert.True(Shows(window, "IN DATE"));
        Assert.True(device.ScreenKeptOn);
        Click(window, "CLOSE");
        Assert.False(Shows(window, "IN DATE"));
        Assert.False(device.ScreenKeptOn);
    });

    [Fact]
    public Task Ground_page_says_when_there_is_no_data_and_gives_heights_when_there_is() => Run(true, async (window, device) =>
    {
        Go(window, "GROUND");
        Click(window, "CHECK");
        Assert.True(Shows(window, "Where?"));
        Click(window, "OK");
        Click(window, "USE MY LOCATION");
        Click(window, "CHECK");
        Assert.True(Shows(window, "No ground data here"));

        // Flat ground 400 m up: 30 m clearance is 98.4 ft, and 400 ft less the 5 m margin is 383.6 ft.
        const int n = 200;
        var heights = new float[n * n];
        Array.Fill(heights, 400f);
        new TerrainStore(Path.Combine(device.DataFolder, "terrain")).Save(new TerrainArea("Test field", new GeoPoint(39, -98), 800,
            DateTimeOffset.UtcNow, DateTimeOffset.UtcNow, (int)TerrainArea.RowOf(39) - n / 2, (int)TerrainArea.ColOf(-98) - n / 2, n, n, heights));
        Click(window, "CHECK");
        Assert.True(Shows(window, "1,312 ft"));
        Assert.True(Shows(window, "99 ft"));
        Assert.True(Shows(window, "383 ft"));
        if (Environment.GetEnvironmentVariable("FSCP_SCREENSHOTS") is { Length: > 0 } folder)
        {
            window.Height = 1700;
            Dispatcher.UIThread.RunJobs();
            using var picture = window.CaptureRenderedFrame();
            picture!.Save(Path.Combine(folder, "ground-checked.png"));
        }
        await Task.CompletedTask;
    });

    /// <summary>Uses the real USGS server, so it only runs when asked: set FSCP_USGS_LIVE=1.</summary>
    [Fact]
    public Task Ground_page_downloads_a_real_area_when_asked() => Run(true, async (window, _) =>
    {
        if (Environment.GetEnvironmentVariable("FSCP_USGS_LIVE") != "1") return;
        Go(window, "GROUND");
        Click(window, "USE MY LOCATION");
        Click(window, "DOWNLOAD");
        for (var i = 0; i < 300 && !Shows(window, "Saved on this device."); i++) await Task.Delay(100);
        Assert.True(Shows(window, "Saved on this device."));
        Assert.True(Shows(window, "1 mi around 39.0000, -98.0000"));
        Click(window, "CHECK");
        Assert.True(Shows(window, "Fly no lower than"));
    });

    [Theory]
    [InlineData(true, 0, 0)] [InlineData(true, 30, 0)] [InlineData(true, 0, 20)]
    [InlineData(false, 0, 0)] [InlineData(false, 30, 0)] [InlineData(false, 0, 20)]
    public void Tilting_the_phone_gives_the_same_roll_and_pitch(bool upright, float roll, float pitch)
    {
        const float rad = MathF.PI / 180;
        // Aircraft turn about its own axes (x right wing, y nose, z up), then the way the phone is held.
        var tilt = Quaternion.CreateFromAxisAngle(Vector3.UnitX, pitch * rad) * Quaternion.CreateFromAxisAngle(Vector3.UnitY, roll * rad);
        var hold = upright ? Quaternion.CreateFromAxisAngle(Vector3.UnitX, 90 * rad) : Quaternion.Identity;
        var (r, p, _) = DeviceOrientation.ToAircraftAngles(tilt * hold, upright);
        Assert.Equal(roll, r, 2); Assert.Equal(pitch, p, 2);
    }
}
