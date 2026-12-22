using System.Text;

namespace Fscp.ControlStation;

/// <summary>Saves the last crash to a file so it can be copied and sent the next time the app opens.</summary>
public static class CrashDiagnostics
{
    private static readonly object Gate = new();
    private static string? _latestReport;
    private static string? _folder;
    private static string _device = "unknown";

    /// <summary>Call first thing at startup, so a crash while starting is saved too.</summary>
    public static void Start(string folder, string device)
    {
        _folder = folder; _device = device;
        AppDomain.CurrentDomain.UnhandledException += (_, e) =>
        {
            if (e.ExceptionObject is Exception ex) Record(ex, "Unhandled");
        };
    }

    public static void Record(Exception exception, string source)
    {
        var report = new StringBuilder()
            .AppendLine("FSCP CONTROL STATION - DIAGNOSTIC REPORT")
            .AppendLine($"Time (UTC): {DateTimeOffset.UtcNow:O}")
            .AppendLine($"Source: {source}")
            .AppendLine($"Device: {_device}")
            .AppendLine()
            .AppendLine("EXCEPTION")
            .AppendLine(exception.ToString())
            .ToString();

        lock (Gate)
        {
            _latestReport = report;
            try
            {
                if (_folder is null) return;
                Directory.CreateDirectory(_folder);
                File.WriteAllText(Path.Combine(_folder, "last-crash.txt"), report);
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                // The in-memory report is still available if storage is not.
            }
        }
    }

    /// <summary>The latest saved report, or null when there is none.</summary>
    public static string? LatestReport()
    {
        lock (Gate)
        {
            if (_latestReport is not null || _folder is null) return _latestReport;
            try
            {
                var path = Path.Combine(_folder, "last-crash.txt");
                return File.Exists(path) ? File.ReadAllText(path) : null;
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                return null;
            }
        }
    }
}
