using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Controls.Templates;
using Avalonia.Interactivity;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.VisualTree;
using Fscp.ControlStation.Services;
using Fscp.FlightLimits;
using Fscp.Terrain;

namespace Fscp.ControlStation.Views;

/// <summary>The whole app: a tab bar at the bottom, the current page, and full-screen pages and messages on top.</summary>
public sealed class MainView : UserControl
{
    private readonly ContentControl _page = new() { HorizontalContentAlignment = HorizontalAlignment.Stretch, VerticalContentAlignment = VerticalAlignment.Stretch };
    private readonly StackPanel _tabs = new() { Orientation = Orientation.Horizontal };
    private readonly Grid _layers = new();
    private readonly List<(Control View, Action Dismiss)> _overlays = [];
    private TopLevel? _top;

    public MainView(SimulationTelemetryService telemetry, ChipEmulatorService chip, AltitudeLimitStore limits, TerrainStore terrain)
    {
        Background = Ui.PageFill; Foreground = Ui.Primary;
        AddTab("FLIGHT", new FlightDeckPage(telemetry, limits));
        AddTab("WAIVER", new WaiverPage(limits));
        AddTab("GROUND", new GroundPage(terrain, limits, App.Device.Sensors, new UsgsElevation(new HttpClient())));
        AddTab("3D VIEW", new Aircraft3DPage(telemetry));
        AddTab("SENSORS", new SensorsPage(telemetry));
        AddTab("PROPULSION", new PropulsionPage(telemetry));
        AddTab("COMPUTE", new ComputePage(telemetry));
        AddTab("CHIP", new ChipPage(chip));
        AddTab("MISSION", new MissionPage(telemetry, limits));
        AddTab("RECORDER", new RecorderPage(telemetry));

        var bar = new Border { Background = Ui.Bar, Child = new ScrollViewer { Content = _tabs, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled } };
        DockPanel.SetDock(bar, Dock.Bottom);
        _layers.Children.Add(new DockPanel { Children = { bar, _page } });
        Content = _layers;
        ((RadioButton)_tabs.Children[0]).IsChecked = true;
    }

    public static MainView? Of(Control control) => control.FindAncestorOfType<MainView>();

    private void AddTab(string title, Control page)
    {
        var tab = new TabButton(title);
        tab.IsCheckedChanged += (_, _) => { if (tab.IsChecked == true) { _page.Content = page; tab.BringIntoView(); } };
        _tabs.Children.Add(tab);
    }

    /// <summary>Shows a page over everything, including the tabs, until <see cref="Close"/>.</summary>
    public void Open(Control view, Action? dismissed = null)
    {
        _overlays.Add((view, dismissed ?? (() => { })));
        _layers.Children.Add(view);
    }

    public void Close(Control view)
    {
        var index = _overlays.FindIndex(o => o.View == view);
        if (index < 0) return;
        var (_, dismiss) = _overlays[index];
        _overlays.RemoveAt(index);
        _layers.Children.Remove(view);
        dismiss();
    }

    public Task AlertAsync(string title, string message) => AskAsync(title, message, "OK", null);

    /// <summary>True when the first button is chosen. Going back or choosing the second button is false.</summary>
    public Task<bool> AskAsync(string title, string message, string yes, string? no)
    {
        var answer = new TaskCompletionSource<bool>();
        var shade = new Border { Background = new SolidColorBrush(Colors.Black, 0.7), Padding = new Thickness(24) };
        void Answer(bool value) { answer.TrySetResult(value); Close(shade); }
        var buttons = Ui.Column(8, Ui.Button(yes, () => Answer(true), Ui.Teal));
        if (no is not null) buttons.Children.Add(Ui.Button(no, () => Answer(false)));
        shade.Child = new Border
        {
            Background = Ui.Panel, BorderBrush = Ui.Line, BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(12), Padding = new Thickness(18),
            MaxWidth = 440, VerticalAlignment = VerticalAlignment.Center,
            Child = Ui.Column(14, Ui.Text(title, 19, bold: true), Ui.Text(message, 14), buttons)
        };
        Open(shade, () => answer.TrySetResult(false));
        return answer.Task;
    }

    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        _top = TopLevel.GetTopLevel(this);
        if (_top is not null) _top.BackRequested += OnBack;
    }

    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        if (_top is not null) _top.BackRequested -= OnBack;
        base.OnDetachedFromVisualTree(e);
    }

    // Android's back button closes the top page or message; with none open, Android handles it.
    private void OnBack(object? sender, RoutedEventArgs e)
    {
        if (_overlays.Count == 0) return;
        Close(_overlays[^1].View);
        e.Handled = true;
    }

    private sealed class TabButton : RadioButton
    {
        public TabButton(string title)
        {
            GroupName = "tabs"; Content = title;
            var text = Ui.Text(title, 12, Ui.Secondary, true);
            text.VerticalAlignment = VerticalAlignment.Center;
            IsCheckedChanged += (_, _) => text.Foreground = IsChecked == true ? Ui.Accent : Ui.Secondary;
            // Transparent, not empty, so the whole tab can be tapped.
            Template = new FuncControlTemplate<TabButton>((_, _) => new Border { Background = Brushes.Transparent, Padding = new Thickness(14, 0), Height = 48, Child = text });
        }
    }
}
