namespace Fscp.ChipEmulator;

// Encodings match hw/rtl/fscp_pkg.sv exactly.
public enum SampleStatus : byte { Accepted = 0, UnknownSource = 1, IntegrityFailure = 2, FutureTimestamp = 3, DuplicateSequence = 4, OutOfOrder = 5, TimestampRegression = 6 }
public enum SourceValidity : byte { Valid = 0, Missing = 1, Stale = 2, Invalid = 3 }
public enum ObsReason : byte { NoAcceptedSample = 0, FutureTimestamp = 1, SampleTooOld = 2, Fresh = 3, SequenceGap = 4, SnapshotSkew = 5 }
public enum FabricValidity : byte { Invalid = 0, Degraded = 1, Valid = 2 }
public enum DataValidity : byte { Invalid = 0, Degraded = 1, Stale = 2, Missing = 3, Valid = 4 }
public enum DecisionKind : byte { Reject = 0, Degraded = 1, Constrain = 2, Accept = 3 }
public enum BoundaryStatus : byte { Recorded = 0, NotPermitted = 1, Unauthorized = 2, Stale = 3, Malformed = 4, Full = 5 }

public static class ReasonCodes
{
    public const byte None = 0x00;
    public const byte SupervisorUnhealthy = 0x01;
    public const byte DeadlineMissed = 0x02;
    public const byte StateInvalid = 0x03;
    public const byte StateDegraded = 0x04;
    public const byte StateStaleFlag = 0x05;
    public const byte StateMissing = 0x06;
    public const byte StateFutureTimestamp = 0x07;
    public const byte StateStaleAge = 0x08;
    public const byte MissingPolicyReason = 0x09;
    public const byte PolicyBase = 0x40;

    public static string Describe(byte code) => code switch
    {
        SupervisorUnhealthy => "supervisor_unhealthy",
        DeadlineMissed => "deadline_missed",
        StateInvalid => "state_invalid",
        StateDegraded => "state_degraded",
        StateStaleFlag => "state_stale",
        StateMissing => "state_missing",
        StateFutureTimestamp => "state_timestamp_in_future",
        StateStaleAge => "state_too_old",
        MissingPolicyReason => "missing_policy_reason",
        >= PolicyBase => $"policy_0x{code:X2}",
        _ => $"code_0x{code:X2}",
    };
}

/// <summary>A decision recorded by the mock output boundary (record-only, no outputs).</summary>
public readonly record struct DecisionRecord(ushort RequestId, uint StateSequence, DecisionKind Kind, byte Reason);

/// <summary>Fail-closed decision chain of hw/rtl/fscp_command_governor.sv.</summary>
public static class Governor
{
    public static (DecisionKind Kind, byte Reason) Evaluate(
        bool supervisorHealthy, bool deadlineMet, DataValidity state, ulong nowNs, ulong stateTsNs,
        ulong maxStateAgeNs, byte policyReason, bool permitted, bool constrained)
    {
        if (!supervisorHealthy) return (DecisionKind.Reject, ReasonCodes.SupervisorUnhealthy);
        if (!deadlineMet) return (DecisionKind.Degraded, ReasonCodes.DeadlineMissed);
        if (state != DataValidity.Valid)
            return (DecisionKind.Degraded, state switch
            {
                DataValidity.Degraded => ReasonCodes.StateDegraded,
                DataValidity.Stale => ReasonCodes.StateStaleFlag,
                DataValidity.Missing => ReasonCodes.StateMissing,
                _ => ReasonCodes.StateInvalid,
            });
        if (nowNs < stateTsNs) return (DecisionKind.Reject, ReasonCodes.StateFutureTimestamp);
        if (nowNs - stateTsNs > maxStateAgeNs) return (DecisionKind.Degraded, ReasonCodes.StateStaleAge);
        if (policyReason < ReasonCodes.PolicyBase) return (DecisionKind.Reject, ReasonCodes.MissingPolicyReason);
        if (!permitted) return (DecisionKind.Reject, policyReason);
        if (constrained) return (DecisionKind.Constrain, policyReason);
        return (DecisionKind.Accept, policyReason);
    }
}

/// <summary>hw/rtl/fscp_bounded_fifo.sv: bounded, overflow latched and counted, never overwrites.</summary>
internal sealed class BoundedFifo<T>(int depth)
{
    private readonly T[] _mem = new T[depth];
    private int _wr, _rd;
    public int Count { get; private set; }
    public int HighWatermark { get; private set; }
    public uint Accepted { get; private set; }
    public uint Overflows { get; private set; }
    public bool OverflowLatched { get; private set; }
    public bool Empty => Count == 0;
    public bool Full => Count == depth;
    public T Head => _mem[_rd];
    public T HeadOrDefault => _mem[_rd];

    public void Reset() { _wr = _rd = 0; Count = HighWatermark = 0; Accepted = Overflows = 0; OverflowLatched = false; }

    /// <summary>One clock edge. Fullness is judged on the depth before the edge (as in the RTL).</summary>
    public void Clock(bool wrEn, T data, bool rdEn)
    {
        bool doWrite = wrEn && Count != depth;
        bool doRead = rdEn && Count != 0;
        if (doWrite) { _mem[_wr] = data; _wr = (_wr + 1) % depth; if (Accepted != uint.MaxValue) Accepted++; }
        if (wrEn && !doWrite) { if (Overflows != uint.MaxValue) Overflows++; OverflowLatched = true; }
        if (doRead) _rd = (_rd + 1) % depth;
        Count += (doWrite ? 1 : 0) - (doRead ? 1 : 0);
        if (Count > HighWatermark) HighWatermark = Count;
    }
}
