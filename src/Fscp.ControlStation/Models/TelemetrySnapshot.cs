namespace Fscp.ControlStation.Models;

/// <summary>Immutable, read-only frame from the local deterministic FSCP architecture simulator.</summary>
public sealed record SensorChannelSnapshot(
    string SourceId, string Validity, string Reason, long? Sequence,
    double? AgeMilliseconds, int QueueDepth, int QueueCapacity,
    int HighWatermark, long AcceptedCount, long OverflowCount, bool OverflowLatched);

public sealed record EnvironmentalTrackSnapshot(string TrackId, string Kind, string Status, string Reason, double RelativeX, double RelativeY, double RangeMeters, double Confidence, double? TimeToClosestApproachSeconds, double? ClosestApproachMeters);\n\npublic sealed record TelemetrySnapshot(
    long Tick, DateTimeOffset Timestamp, bool IsRunning,
    bool ImuHealthy, bool GpsHealthy, bool LidarHealthy,
    double RollDegrees, double PitchDegrees, double HeadingDegrees,
    double AltitudeMeters, double GroundSpeedMetersPerSecond, double BatteryPercent,
    double ImuAgeMilliseconds, double GpsAgeMilliseconds, double LidarRangeMeters,
    double[] PropulsionFeedbackRpm, double CpuLoadPercent, double FpgaUtilizationPercent,
    double MemoryQueuePercent, string SafetyDecision, string LastEvent, string[] RecentEvents,
    string FabricValidity, string DecisionReason, string DecisionKind,
    SensorChannelSnapshot[] Sensors, bool SupervisorHealthy, bool DeadlineMet,
    bool OverflowInjectionEnabled, bool EnvironmentalSensorHealthy, EnvironmentalTrackSnapshot[] EnvironmentalTracks, bool IsReplaying, int ReplayIndex, int RecordedFrames,
    string SessionId, string DeterministicFrameHash);
