namespace Fscp.ChipEmulator;

/// <summary>
/// Register-level access to an emulated FSCP chip, the way R5F/A53 software reaches the real
/// fabric over AXI4-Lite. Each call drives the AXI handshakes cycle by cycle on <see cref="FscpChip"/>.
/// </summary>
public sealed class FscpChipBus
{
    public FscpChip Chip { get; }
    private SensorSample? _pendingStream;

    public FscpChipBus(FscpChip chip) { Chip = chip; }

    /// <summary>Power-on: hold reset for a few cycles, then release it and let the synchronizer settle.</summary>
    public void PowerOnReset()
    {
        for (int k = 0; k < 3; k++) Chip.Clock(new ChipInputs { ArstN = false, BReady = true, RReady = true });
        Idle(5);
    }

    /// <summary>Queue a sensor sample on the PL stream port; it is presented on the next clock cycle.</summary>
    public void StreamSample(SensorSample sample) => _pendingStream = sample;

    public void Idle(int cycles)
    {
        for (int k = 0; k < cycles; k++) Clock(new ChipInputs { ArstN = true, BReady = true, RReady = true });
    }

    /// <summary>AXI write. Returns the BRESP (0 = OKAY, 2 = SLVERR).</summary>
    public byte Write(byte addr, uint data, byte strobe = 0xF)
    {
        var i = new ChipInputs { ArstN = true, AwValid = true, WValid = true, AwAddr = addr, WData = data, WStrb = strobe, BReady = true, RReady = true };
        for (int guard = 0; guard < 16; guard++)
        {
            bool accepted = Chip.AwReady(i);
            Clock(i);
            if (accepted) break;
        }
        byte resp = Chip.BResp;
        Idle(1);
        return resp;
    }

    public uint Read(byte addr)
    {
        var i = new ChipInputs { ArstN = true, ArValid = true, ArAddr = addr, BReady = true, RReady = true };
        for (int guard = 0; guard < 16; guard++)
        {
            bool accepted = Chip.ArReady(i);
            Clock(i);
            if (accepted) break;
        }
        uint data = Chip.RData;
        Idle(1);
        return data;
    }

    public ulong ReadNowNs() { uint lo = Read(Registers.NowLo); uint hi = Read(Registers.NowHi); return ((ulong)hi << 32) | lo; }

    private void Clock(ChipInputs i)
    {
        if (_pendingStream is { } s) { i.SmpValid = true; i.Smp = s; _pendingStream = null; }
        Chip.Clock(i);
    }

    // ------------------------------------------------------------ convenience
    public void Control(uint bits) => Write(Registers.Ctrl, bits);
    public void Heartbeat() => Control(Registers.CtrlHeartbeat);
    public void TakeSnapshot() => Control(Registers.CtrlSnapshot);
    public void PopRecord() => Control(Registers.CtrlPopRecord);

    public void SubmitIntent(ushort requestId, bool permitted, bool constrained, byte policyReason)
    {
        Write(Registers.Intent, requestId | ((uint)policyReason << 16) | (permitted ? 1u << 24 : 0) | (constrained ? 1u << 25 : 0));
        Control(Registers.CtrlSubmit);
        Idle(3); // governor (1) -> boundary verdict (1) -> STATUS last-result register (1)
    }

    public ChipStatus ReadStatus()
    {
        uint s = Read(Registers.Status);
        uint d = Read(Registers.Decision);
        var sources = new SourceStatus[Chip.NumSources];
        for (int k = 0; k < Chip.NumSources; k++)
        {
            uint v = Read((byte)(Registers.SrcStatusBase + 4 * k));
            uint seq = Read((byte)(Registers.SrcSeqBase + 4 * k));
            sources[k] = new SourceStatus(k, (SourceValidity)(v & 3), (ObsReason)((v >> 2) & 7), ((v >> 5) & 1) != 0,
                (int)((v >> 8) & 0xFF), (int)((v >> 16) & 0xFF), seq);
        }
        return new ChipStatus(
            Ingress: (FabricValidity)(s & 3), Fabric: (FabricValidity)((s >> 2) & 3),
            SnapshotTaken: ((s >> 4) & 1) != 0, SupervisorHealthy: ((s >> 5) & 1) != 0, DeadlineMet: ((s >> 6) & 1) != 0,
            FaultFlags: (byte)((s >> 8) & 0xF), RecordsEmpty: ((s >> 12) & 1) != 0, SkewPresent: ((s >> 13) & 1) != 0,
            OverflowLatchedMask: (byte)((s >> 16) & 0xFF), LastSampleStatus: (SampleStatus)((s >> 24) & 7),
            LastBoundaryResult: (BoundaryStatus)((s >> 28) & 7),
            DecisionRequestId: (ushort)(d & 0xFFFF), DecisionKind: (DecisionKind)((d >> 16) & 3), DecisionReason: (byte)((d >> 18) & 0xFF),
            DecisionStateSeq: Read(Registers.DecisionStateSeq), SamplesRejected: Read(Registers.SamplesRejected),
            UnknownSourcePushes: Read(Registers.UnknownSourcePushes), BoundaryRecorded: Read(Registers.BoundaryRecorded),
            BoundaryRejected: Read(Registers.BoundaryRejected), DeadlineMisses: Read(Registers.DeadlineMisses),
            SkewNs: Read(Registers.SkewNs), WorstJobCycles: Read(Registers.WorstJobCycles),
            SnapshotSeq: Read(Registers.SnapshotSeq), InjectCollisions: Read(Registers.InjectCollisions),
            NowNs: ReadNowNs(), Sources: sources);
    }
}

public sealed record SourceStatus(int Source, SourceValidity Validity, ObsReason Reason, bool OverflowLatched,
    int QueueDepth, int HighWatermark, uint Sequence);

public sealed record ChipStatus(
    FabricValidity Ingress, FabricValidity Fabric, bool SnapshotTaken, bool SupervisorHealthy, bool DeadlineMet,
    byte FaultFlags, bool RecordsEmpty, bool SkewPresent, byte OverflowLatchedMask, SampleStatus LastSampleStatus,
    BoundaryStatus LastBoundaryResult, ushort DecisionRequestId, DecisionKind DecisionKind, byte DecisionReason,
    uint DecisionStateSeq, uint SamplesRejected, uint UnknownSourcePushes, uint BoundaryRecorded, uint BoundaryRejected,
    uint DeadlineMisses, uint SkewNs, uint WorstJobCycles, uint SnapshotSeq, uint InjectCollisions, ulong NowNs,
    SourceStatus[] Sources);

/// <summary>fscp_core register map (byte addresses), see hw/rtl/fscp_core.sv.</summary>
public static class Registers
{
    public const byte Id = 0x00, Ctrl = 0x04, SampleSeq = 0x08, SampleTsLo = 0x0C, SampleTsHi = 0x10, SampleMeta = 0x14,
        Intent = 0x18, MaxStateAgeNs = 0x1C, MaxDecisionAgeNs = 0x20, MaxSkewNs = 0x24, HbMinCycles = 0x28,
        HbMaxCycles = 0x2C, DeadlineCycles = 0x30, FaultInject = 0x34, SrcMaxAgeBase = 0x40, NowLo = 0x80, NowHi = 0x84,
        Status = 0x88, Decision = 0x8C, DecisionStateSeq = 0x90, SamplesRejected = 0x94, UnknownSourcePushes = 0x98,
        BoundaryRecorded = 0x9C, BoundaryRejected = 0xA0, DeadlineMisses = 0xA4, SkewNs = 0xA8, Record = 0xAC,
        RecordStateSeq = 0xB0, WorstJobCycles = 0xB4, SnapshotSeq = 0xB8, InjectCollisions = 0xBC,
        SrcStatusBase = 0xC0, SrcSeqBase = 0xE0;
    public const uint CtrlPushSample = 0x01, CtrlSnapshot = 0x02, CtrlSubmit = 0x04, CtrlHeartbeat = 0x08, CtrlPopRecord = 0x10;
}
