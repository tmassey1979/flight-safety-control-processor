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
    private TextView? _nativeErrorDetails;

    protected override void OnCreate(Bundle? savedInstanceState)
    {
        // Do not call MAUI, storage, Toast, or Android UI APIs before this completes.
        try
        {
            base.OnCreate(savedInstanceState);
        }
        catch (Exception exception)
        {
            var report = BuildReport("MauiAppCompatActivity.base.OnCreate", exception);
            WriteEmergencyReport(report);
            ShowNativeStartupError(report);
            return;
        }

        var stage = "Activity initialized";
        try
        {
            Android.Util.Log.Info("FSCP_STARTUP", stage);
            var filesDirectory = FilesDir?.AbsolutePath
                ?? throw new IOException("Android returned a null app files directory.");
            var markerPath = Path.Combine(filesDirectory, StartupMarkerName);

            stage = "Read previous startup marker";
            Android.Util.Log.Info("FSCP_STARTUP", stage);
            if (File.Exists(markerPath))
            {
                var previousAttempt = File.ReadAllText(markerPath);
                WriteEmergencyReport(BuildReport("Previous startup did not complete", new Exception(previousAttempt)));
                File.Delete(markerPath);
            }

            stage = "Write current startup marker";
            Android.Util.Log.Info("FSCP_STARTUP", stage);
            var startupDetails =
                $"Startup began (UTC): {DateTimeOffset.UtcNow:O}{System.Environment.NewLine}" +
                $"Device: {Build.Manufacturer} {Build.Model}{System.Environment.NewLine}" +
                $"Android: {Build.VERSION.Release} (API {Build.VERSION.SdkInt})";
            File.WriteAllText(markerPath, startupDetails);

            stage = "Write startup report";
            Android.Util.Log.Info("FSCP_STARTUP", stage);
            var report = BuildReport("Android startup entered", new Exception(startupDetails));
            var result = PersistStartupReport(report);
            Android.Util.Log.Info("FSCP_STARTUP", result);
            Toast.MakeText(this, result, ToastLength.Long)?.Show();

            stage = "OnCreate completed";
            Android.Util.Log.Info("FSCP_STARTUP", stage);
        }
        catch (Exception exception)
        {
            var report = BuildReport($"Startup stage failed: {stage}", exception);
            WriteEmergencyReport(report);
            ShowNativeStartupError(report);
        }
    }

    private void WriteEmergencyReport(string report)
    {
        try
        {
            var directory = FilesDir?.AbsolutePath;
            if (!string.IsNullOrWhiteSpace(directory))
            {
                File.WriteAllText(Path.Combine(directory, "fscp-emergency-startup.txt"), report);
                File.AppendAllText(Path.Combine(directory, "fscp-startup-trace.txt"),
                    $"{DateTimeOffset.UtcNow:O} {report}{System.Environment.NewLine}");
            }
        }
        catch (Exception writeException)
        {
            Android.Util.Log.Error("FSCP_STARTUP", $"Emergency report write failed: {writeException}");
        }

        Android.Util.Log.Error("FSCP_STARTUP", report);
        _pendingStartupReport = report;
    }

    private void LaunchSavePicker()
    {
        if (_pendingStartupReport is null) return;
        try
        {
            var intent = new Intent(Intent.ActionCreateDocument);
            intent.AddCategory(Intent.CategoryOpenable);
            intent.SetType("text/plain");
            intent.PutExtra(Intent.ExtraTitle, $"fscp-startup-{DateTime.UtcNow:yyyyMMdd-HHmmss}.txt");
            StartActivityForResult(intent, SaveStartupReportRequestCode);
        }
        catch (Exception exception)
        {
            Android.Util.Log.Error("FSCP_STARTUP", $"Save picker launch failed: {exception}");
            Toast.MakeText(this, $"Could not open Save dialog: {exception.GetType().Name}", ToastLength.Long)?.Show();
        }
    }

    protected override void OnActivityResult(int requestCode, Result resultCode, Intent? data)
    {
        base.OnActivityResult(requestCode, resultCode, data);
        if (requestCode != SaveStartupReportRequestCode) return;
        if (resultCode != Result.Ok || data?.Data is null)
        {
            Toast.MakeText(this, "Report was not saved.", ToastLength.Long)?.Show();
            return;
        }

        try
        {
            using var output = ContentResolver!.OpenOutputStream(data.Data)
                ?? throw new IOException("Android could not open the selected file.");
            using var writer = new StreamWriter(output);
            writer.Write(_pendingStartupReport ?? "No report content was retained.");
            Toast.MakeText(this, "Startup report saved.", ToastLength.Long)?.Show();
        }
        catch (Exception exception)
        {
            Android.Util.Log.Error("FSCP_STARTUP", $"Report save failed: {exception}");
            Toast.MakeText(this, $"Report save failed: {exception.GetType().Name}", ToastLength.Long)?.Show();
        }
    }

    internal static void MarkStartupComplete()
    {
        try
        {
            var path = Path.Combine(Android.App.Application.Context!.FilesDir!.AbsolutePath, StartupMarkerName);
            if (File.Exists(path)) File.Delete(path);
            Android.Util.Log.Info("FSCP_STARTUP", "MAUI root page Loaded; startup complete.");
        }
        catch (Exception exception)
        {
            Android.Util.Log.Warn("FSCP_STARTUP", $"Could not clear startup marker: {exception}");
        }
    }

    private static string BuildReport(string source, Exception exception) =>
        new StringBuilder()
            .AppendLine("FSCP CONTROL STATION - ANDROID STARTUP REPORT")
            .AppendLine($"Time (UTC): {DateTimeOffset.UtcNow:O}")
            .AppendLine($"Source: {source}")
            .AppendLine($"Device: {Build.Manufacturer} {Build.Model}")
            .AppendLine($"Android: {Build.VERSION.Release} (API {Build.VERSION.SdkInt})")
            .AppendLine()
            .AppendLine(exception.ToString())
            .ToString();

    private string PersistStartupReport(string report)
    {
        var privatePath = Path.Combine(FilesDir!.AbsolutePath, "fscp-last-startup-report.txt");
        File.WriteAllText(privatePath, report);

        if (!OperatingSystem.IsAndroidVersionAtLeast(29))
            return "Startup report saved in app-private storage; Android version does not support this Downloads export.";

        try
        {
            var values = new ContentValues();
            var fileName = $"fscp-startup-{DateTime.UtcNow:yyyyMMdd-HHmmss}.txt";
            values.Put(Android.Provider.MediaStore.MediaColumns.DisplayName, fileName);
            values.Put(Android.Provider.MediaStore.MediaColumns.MimeType, "text/plain");
            values.Put(Android.Provider.MediaStore.MediaColumns.RelativePath, "Download/FSCP");
            var uri = ContentResolver?.Insert(Android.Provider.MediaStore.Downloads.ExternalContentUri, values)
                ?? throw new IOException("MediaStore did not create a Downloads entry.");
            using var output = ContentResolver!.OpenOutputStream(uri)
                ?? throw new IOException("MediaStore did not open the Downloads entry.");
            using var writer = new StreamWriter(output);
            writer.Write(report);
            return $"FSCP report saved to Downloads/FSCP/{fileName}";
        }
        catch (Exception exception)
        {
            _pendingStartupReport = report;
            return $"Downloads export failed ({exception.GetType().Name}); report retained privately.";
        }
    }

    private void ShowNativeStartupError(string report)
    {
        try
        {
            var layout = new LinearLayout(this) { Orientation = Orientation.Vertical };
            layout.SetPadding(28, 40, 28, 24);
            layout.SetBackgroundColor(Android.Graphics.Color.Rgb(11, 18, 32));

            var heading = new TextView(this) { Text = "FSCP STARTUP ERROR", TextSize = 22 };
            heading.SetTextColor(Android.Graphics.Color.White);
            layout.AddView(heading);

            _nativeErrorDetails = new TextView(this) { Text = report, TextSize = 12 };
            _nativeErrorDetails.SetTextColor(Android.Graphics.Color.LightGray);
            _nativeErrorDetails.SetTextIsSelectable(true);
            layout.AddView(_nativeErrorDetails, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MatchParent, 0, 1));

            var save = new Android.Widget.Button(this) { Text = "SAVE DIAGNOSTIC REPORT" };
            save.Click += (_, _) => LaunchSavePicker();
            layout.AddView(save);

            SetContentView(layout);
        }
        catch (Exception displayException)
        {
            Android.Util.Log.Error("FSCP_STARTUP", $"Native error screen failed: {displayException}\n{report}");
        }
    }
}
