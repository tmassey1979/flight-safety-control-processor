using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Threading;

namespace Fscp.ControlStation.Views;

/// <summary>
/// A scrolling page that is redrawn from each new frame while it is on screen. Redrawing replaces the buttons,
/// so it waits while a finger or mouse button is down; otherwise a tap that spans a frame would be lost.
/// </summary>
public abstract class LivePage<T> : UserControl
{
    private bool _pressed, _waiting;
    protected readonly StackPanel Stack = new() { Margin = new Thickness(16, 14), Spacing = 12 };

    protected LivePage()
    {
        Background = Ui.PageFill;
        Content = new ScrollViewer { Content = Stack };
        AddHandler(PointerPressedEvent, (_, _) => _pressed = true, RoutingStrategies.Tunnel, true);
        AddHandler(PointerReleasedEvent, (_, _) => Released(), RoutingStrategies.Tunnel | RoutingStrategies.Bubble, true);
        AddHandler(PointerCaptureLostEvent, (_, _) => Released(), RoutingStrategies.Bubble | RoutingStrategies.Direct, true);
    }

    protected abstract T Current { get; }
    protected abstract void Subscribe(Action<T> handler);
    protected abstract void Unsubscribe(Action<T> handler);
    protected abstract void Render(T frame);

    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        _pressed = _waiting = false;
        Subscribe(OnFrame);
        Redraw();
    }

    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        Unsubscribe(OnFrame);
        base.OnDetachedFromVisualTree(e);
    }

    protected void Redraw() { Stack.Children.Clear(); Render(Current); }

    private void OnFrame(T _)
    {
        // Frames come from a timer thread. One queued redraw is enough; it reads the newest frame.
        if (Interlocked.Exchange(ref _waiting, true)) return;
        Dispatcher.UIThread.Post(() =>
        {
            if (_pressed) return; // Released() redraws.
            Volatile.Write(ref _waiting, false);
            if (TopLevel.GetTopLevel(this) is not null) Redraw();
        });
    }

    private void Released()
    {
        if (!_pressed) return;
        _pressed = false;
        // Posted so that the button's own click runs first.
        Dispatcher.UIThread.Post(() =>
        {
            Volatile.Write(ref _waiting, false);
            if (!_pressed && TopLevel.GetTopLevel(this) is not null) Redraw();
        });
    }
}
