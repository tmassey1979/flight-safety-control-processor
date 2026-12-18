using Android.App;
using Android.Content;
using Android.OS;
using Android.Provider;
using Android.Runtime;
using System.Text;

namespace Fscp.ControlStation;

[Application]
public class MainApplication : MauiApplication
{
    private static readonly object Gate = new();
    private static readonly StringBuilder EarlyLog = new();
    private static Android.Net.Uri? _reportUri;
    private static string? _reportName;

    public MainApplication(IntPtr handle, JniHandleOwnership ownership) : base(handle, ownership) { }

    public override void OnCreate()
    {
        // This runs before MAUI initializes. Keep it native and independent of MAUI services.
        RecordEarlyCheckpoint("Android Application.OnCreate entered");
        base.OnCreate();
        RecordEarlyCheckpoint("Android Application.OnCreate completed");
    }

    private static void RecordEarlyCheckpoint(string checkpoint)
    {
        lock (Gate)
        {
            try
            {
                EarlyLog.AppendLine($"{DateTimeOffset.UtcNow:O} | {checkpoint}");
                EarlyLog.AppendLine($"Device: {Build.Manufacturer} {Build.Model}; Android {Build.VERSION.Release} (API {Build.VERSION.SdkInt})");

                if (Build.VERSION.SdkInt < BuildVersionCodes.Q)
                    return;

                var context = Android.App.Application.Context;
                var resolver = context.ContentResolver!;
                if (_reportUri is null)
                {
                    _reportName = $"FSCP-earliest-startup-{DateTime.UtcNow:yyyyMMdd-HHmmss}.txt";
                    using var values = new ContentValues();
                    values.Put(MediaStore.MediaColumns.DisplayName, _reportName);
                    values.Put(MediaStore.MediaColumns.MimeType, "text/plain");
                    values.Put(MediaStore.MediaColumns.RelativePath, "Download/FSCP");
                    _reportUri = resolver.Insert(MediaStore.Downloads.ExternalContentUri, values);
                }

                if (_reportUri is null)
                    return;

                using var output = resolver.OpenOutputStream(_reportUri, "w");
                if (output is null)
                    return;
                var bytes = Encoding.UTF8.GetBytes(EarlyLog.ToString());
                output.Write(bytes, 0, bytes.Length);
                output.Flush();
            }
            catch (Exception exception)
            {
                Android.Util.Log.Error("FSCP_EARLY_STARTUP", $"Early checkpoint export failed: {exception}");
            }
        }
    }

    protected override MauiApp CreateMauiApp() => MauiProgram.CreateMauiApp();
}
