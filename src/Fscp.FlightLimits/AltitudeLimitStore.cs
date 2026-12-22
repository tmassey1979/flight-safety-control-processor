using System.Text.Json;

namespace Fscp.FlightLimits;

/// <summary>
/// Keeps the chosen maximum altitude and the waiver in a private folder on the device. Anything missing,
/// unreadable, incomplete or out of date leaves the limit at 400 ft.
/// </summary>
public sealed class AltitudeLimitStore
{
    private sealed record State(int SelectedMaxFeet, AltitudeWaiver? Waiver);

    private static readonly HashSet<string> DocumentExtensions =
        new(StringComparer.OrdinalIgnoreCase) { ".pdf", ".jpg", ".jpeg", ".png", ".webp" };

    private readonly string _folder;
    private readonly Func<DateOnly> _today;
    private State _state;

    public AltitudeLimitStore(string folder, Func<DateOnly>? today = null)
    {
        _folder = folder;
        _today = today ?? (() => DateOnly.FromDateTime(DateTime.Now));
        _state = Load();
    }

    private string StatePath => Path.Combine(_folder, "altitude-limit.json");

    public AltitudeWaiver? Waiver => _state.Waiver;
    public WaiverStatus Status => _state.Waiver?.StatusOn(_today()) ?? WaiverStatus.None;
    public int AllowedMaxFeet => AltitudeLimit.AllowedFeet(_state.Waiver, _today());

    /// <summary>The limit in force now. It drops back to 400 ft by itself when the waiver stops being valid.</summary>
    public int MaxFeet => Math.Min(_state.SelectedMaxFeet, AllowedMaxFeet);

    public string StatusText => Status switch
    {
        WaiverStatus.Valid => $"Waiver {Waiver!.CertificateNumber} allows up to {AllowedMaxFeet:N0} ft through {Waiver.ValidUntil:MMM d, yyyy}.",
        WaiverStatus.Expired => $"The waiver expired after {Waiver!.ValidUntil:MMM d, yyyy}. The most you can set is 400 ft.",
        WaiverStatus.NotYetValid => $"The waiver starts on {Waiver!.ValidFrom:MMM d, yyyy}. Until then the most you can set is 400 ft.",
        WaiverStatus.Incomplete => "The saved waiver is incomplete. The most you can set is 400 ft.",
        _ => "No waiver saved. The most you can set is 400 ft.",
    };

    public string? DocumentPath
    {
        get
        {
            if (_state.Waiver?.DocumentFile is not { } name) return null;
            var path = Path.Combine(_folder, Path.GetFileName(name));
            return File.Exists(path) ? path : null;
        }
    }

    public static bool IsSupportedDocument(string fileName) => DocumentExtensions.Contains(Path.GetExtension(fileName));

    /// <summary>Returns false, and changes nothing, when the value is not allowed today.</summary>
    public bool TrySetMaxFeet(int feet)
    {
        if (feet < 1 || feet > AllowedMaxFeet) return false;
        Commit(_state with { SelectedMaxFeet = feet });
        return true;
    }

    /// <summary>
    /// Saves the waiver. Without a new document the current one is kept, but only for the same waiver number.
    /// Saving never raises the limit by itself; that is a separate choice.
    /// </summary>
    public void SaveWaiver(AltitudeWaiver waiver, Stream? document = null, string? documentName = null)
    {
        if (waiver.Problems() is { Count: > 0 } problems) throw new ArgumentException(string.Join(" ", problems), nameof(waiver));

        var old = _state.Waiver;
        var file = old?.CertificateNumber == waiver.CertificateNumber ? old.DocumentFile : null;
        if (document is not null)
        {
            if (documentName is null || !IsSupportedDocument(documentName))
                throw new ArgumentException("The waiver copy must be a PDF or a JPG, PNG or WEBP picture.", nameof(documentName));
            Directory.CreateDirectory(_folder);
            file = $"waiver-{Guid.NewGuid():N}{Path.GetExtension(documentName).ToLowerInvariant()}";
            using var target = File.Create(Path.Combine(_folder, file));
            document.CopyTo(target);
        }
        // A raised limit was chosen under the old waiver, so a different one needs a fresh choice.
        var selected = old?.CertificateNumber == waiver.CertificateNumber
            ? _state.SelectedMaxFeet : Math.Min(_state.SelectedMaxFeet, AltitudeLimit.DefaultMaxFeet);
        Commit(new State(selected, waiver with { DocumentFile = file }));
        if (old?.DocumentFile != file) DeleteDocument(old?.DocumentFile);
    }

    public void RemoveWaiver()
    {
        var file = _state.Waiver?.DocumentFile;
        Commit(new State(Math.Min(_state.SelectedMaxFeet, AltitudeLimit.DefaultMaxFeet), null));
        DeleteDocument(file);
    }

    private void DeleteDocument(string? name)
    {
        if (name is not null) File.Delete(Path.Combine(_folder, Path.GetFileName(name)));
    }

    private void Commit(State state)
    {
        Directory.CreateDirectory(_folder);
        var temporary = StatePath + ".tmp";
        File.WriteAllText(temporary, JsonSerializer.Serialize(state));
        File.Move(temporary, StatePath, overwrite: true);
        _state = state;
    }

    private State Load()
    {
        var fallback = new State(AltitudeLimit.DefaultMaxFeet, null);
        try
        {
            if (!File.Exists(StatePath)) return fallback;
            var state = JsonSerializer.Deserialize<State>(File.ReadAllText(StatePath));
            return state is { SelectedMaxFeet: >= 1 } ? state : fallback;
        }
        catch (Exception ex) when (ex is IOException or JsonException or UnauthorizedAccessException)
        {
            return fallback;
        }
    }
}
