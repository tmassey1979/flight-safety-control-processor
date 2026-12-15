using Fscp.ControlStation.Models;
using Fscp.ControlStation.Services;

namespace Fscp.ControlStation.Views;

/// <summary>Interactive projected wireframe model for visualization, not a physical vehicle model.</summary>
public sealed class Aircraft3DDrawable : IDrawable
{
    private readonly double _roll, _pitch, _yaw;
    public Aircraft3DDrawable(double roll, double pitch, double yaw) { _roll = roll; _pitch = pitch; _yaw = yaw; }
    public void Draw(ICanvas canvas, RectF bounds)
    {
        canvas.FillColor = Color.FromArgb("#0B1624"); canvas.FillRectangle(bounds);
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
        var projected = new PointF[vertices.Length];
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
            projected[i]=new PointF((float)(bounds.Center.X+x1*scale),(float)(bounds.Center.Y-y3*scale));
        }
        canvas.StrokeSize=2.5f; canvas.StrokeColor=Color.FromArgb("#4CC9A6");
        foreach(var (a,b) in edges) canvas.DrawLine(projected[a],projected[b]);
        canvas.StrokeColor=Color.FromArgb("#F3B64B"); canvas.StrokeSize=1.5f;
        canvas.DrawCircle(projected[3].X,projected[3].Y,12); canvas.DrawCircle(projected[4].X,projected[4].Y,12);
        canvas.StrokeColor=Color.FromArgb("#91A5BA"); canvas.DrawRoundedRectangle(8,8,bounds.Width-16,bounds.Height-16,10);
    }
}

public sealed class Aircraft3DPage(SimulationTelemetryService telemetry) : ControlStationPageBase(telemetry, "3D VEHICLE")
{
    protected override void Render(TelemetrySnapshot s)
    {
        Reset("SIMULATION VISUALIZATION", "Vehicle attitude model", "Projected 3D wireframe • orientation follows the same recorded simulation frame");
        Stack.Children.Add(Card("Aircraft model", new GraphicsView { HeightRequest=300, Drawable=new Aircraft3DDrawable(s.RollDegrees,s.PitchDegrees,s.HeadingDegrees) }));
        Stack.Children.Add(Card("Orientation", Metrics(("ROLL",$"{s.RollDegrees:+0.0;-0.0;0.0}°"),("PITCH",$"{s.PitchDegrees:+0.0;-0.0;0.0}°"),("YAW",$"{s.HeadingDegrees:000}°"))));
        Stack.Children.Add(Muted("This is a schematic visualization mesh. It is not a dimensionally accurate airframe, aerodynamic model, collision model or flight dynamics simulation."));
    }
}
