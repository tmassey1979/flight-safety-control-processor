using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Fscp.ControlStation.Models;
using Fscp.ControlStation.Services;
using static Fscp.ControlStation.Views.Ui;

namespace Fscp.ControlStation.Views;

/// <summary>Interactive projected wireframe model for visualization, not a physical vehicle model.</summary>
public sealed class Aircraft3DView : Control
{
    private static readonly IBrush Backdrop = Brush.Parse("#0B1624");
    private static readonly IPen Edge = new Pen(Accent, 2.5), Tip = new Pen(Warning, 1.5), Frame = new Pen(Secondary, 1.5);
    private readonly double _roll, _pitch, _yaw;
    public Aircraft3DView(double roll, double pitch, double yaw) { _roll = roll; _pitch = pitch; _yaw = yaw; }
    public override void Render(DrawingContext canvas)
    {
        var bounds = new Rect(Bounds.Size);
        canvas.FillRectangle(Backdrop, bounds);
        var vertices = new (double x, double y, double z)[]
        {
            (0,0,-2.4), (0,0.2,1.8), (0,0.25,0.3),
            (-2.2,0,0.1), (2.2,0,0.1),
            (-1.1,0,1.2), (1.1,0,1.2),
            (-1.1,0,-1.4), (1.1,0,-1.4),
            (-0.25,0.12,1.5), (0.25,0.12,1.5),
            (-0.25,-0.12,-2.1), (0.25,-0.12,-2.1)
        };
        var edges = new (int a,int b)[] { (0,1),(0,2),(2,3),(2,4),(3,4),(1,5),(1,6),(5,3),(6,4),(0,7),(0,8),(7,3),(8,4),(1,9),(1,10),(0,11),(0,12) };
        var projected = new Point[vertices.Length];
        var cy=Math.Cos(_yaw*Math.PI/180); var sy=Math.Sin(_yaw*Math.PI/180);
        var cr=Math.Cos(_roll*Math.PI/180); var sr=Math.Sin(_roll*Math.PI/180);
        var cp=Math.Cos(_pitch*Math.PI/180); var sp=Math.Sin(_pitch*Math.PI/180);
        for (var i=0;i<vertices.Length;i++)
        {
            var (x,y,z)=vertices[i];
            var x1=x*cy-z*sy; var z1=x*sy+z*cy;
            var y2=y*cr-z1*sr; var z2=y*sr+z1*cr;
            var y3=y2*cp-z2*sp; var z3=y2*sp+z2*cp;
            var scale=180/(5.5+z3);
            projected[i]=new Point(bounds.Center.X+x1*scale,bounds.Center.Y-y3*scale);
        }
        foreach (var (a, b) in edges) canvas.DrawLine(Edge, projected[a], projected[b]);
        canvas.DrawEllipse(null, Tip, projected[3], 12, 12); canvas.DrawEllipse(null, Tip, projected[4], 12, 12);
        canvas.DrawRectangle(null, Frame, bounds.Deflate(8), 10, 10);
    }
}

public sealed class Aircraft3DPage(SimulationTelemetryService telemetry) : TelemetryPage(telemetry)
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("SIMULATION VISUALIZATION", "Vehicle attitude model", "Projected 3D wireframe • orientation follows the same recorded simulation frame");
        Stack.Children.Add(Card("Aircraft model", new Aircraft3DView(s.RollDegrees,s.PitchDegrees,s.HeadingDegrees) { Height=300, ClipToBounds=true }));
        Stack.Children.Add(Card("Orientation", Metrics(("ROLL",$"{s.RollDegrees:+0.0;-0.0;0.0}°"),("PITCH",$"{s.PitchDegrees:+0.0;-0.0;0.0}°"),("YAW",$"{s.HeadingDegrees:000}°"))));
        Stack.Children.Add(Muted("This is a schematic visualization mesh. It is not a dimensionally accurate airframe, aerodynamic model, collision model or flight dynamics simulation."));
    }
}
