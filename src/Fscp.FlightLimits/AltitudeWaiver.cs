namespace Fscp.FlightLimits;

public enum WaiverStatus { None, Incomplete, NotYetValid, Valid, Expired }

/// <summary>
/// FAA certificate of waiver details as typed in by the operator. Nothing here is checked with the FAA.
/// Dates are calendar days in the operator's local time; the waiver counts through the end of <see cref="ValidUntil"/>.
/// </summary>
public sealed record AltitudeWaiver(
    string CertificateNumber, string Holder, string RemotePilot, string RemotePilotCertificate,
    int MaxAltitudeFeet, DateOnly ValidFrom, DateOnly ValidUntil,
    string Location, string Conditions, bool CoversAltitudeRule, string? DocumentFile = null)
{
    /// <summary>Highest waiver altitude accepted, to catch typing mistakes. Class A airspace starts at 18,000 ft MSL.</summary>
    public const int HighestAcceptedFeet = 17_999;

    /// <summary>Reasons this waiver cannot raise the limit, whatever the date. Empty when complete.</summary>
    public IReadOnlyList<string> Problems()
    {
        var problems = new List<string>();
        if (string.IsNullOrWhiteSpace(CertificateNumber)) problems.Add("Enter the waiver number.");
        if (string.IsNullOrWhiteSpace(Holder)) problems.Add("Enter who the waiver was issued to.");
        if (MaxAltitudeFeet <= AltitudeLimit.DefaultMaxFeet || MaxAltitudeFeet > HighestAcceptedFeet)
            problems.Add($"Enter the waiver's altitude in feet above ground, from {AltitudeLimit.DefaultMaxFeet + 1:N0} to {HighestAcceptedFeet:N0}.");
        if (ValidUntil < ValidFrom) problems.Add("The last valid day is before the first valid day.");
        if (!CoversAltitudeRule) problems.Add("Confirm that the waiver covers the altitude rule, 14 CFR 107.51(b).");
        return problems;
    }

    public WaiverStatus StatusOn(DateOnly today) =>
        Problems().Count > 0 ? WaiverStatus.Incomplete
        : today < ValidFrom ? WaiverStatus.NotYetValid
        : today > ValidUntil ? WaiverStatus.Expired
        : WaiverStatus.Valid;
}

public static class AltitudeLimit
{
    /// <summary>14 CFR 107.51(b): 400 ft above ground level.</summary>
    public const int DefaultMaxFeet = 400;
    public const double MetersPerFoot = 0.3048;

    public static double ToMeters(int feet) => feet * MetersPerFoot;

    public static string Describe(int feet) => $"{feet:N0} ft ({ToMeters(feet):0} m) above ground";

    /// <summary>The highest limit that may be set on this day.</summary>
    public static int AllowedFeet(AltitudeWaiver? waiver, DateOnly today) =>
        waiver?.StatusOn(today) == WaiverStatus.Valid ? waiver.MaxAltitudeFeet : DefaultMaxFeet;
}
