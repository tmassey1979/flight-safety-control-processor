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
    private const int SaveStartupReportRequestCode = 4701;
    private string? _pendingStartupReport;
    private bool _savePickerLaunched;

    protected override void OnCreate(Bundle? savedInstanceState)
    {
        // Android requires the platform Activity initialization before using Activity UI,
        // ContentResolver, or launching another Activity. Keep this call first.
        try
        {
            base.OnCreate(savedInstanceState);
        }
        catch (Exception exception)
        {
            var report = BuildReport("Android base OnCreate exception", exception.ToString());
            PersistStartupReport(report);
            ShowNativeStartupError(report);
            LaunchSavePickerIfNeeded();
            return;
        }

        var markerPath = Path.Combine(FilesDir!.AbsolutePath, StartupMarkerName);
        var startupDetails =
            $"Startup began (UTC): {DateTimeOffset.UtcNow:O}{System.Environment.NewLine}" +
            $"Device: {Build.Manufacturer} {Build.Model}{System.Environment.NewLine}" +
            $"Android: {Build.VERSION.Release} (API {Build.VERSION.SdkInt})";

        // A marker left by the previous process means the MAUI root page never reported Loaded.
        // Read it only after the Android Activity has been initialized.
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

            File.WriteAllText(markerPath, startupDetails);
        }
        catch (Exception diagnosticException)
        {
            Android.Util.Log.Error("FSCP", $"Could not update startup marker: {diagnosticException}");
        }

        // Export only after base.OnCreate has completed. In particular, do not show a Toast
        // or launch the SAF picker before Android has initialized this Activity.
        try
        {
            var exportResult = PersistStartupReport(BuildReport("Android startup entered", startupDetails));
            Toast.MakeText(this, exportResult, ToastLength.Long)?.Show();
            LaunchSavePickerIfNeeded();
        }
        catch (Exception diagnosticException)
        {
            Android.Util.Log.Error("FSCP", $"Startup diagnostic export failed: {diagnosticException}");
        }
    }

    private void LaunchSavePickerIfNeeded()
    {
        if (_pendingStartupReport is null || _savePickerLaunched) return;

        try
        {
            var intent = new Intent(Intent.ActionCreateDocument);
            intent.AddCategory(Intent.CategoryOpenable);
            intent.SetType("text/plain");
            intent.PutExtra(Intent.ExtraTitle, $"fscp-startup-{DateTime.UtcNow:yyyyMMdd-HHmmss}.txt");
            _savePickerLaunched = true;
            StartActivityForResult(intent, SaveStartupReportRequestCode);
        }
        catch (Exception exception)
        {
            _savePickerLaunched = false;
            Android.Util.Log.Error("FSCP", $"Could not open Android Save file picker: {exception}");
            Toast.MakeText(this,
                $"Could not open Save file picker: {exception.GetType().Name}",
                ToastLength.Long)?.Show();
        }
    }

    protected override void OnActivityResult(int requestCode, Result resultCode, Intent? data)
    {
        base.OnActivityResult(requestCode, resultCode, data);
        if (requestCode != SaveStartupReportRequestCode) return;

        if (resultCode != Result.Ok || data?.Data is null)
        {
            Toast.MakeText(this, "Startup report was not saved. You cancelled the Save dialog.",
                ToastLength.Long)?.Show();
            return;
        }

        try
        {
            using var output = ContentResolver!.OpenOutputStream(data.Data);
            if (output is null) throw new IOException("Android could not open the selected file.");
            using var writer = new StreamWriter(output);
            writer.Write(_pendingStartupReport ?? "No startup report content was retained.");
            _pendingStartupReport = null;
            Toast.MakeText(this, "Startup report saved to the location you selected.",
                ToastLength.Long)?.Show();
        }
        catch (Exception exception)
        {
            Android.Util.Log.Error("FSCP", $"Saving startup report through picker failed: {exception}");
            Toast.MakeText(this, $"Save failed: {exception.GetType().Name}",
                ToastLength.Long)?.Show();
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

    private string PersistStartupReport(string report)
    {
        var privateSaved = false;
        string? privatePath = null;
        // Always keep a private copy, even if public Downloads is unavailable.
        try
        {
            privatePath = Path.Combine(FilesDir!.AbsolutePath, "fscp-last-startup-report.txt");
            File.WriteAllText(privatePath, report);
            privateSaved = true;
        }
        catch (Exception exception)
        {
            Android.Util.Log.Error("FSCP", $"Private report write failed: {exception}");
        }

        // Android 10+ MediaStore lets us write to Downloads without broad storage permission.
        if (!OperatingSystem.IsAndroidVersionAtLeast(29))
        {
            Android.Util.Log.Warn("FSCP", "Public Downloads export requires Android 10 or newer.");
            return privateSaved ? "Startup trace saved privately; public Downloads export needs Android 10+." : "Startup trace could not be saved.";
        }

        try
        {
            var values = new ContentValues();
            var fileName = $"fscp-startup-{DateTime.UtcNow:yyyyMMdd-HHmmss}.txt";
            values.Put(Android.Provider.MediaStore.MediaColumns.DisplayName, fileName);
            values.Put(Android.Provider.MediaStore.MediaColumns.MimeType, "text/plain");
            values.Put(Android.Provider.MediaStore.MediaColumns.RelativePath, "Download/FSCP");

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
            return $"FSCP trace saved: Downloads/FSCP/{fileName}";
        }
        catch (Exception exception)
        {
            Android.Util.Log.Error("FSCP", $"Public Downloads report write failed: {exception}");
            _pendingStartupReport = report;
            return privateSaved
                ? $"Downloads export failed ({exception.GetType().Name}). Private copy exists inside app storage."
                : $"Startup trace export failed ({exception.GetType().Name}).";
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
