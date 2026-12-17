using System.Text;
#if ANDROID
using Android.Content;
using Android.OS;
using Android.Provider;
#endif

namespace Fscp.ControlStation;

/// <summary>Persistent startup breadcrumbs with a compact, shareable diagnostic report.</summary>
public sealed class StartupDiagnosticsService
{
    private const long MaxLogBytes = 512 * 1024;
    private const int MaxReportCharacters = 12 * 1024;
    private const int MaxCheckpointLines = 25;
    private const int MaxExceptionLines = 10;
    private const string LogFileName = "FSCP-startup-diagnostics.log";
    private const string ReportFileName = "FSCP-diagnostic-report.txt";
    private readonly object _gate = new();
    private readonly string _logPath;
    private readonly string _markerPath;
    private string _exportStatus = "Diagnostic report has not been exported.";

    public StartupDiagnosticsService()
    {
        var directory = Path.Combine(FileSystem.AppDataDirectory, "Diagnostics");
        _logPath = Path.Combine(directory, LogFileName);
        _markerPath = Path.Combine(directory, "startup-in-progress.marker");
    }

    public void BeginLaunch()
    {
        lock (_gate)
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(_logPath)!);
                if (File.Exists(_markerPath))
                    AppendUnsafe("CRASH SUSPECTED: previous process exited before startup completed.");
                File.WriteAllText(_markerPath, DateTimeOffset.UtcNow.ToString("O"));
                AppendUnsafe($"\n=== LAUNCH {DateTimeOffset.UtcNow:O} ===");
                AppendUnsafe($"App: {AppInfo.Name} {AppInfo.VersionString} ({AppInfo.BuildString})");
                AppendUnsafe($"Device: {DeviceInfo.Manufacturer} {DeviceInfo.Model}; {DeviceInfo.Platform} {DeviceInfo.VersionString}");
                AppendUnsafe($"Runtime: {System.Environment.Version}");
                ExportToDocumentsUnsafe();
            }
            catch { /* Diagnostics must never prevent app startup. */ }
        }

        AppDomain.CurrentDomain.UnhandledException += (_, args) =>
            RecordException("AppDomain.UnhandledException", args.ExceptionObject as Exception);
        TaskScheduler.UnobservedTaskException += (_, args) =>
            RecordException("TaskScheduler.UnobservedTaskException", args.Exception);
#if ANDROID
        Android.Runtime.AndroidEnvironment.UnhandledExceptionRaiser += (_, args) =>
            RecordException("AndroidEnvironment.UnhandledExceptionRaiser", args.Exception);
#endif
    }

    public void RecordCheckpoint(string name)
    {
        lock (_gate)
        {
            try
            {
                AppendUnsafe($"CHECKPOINT {DateTimeOffset.UtcNow:O} | {name}");
                ExportToDocumentsUnsafe();
            }
            catch { }
        }
    }

    public void RecordException(string source, Exception? exception)
    {
        lock (_gate)
        {
            try
            {
                AppendUnsafe($"\n!!! EXCEPTION {DateTimeOffset.UtcNow:O} | {source} !!!");
                AppendUnsafe(exception?.ToString() ?? "Exception details unavailable.");
                ExportToDocumentsUnsafe();
            }
            catch { }
        }
    }

    public void MarkLaunchCompleted()
    {
        lock (_gate)
        {
            try
            {
                AppendUnsafe($"STARTUP COMPLETED {DateTimeOffset.UtcNow:O}");
                if (File.Exists(_markerPath)) File.Delete(_markerPath);
                ExportToDocumentsUnsafe();
            }
            catch { }
        }
    }

    public string GetReport()
    {
        lock (_gate)
        {
            try { return File.Exists(_logPath) ? File.ReadAllText(_logPath) : "No startup diagnostics have been recorded yet."; }
            catch (Exception ex) { return $"Could not read diagnostics: {ex.GetType().Name}"; }
        }
    }

    public string GetCompactReport()
    {
        lock (_gate)
        {
            try { return BuildCompactReportUnsafe(); }
            catch (Exception ex) { return $"FSCP DIAGNOSTIC REPORT\nReport generation failed: {ex.GetType().Name}"; }
        }
    }

    public string GetExportStatus()
    {
        lock (_gate) return _exportStatus;
    }

    private void AppendUnsafe(string line)
    {
        File.AppendAllText(_logPath, line + System.Environment.NewLine, Encoding.UTF8);
        var info = new FileInfo(_logPath);
        if (info.Length > MaxLogBytes)
        {
            var content = File.ReadAllText(_logPath);
            var keepFrom = Math.Max(0, content.Length - (int)(MaxLogBytes * 0.75));
            var nextBoundary = content.IndexOf('\n', keepFrom);
            if (nextBoundary >= 0) keepFrom = nextBoundary + 1;
            File.WriteAllText(_logPath, content[keepFrom..], Encoding.UTF8);
        }
    }

    private string BuildCompactReportUnsafe()
    {
        if (!File.Exists(_logPath))
            return "FSCP DIAGNOSTIC REPORT\nNo startup log exists yet.";

        var lines = File.ReadAllLines(_logPath);
        var report = new List<string>
        {
            "FSCP COMPACT DIAGNOSTIC REPORT",
            $"Generated UTC: {DateTimeOffset.UtcNow:O}",
            $"App: {AppInfo.Name} {AppInfo.VersionString} ({AppInfo.BuildString})",
            $"Device: {DeviceInfo.Manufacturer} {DeviceInfo.Model}; Android {DeviceInfo.VersionString}",
            $"Runtime: {System.Environment.Version}",
            $"Previous launch incomplete: {(File.Exists(_markerPath) ? "YES" : "NO")}",
            ""
        };

        var crashSuspected = lines.LastOrDefault(x => x.StartsWith("CRASH SUSPECTED:", StringComparison.Ordinal));
        if (crashSuspected is not null) report.Add(crashSuspected);

        var checkpoints = lines.Where(x => x.StartsWith("CHECKPOINT ", StringComparison.Ordinal))
            .TakeLast(MaxCheckpointLines).ToArray();
        report.Add("LAST STARTUP CHECKPOINTS:");
        report.AddRange(checkpoints.Length == 0 ? new[] { "(none recorded)" } : checkpoints);

        var exceptionIndex = Array.FindLastIndex(lines, x => x.StartsWith("!!! EXCEPTION ", StringComparison.Ordinal));
        report.Add("");
        report.Add("LATEST EXCEPTION:");
        if (exceptionIndex < 0)
        {
            report.Add("(none captured)");
        }
        else
        {
            report.Add(SanitizeLine(lines[exceptionIndex]));
            var exceptionLines = lines.Skip(exceptionIndex + 1)
                .TakeWhile(x => !x.StartsWith("!!! EXCEPTION ", StringComparison.Ordinal)
                    && !x.StartsWith("=== LAUNCH ", StringComparison.Ordinal)
                    && !x.StartsWith("CHECKPOINT ", StringComparison.Ordinal)
                    && !x.StartsWith("STARTUP COMPLETED ", StringComparison.Ordinal))
                .Take(MaxExceptionLines)
                .Select(SanitizeLine);
            report.AddRange(exceptionLines);
        }

        report.Add("");
        report.Add($"Detailed log retained privately: {LogFileName}");
        var result = string.Join(System.Environment.NewLine, report);
        if (result.Length > MaxReportCharacters)
            result = result[..MaxReportCharacters] + System.Environment.NewLine + "[report truncated]";
        return result;
    }

    private static string SanitizeLine(string line)
    {
        // Avoid exposing user-specific filesystem locations in a report shared for debugging.
        var home = System.Environment.GetFolderPath(System.Environment.SpecialFolder.UserProfile);
        if (!string.IsNullOrWhiteSpace(home))
            line = line.Replace(home, "<user-path>", StringComparison.OrdinalIgnoreCase);
        return line;
    }

    private void ExportToDocumentsUnsafe()
    {
#if ANDROID
        try
        {
            if (Build.VERSION.SdkInt < BuildVersionCodes.Q)
            {
                _exportStatus = "Public Documents export requires Android 10 or later.";
                return;
            }

            var resolver = Android.App.Application.Context.ContentResolver!;
            var collection = MediaStore.Files.GetContentUri("external");
            const string relativePath = "Documents/FSCP/";
            var selection = $"{MediaStore.IMediaColumns.DisplayName}=? AND {MediaStore.IMediaColumns.RelativePath}=?";
            resolver.Delete(collection, selection, new[] { ReportFileName, relativePath });

            using var values = new ContentValues();
            values.Put(MediaStore.IMediaColumns.DisplayName, ReportFileName);
            values.Put(MediaStore.IMediaColumns.MimeType, "text/plain");
            values.Put(MediaStore.IMediaColumns.RelativePath, relativePath);
            var uri = resolver.Insert(collection, values);
            if (uri is null) throw new IOException("Android could not create the diagnostic report.");

            using var output = resolver.OpenOutputStream(uri, "w");
            if (output is null) throw new IOException("Android could not open the diagnostic report.");
            var bytes = Encoding.UTF8.GetBytes(BuildCompactReportUnsafe());
            output.Write(bytes, 0, bytes.Length);
            output.Flush();
            _exportStatus = $"Updated Documents/FSCP/{ReportFileName} ({bytes.Length:N0} bytes)";
        }
        catch (Exception ex)
        {
            _exportStatus = $"Documents export failed: {ex.GetType().Name}. Private log remains available.";
        }
#else
        _exportStatus = "Public Documents export is available on Android 10+.";
#endif
    }
}
