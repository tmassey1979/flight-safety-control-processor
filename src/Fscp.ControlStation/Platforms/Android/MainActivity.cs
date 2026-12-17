using Android.App;
using Android.Content;
using Android.Content.PM;
using Android.OS;
using Android.Views;
using Android.Widget;
using System.Text;

namespace Fscp.ControlStation;

[Activity(Theme = "@android:style/Theme.Material.NoActionBar", MainLauncher = true, LaunchMode = LaunchMode.SingleTop,
    ConfigurationChanges = ConfigChanges.ScreenSize | ConfigChanges.Orientation | ConfigChanges.UiMode |
                           ConfigChanges.ScreenLayout | ConfigChanges.SmallestScreenSize | ConfigChanges.Density)]
public class MainActivity : MauiAppCompatActivity
{
    private const string StartupMarkerName = "fscp-startup-in-progress.txt";

    protected override void OnCreate(Bundle? savedInstanceState)
    {
        var markerPath = Path.Combine(FilesDir!.AbsolutePath, StartupMarkerName);

        // A marker left by the previous process means the MAUI root page never reported Loaded.
        // Save that evidence before trying to initialize MAUI again.
        try
        {
            if (File.Exists(markerPath))
            {
                var previousAttempt = File.ReadAllText(markerPath);
                PersistStartupReport(BuildReport(
                    "Previous startup did not complete",
                    previousAttempt));
                File.Delete(markerPath);
            }

            var startupDetails =
                $"Startup began (UTC): {DateTimeOffset.UtcNow:O}{System.Environment.NewLine}" +
                $"Device: {Build.Manufacturer} {Build.Model}{System.Environment.NewLine}" +
                $"Android: {Build.VERSION.Release} (API {Build.VERSION.SdkInt})";
            File.WriteAllText(markerPath, startupDetails);

            // Export a trace on EVERY launch. This must not depend on detecting a previous
            // crash, because a failure after the first page loads would otherwise leave no file.
            PersistStartupReport(BuildReport("Android startup entered", startupDetails));
        }
        catch (Exception diagnosticException)
        {
            Android.Util.Log.Error("FSCP", $"Could not write startup marker: {diagnosticException}");
        }

        try
        {
            // Keep the marker until the MAUI root page has actually loaded. Android OnCreate
            // completing does not mean MAUI has finished constructing or displaying the UI.
            base.OnCreate(savedInstanceState);
        }
        catch (Exception exception)
        {
            var report = BuildReport("Android OnCreate exception", exception.ToString());
            PersistStartupReport(report);
            ShowNativeStartupError(report);
        }
    }

    internal static void MarkStartupComplete()
    {
        try
        {
            var markerPath = Path.Combine(Android.App.Application.Context!.FilesDir!.AbsolutePath, StartupMarkerName);
            if (File.Exists(markerPath)) File.Delete(markerPath);
        }
        catch (Exception exception)
        {
            Android.Util.Log.Warn("FSCP", $"Could not clear startup marker after first page loaded: {exception}");
        }
    }

    private static string BuildReport(string source, string details) =>
        new StringBuilder()
            .AppendLine("FSCP CONTROL STATION - ANDROID STARTUP REPORT")
            .AppendLine($"Time (UTC): {DateTimeOffset.UtcNow:O}")
            .AppendLine($"Source: {source}")
            .AppendLine($"Device: {Build.Manufacturer} {Build.Model}")
            .AppendLine($"Android: {Build.VERSION.Release} (API {Build.VERSION.SdkInt})")
            .AppendLine()
            .AppendLine(details)
            .ToString();

    private void PersistStartupReport(string report)
    {
        // Always keep a private copy, even if public Downloads is unavailable.
        try
        {
            File.WriteAllText(Path.Combine(FilesDir!.AbsolutePath, "fscp-last-startup-report.txt"), report);
        }
        catch (Exception exception)
        {
            Android.Util.Log.Error("FSCP", $"Private report write failed: {exception}");
        }

        // Android 10+ MediaStore lets us write to Downloads without broad storage permission.
        if (!OperatingSystem.IsAndroidVersionAtLeast(29))
        {
            Android.Util.Log.Warn("FSCP", "Public Downloads export requires Android 10 or newer.");
            return;
        }

        try
        {
            var values = new ContentValues();
            var fileName = $"fscp-startup-{DateTime.UtcNow:yyyyMMdd-HHmmss}.txt";
            values.Put("_display_name", fileName);
            values.Put("mime_type", "text/plain");
            values.Put("relative_path", "Download/FSCP");

            var uri = ContentResolver?.Insert(
                Android.Provider.MediaStore.Downloads.ExternalContentUri, values);

            if (uri is null)
                throw new IOException("Android did not create a Downloads file.");

            using var output = ContentResolver!.OpenOutputStream(uri);
            if (output is null)
                throw new IOException("Android did not open the Downloads file.");

            using var writer = new StreamWriter(output);
            writer.Write(report);
            Android.Util.Log.Error("FSCP", $"Startup report saved to Downloads/FSCP/{fileName}");
        }
        catch (Exception exception)
        {
            Android.Util.Log.Error("FSCP", $"Public Downloads report write failed: {exception}");
        }
    }

    private void ShowNativeStartupError(string report)
    {
        try
        {
            var layout = new LinearLayout(this)
            {
                Orientation = Orientation.Vertical
            };
            layout.SetPadding(32, 48, 32, 32);
            layout.SetBackgroundColor(Android.Graphics.Color.Rgb(11, 18, 32));

            var heading = new TextView(this)
            {
                Text = "FSCP COULD NOT START",
                TextSize = 22
            };
            heading.SetTextColor(Android.Graphics.Color.White);
            layout.AddView(heading);

            var location = new TextView(this)
            {
                Text = "A diagnostic report was saved in Files > Downloads > FSCP.",
                TextSize = 14
            };
            location.SetTextColor(Android.Graphics.Color.LightGreen);
            layout.AddView(location);

            var details = new TextView(this)
            {
                Text = report,
                TextSize = 12
            };
            details.SetTextColor(Android.Graphics.Color.LightGray);
            details.SetTextIsSelectable(true);
            layout.AddView(details, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MatchParent, 0, 1));

            SetContentView(layout);
        }
        catch (Exception displayException)
        {
            Android.Util.Log.Error("FSCP", $"Native diagnostic screen failed: {displayException}\n{report}");
        }
    }
}
