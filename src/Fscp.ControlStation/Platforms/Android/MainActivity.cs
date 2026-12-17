using Android.App;
using Android.Content;
using Android.Content.PM;
using Android.OS;
using Android.Views;
using Android.Widget;

namespace Fscp.ControlStation;

[Activity(Theme = "@android:style/Theme.Material.NoActionBar", MainLauncher = true, LaunchMode = LaunchMode.SingleTop,
    ConfigurationChanges = ConfigChanges.ScreenSize | ConfigChanges.Orientation | ConfigChanges.UiMode |
                           ConfigChanges.ScreenLayout | ConfigChanges.SmallestScreenSize | ConfigChanges.Density)]
public class MainActivity : MauiAppCompatActivity
{
    protected override void OnCreate(Bundle? savedInstanceState)
    {
        try
        {
            base.OnCreate(savedInstanceState);
        }
        catch (Exception exception)
        {
            ShowNativeStartupError(exception);
        }
    }

    private void ShowNativeStartupError(Exception exception)
    {
        var report = new System.Text.StringBuilder()
            .AppendLine("FSCP CONTROL STATION - ANDROID STARTUP FAILURE")
            .AppendLine($"Time (UTC): {DateTimeOffset.UtcNow:O}")
            .AppendLine($"Device: {Build.Manufacturer} {Build.Model}")
            .AppendLine($"Android: {Build.VERSION.Release} (API {Build.VERSION.SdkInt})")
            .AppendLine()
            .AppendLine(exception.ToString())
            .ToString();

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
                TextSize = 22,
                SetTextColor = { }
            };
            heading.SetTextColor(Android.Graphics.Color.White);
            layout.AddView(heading);

            var details = new TextView(this)
            {
                Text = report,
                TextSize = 12
            };
            details.SetTextColor(Android.Graphics.Color.LightGray);
            layout.AddView(details, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MatchParent, 0, 1));

            var copy = new Button(this) { Text = "COPY ERROR DETAILS" };
            copy.Click += (_, _) =>
            {
                try
                {
                    var clipboard = GetSystemService(ClipboardService) as ClipboardManager;
                    clipboard?.SetPrimaryClip(ClipData.NewPlainText("FSCP startup error", report));
                    copy.Text = "COPIED - PASTE INTO CHATGPT";
                }
                catch (Exception copyException)
                {
                    copy.Text = $"COPY FAILED: {copyException.Message}";
                }
            };
            layout.AddView(copy);
            SetContentView(layout);
        }
        catch
        {
            // If even the native fallback cannot be created, retain the original Android failure.
            Android.Util.Log.Error("FSCP", report);
            throw;
        }

        Android.Util.Log.Error("FSCP", report);
    }
}
