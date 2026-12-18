using Fscp.ControlStation.Services;
namespace Fscp.ControlStation;
public partial class App : Application
{
    private readonly PhoneSensorService _phoneSensors;
    public App(AppShell shell, PhoneSensorService phoneSensors) { InitializeComponent(); _phoneSensors = phoneSensors; MainPage = shell; }

    protected override void OnStart()
    {
        base.OnStart();
        // Start sensors once the window exists so the location permission prompt can be shown.
        MainThread.BeginInvokeOnMainThread(async () => await _phoneSensors.StartAsync());
    }
}
