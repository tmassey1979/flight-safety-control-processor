using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;

namespace Fscp.ControlStation.Views;

/// <summary>Small building blocks shared by every screen.</summary>
internal static class Ui
{
    public static readonly IBrush PageFill = Brush.Parse("#0B1220"), Bar = Brush.Parse("#101B2A"), Panel = Brush.Parse("#121E2E"),
        Inset = Brush.Parse("#0E1927"), Line = Brush.Parse("#26384D"), Primary = Brush.Parse("#E8F0F8"),
        Secondary = Brush.Parse("#91A5BA"), Accent = Brush.Parse("#4CC9A6"), Warning = Brush.Parse("#F3B64B"), Fault = Brush.Parse("#F07178");
    public const string Blue = "#1C3850", Green = "#254A3E", Teal = "#1F6B57", Red = "#57343A";

    public static TextBlock Text(string text, double size, IBrush? color = null, bool bold = false) => new()
    { Text = text, FontSize = size, Foreground = color ?? Primary, FontWeight = bold ? FontWeight.Bold : FontWeight.Normal };
    public static TextBlock Value(string text, double size = 21) => Text(text, size, bold: true);
    public static TextBlock Muted(string text) => Text(text, 12, Secondary);

    public static StackPanel Column(double spacing, params IEnumerable<Control> children)
    {
        var panel = new StackPanel { Spacing = spacing };
        panel.Children.AddRange(children);
        return panel;
    }

    /// <summary>A grid with one row; columns use the usual "*,Auto" form.</summary>
    public static Grid Row(string columns, params Control[] children)
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions(columns), ColumnSpacing = 8 };
        for (var i = 0; i < children.Length; i++) { Grid.SetColumn(children[i], i); grid.Children.Add(children[i]); }
        return grid;
    }

    public static StackPanel Header(string eyebrow, string heading, string? subtitle = null)
    {
        var small = Text(eyebrow, 11, Accent, true); small.LetterSpacing = 2;
        var panel = Column(8, small, Text(heading, 25, bold: true));
        if (subtitle is not null) panel.Children.Add(Muted(subtitle));
        return panel;
    }

    public static Border Card(string title, params IEnumerable<Control> content)
    {
        var heading = Text(title.ToUpperInvariant(), 11, Secondary, true); heading.LetterSpacing = 1.5;
        return new Border { Padding = new Thickness(14), BorderBrush = Line, BorderThickness = new Thickness(1), Background = Panel, CornerRadius = new CornerRadius(12), Child = Column(10, [heading, .. content]) };
    }

    public static Border Status(string name, bool healthy, string detail, string good = "● NORMAL")
    {
        var state = Text(healthy ? good : "● FAULT", 11, healthy ? Accent : Fault, true);
        state.VerticalAlignment = VerticalAlignment.Center;
        return new Border { Padding = new Thickness(10), BorderBrush = Line, BorderThickness = new Thickness(1), Background = Inset, CornerRadius = new CornerRadius(8), Child = Row("*,Auto", Column(2, Text(name, 14, bold: true), Muted(detail)), state) };
    }

    public static Grid Metrics(params (string Name, string Value)[] metrics)
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("*,*"), RowSpacing = 14, ColumnSpacing = 12 };
        for (var i = 0; i < metrics.Length; i++)
        {
            if (i % 2 == 0) grid.RowDefinitions.Add(new RowDefinition(GridLength.Auto));
            var cell = Column(3, Muted(metrics[i].Name), Value(metrics[i].Value, 20));
            Grid.SetColumn(cell, i % 2); Grid.SetRow(cell, i / 2); grid.Children.Add(cell);
        }
        return grid;
    }

    public static Button Button(string text, Action action, string background = Blue)
    {
        var label = Text(text, 14); label.TextAlignment = TextAlignment.Center;
        var button = new Button
        {
            Content = label, Background = Brush.Parse(background), MinHeight = 44, CornerRadius = new CornerRadius(8), Padding = new Thickness(14, 10),
            HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Center, VerticalContentAlignment = VerticalAlignment.Center
        };
        button.Click += (_, _) => action();
        return button;
    }

    /// <summary>A button for work that takes time or can fail. It is off while working and shows any error.</summary>
    public static Button Button(string text, Func<Task> action, string background = Blue)
    {
        Button button = null!;
        async void Run()
        {
            var host = MainView.Of(button);
            button.IsEnabled = false;
            try { await action(); }
            catch (Exception ex) { if (host is not null) await host.AlertAsync("That did not work", ex.Message); }
            finally { button.IsEnabled = true; }
        }
        // Run has to be passed as an Action; a lambda would pick this same overload again.
        button = Button(text, (Action)Run, background);
        return button;
    }
}
